"""Package structure, source fixture and non-mutating UI behavior."""

import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from weavesync.core import Snapshot, Track

ROOT = Path(__file__).resolve().parents[1]


def test_manifest():
    import jsonschema

    manifest = json.loads((ROOT / "plugin/plugin.json").read_text())
    assert manifest["actions"][0]["scopes"] == ["pcb"]
    schema = Path("/usr/share/kicad/schemas/api.v1.schema.json")
    if schema.exists():
        jsonschema.validate(manifest, json.loads(schema.read_text()))


def test_package(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        from make_examples import generate
        from package_plugin import build

        assert generate() == (ROOT / "examples/weave-lab.kicad_pcb").read_text()
        artifact = build(tmp_path)
        digest = sha256(artifact.read_bytes()).hexdigest()
        assert sha256(build(tmp_path).read_bytes()).hexdigest() == digest
        with ZipFile(artifact) as archive:
            assert archive.testzip() is None
            assert "weavesync/LICENSE" in archive.namelist()
            assert "weavesync/plugin.json" in archive.namelist()
            archive.extractall(tmp_path)
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import main;from weavesync.electrical import SIGNALS;assert SIGNALS",
            ],
            cwd=tmp_path / "weavesync",
            check=True,
            env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
        )
    finally:
        sys.path.pop(0)


@pytest.mark.skipif(not os.environ.get("WEAVESYNC_UI_TEST"), reason="Use an isolated test display")
def test_dialog(tmp_path, monkeypatch):
    from tkinter import Tk

    from weavesync.ui import FREQUENCY, MANUAL, Dialog

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    snapshot = Snapshot(
        (Track("a", "A", (0, 0), (40, 0)), Track("b", "B", (0, 0.6), (40, 0.6))), frozenset("a")
    )
    applied = []
    editor = SimpleNamespace(
        board=SimpleNamespace(name="fixture"),
        key="test",
        layer="F.Cu",
        stack="F.Cu",
        capture=lambda: snapshot,
        apply=applied.append,
    )
    root = Tk()
    d = Dialog(root, editor)
    root.update()
    assert d.canvas.result is None
    d.inputs["material"].set("2116")
    d.preview()
    assert d.canvas.result and len(d.table.get_children()) == 2
    assert d.canvas.result.patterns[0].waveform == "zigzag"
    d.inputs["waveform"].set("Sine")
    assert d.canvas.result is None and d.apply_button.instate(["disabled"])
    d.preview()
    assert d.canvas.result.patterns[0].waveform == "sine"
    assert "chord" in d.details.cget("text")
    d.save_layer()
    assert d.file.is_file()
    d.inputs["mode"].set(FREQUENCY)
    assert not d.canvas.result
    d.preview()
    assert d.canvas.result.patterns[0].waveform == "sine"
    d.inputs["ghz"].set("2000")
    d.preview()
    assert not d.canvas.result
    d.inputs["mode"].set(MANUAL)
    d.preview()
    assert d.canvas.result.patterns[0].waveform == "sine"
    assert d.canvas.result.patterns[0].periods == 2
    assert d.table.item(d.table.get_children()[0], "values")[2] == "n/a"
    d.original.set(True)
    d.toggle()
    d.apply()
    assert not applied
    d.original.set(False)
    d.toggle()
    preview = d.canvas.result
    d.apply()
    assert preview is not None and applied == [preview]
