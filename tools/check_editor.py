"""Exercise a disposable copy of weave-lab with a Linux test display.

Run with the PCB Editor focused on this file on an isolated X11 display.
The script does not save the open document. Outputs go to the report folder.
"""

import argparse
import json
import subprocess
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from weavesync.core import RoutingError
from weavesync.electrical import Policy
from weavesync.kicad.adapter import Editor
from weavesync.routing import Settings, plan
from weavesync.waveforms import WAVEFORMS


def drc(folder: Path, name: str, content: str):
    board = folder / (name + ".kicad_pcb")
    report = board.with_suffix(".json")
    board.write_text(content)
    subprocess.run(
        ["kicad-cli", "pcb", "drc", "--format", "json", "--output", str(report), str(board)],
        check=True,
    )
    result = json.loads(report.read_text())
    assert not result["violations"] and not result["unconnected_items"]


def lines(tracks):
    return Counter(
        (t.net.name, t.layer, t.width, t.start.x, t.start.y, t.end.x, t.end.y) for t in tracks
    )


def check(path: Path, folder: Path, waveform: str):
    cfg = Settings(waveform=waveform)
    e = Editor()
    b = e.board
    original = Path(__file__).resolve().parents[1] / "examples" / "weave-lab.kicad_pcb"
    actual = Path(b.document.project.path) / b.name
    if (
        actual.resolve() != path.resolve()
        or path.samefile(original)
        or path.read_bytes() != original.read_bytes()
        or len(b.get_tracks()) != 11
    ):
        raise SystemExit("Open a fresh disposable copy of examples/weave-lab.kicad_pcb.")
    folder.mkdir(parents=True, exist_ok=False)
    baseline = b.get_as_string()
    drc(folder, "baseline", baseline)
    policy = Policy(0.2, 0.2, 0, 5, 6)
    for name in ("PAIR_P", "BUS_A", "ROT_P", "TIGHT_P", "BLOCK_P"):
        b.clear_selection()
        target = next(t for t in b.get_tracks() if t.net.name == name)
        b.add_to_selection([target])
        snap = e.capture()
        if name == "BLOCK_P":
            try:
                plan(snap, cfg, policy)
            except RoutingError as exc:
                assert "keepout" in str(exc)
            else:
                raise AssertionError("A blocked pair was accepted")
            assert b.get_as_string() == baseline
            continue
        out = plan(snap, cfg, replace(policy, orientation=12) if name == "ROT_P" else policy)
        assert b.get_as_string() == baseline
        if name == "PAIR_P":
            b.clear_selection()
            try:
                e.apply(out)
            except RoutingError as exc:
                assert "changed" in str(exc)
            else:
                raise AssertionError("Stale preview applied")
            b.add_to_selection([target])
            try:
                with patch.object(b, "create_items", side_effect=RuntimeError("injected")):
                    e.apply(out)
            except RuntimeError as exc:
                assert str(exc) == "injected"
            else:
                raise AssertionError("Missing transaction failure")
            assert b.get_as_string() == baseline
        excluded = {t.uid for edit in out.edits for t in edit.run.sources}
        expected = lines(t for t in b.get_tracks() if t.id.value not in excluded)
        for edit in out.edits:
            t = e.sources[edit.run.track.uid]
            from itertools import pairwise

            for a, c in pairwise(edit.points):
                expected[(t.net.name, t.layer, t.width, *(round(x * 1e6) for x in (*a, *c)))] += 1
        e.apply(out)
        assert lines(b.get_tracks()) == expected
        drc(folder, name, b.get_as_string())
        window = subprocess.check_output(
            ["xdotool", "search", "--onlyvisible", "--name", path.stem + " — PCB Editor"], text=True
        ).splitlines()
        assert len(window) == 1
        subprocess.run(["xdotool", "windowfocus", "--sync", window[0], "key", "ctrl+z"], check=True)
        time.sleep(0.35)
        assert b.get_as_string() == baseline, f"{name} did not undo in one step"
        print(name, "matches preview and one Undo restores the board")
    b.clear_selection()
    print("Passed cancellation, selection change, rollback, blocked copper and DRC checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("report_folder", type=Path)
    parser.add_argument("--waveform", choices=WAVEFORMS, default="zigzag")
    args = parser.parse_args()
    check(args.fixture, args.report_folder, args.waveform)
