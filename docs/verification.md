# Release candidate verification

WeaveSync 0.1.0rc2 was exercised on Ubuntu 26.04.1 x86-64 with KiCad 10.0.8,
Python 3.13, kicad-python 0.9.3 and Shapely 2.2.0. The tests used a fresh
KiCad profile on a separate X11 display and a disposable copy of the included
board. The editor loaded the extracted manual-install ZIP and launched the
action from its toolbar.

## Waveform checks in 0.1.0rc2

Both **Sine** and **Zigzag** passed the editor checks below. Each was
installed from the release candidate archive and exercised against the
same synthetic board. For each shape the baseline and all four edited boards
had zero DRC violations and zero unconnected items. The blocked pair remained
unchanged. The regression suite includes sampled sine error, offset spacing
on rotated pairs, timing, tight curvature rejection and preview invalidation.

The [toolbar preview](sine-preview.png) shows frequency mode. In a separate
[manual example](kicad-sine.png), the 40 mm pair used 0.95 mm amplitude and
three periods. The editor returned 218 track segments per trace including
the two leads, a length of 42.027189 mm on both traces and a minimum copper
gap of 0.399999 mm. One Undo restored the baseline. The measurements describe
the edited geometry, with no claim of improved physical skew.

## Editor checks

| Fixture or action | Observed result |
| --- | --- |
| Original board | 0 DRC violations and 0 unconnected items |
| Differential pair | New segments matched the preview, including widths and endpoints |
| Staggered A/B/C | Two, three, then two traces in the shared spans |
| Rotated pair | Both traces followed the common path in the 12° frame |
| Constrained pair | First-side obstruction avoided |
| Blocked pair | No edit offered |
| Selection changed after preview | Apply rejected |
| Another track locked after preview | Stale plan rejected without changing the newer board |
| Injected failure after removal and before creation | Dropped transaction restored the original serialized board |
| One Undo after each successful operation | Serialized board matched the baseline |
| Cancel from toolbar dialog | Original 11 tracks remained |

Each of the four successfully routed cases produced zero DRC violations
and zero unconnected items. The [bus screenshot](kicad-bus.png) shows the
copper in the editor. The [frequency preview](preview.png) shows the
configuration used for comparison.

For the zigzag reference in 0.1.0rc1, on a 40 mm pair with nominal 2116 weave, a 5° allowance, 7° target tilt and
6 ps/mm layer delay, the 5 GHz preview gave 6.60° and 0.25389 mm extra per
trace. At 20 GHz it gave 4.47° and 0.11574 mm. After applying the 20 GHz
case from the toolbar, both measured centerline lengths were 40.115741 mm,
with minimum gap 0.400000 mm rounded to the board grid. KiCad DRC remained
clean. These are software geometry checks. No physical skew reduction has
been measured.

## Reproduce

Run the commands in the [README](../README.md) using the development
environment. On Linux with Xvfb, include the dialog tests with
`WEAVESYNC_UI_TEST=1 xvfb-run -a python -m pytest -q`. The local manifest
test checks KiCad's installed IPC schema when present. The CI runner checks
the archive, dialog and planner independently of the PCB Editor.

For a live test on a disposable Linux X11 display, open a fresh copy of
`examples/weave-lab.kicad_pcb` in the PCB Editor with IPC enabled. Use that
display, a single test editor instance and its IPC socket. Run the following
with the copy's absolute path and a new report directory.

```sh
PYTHONPATH=plugin python tools/check_editor.py /tmp/fixture.kicad_pcb /tmp/weavesync-zigzag --waveform zigzag
PYTHONPATH=plugin python tools/check_editor.py /tmp/fixture.kicad_pcb /tmp/weavesync-sine --waveform sine
```

This test creates temporary edits and sends Ctrl+Z to the test window with
xdotool. It writes snapshots and KiCad CLI DRC reports to the named directory.
Keep the test board untouched while it runs. If interrupted, discard the
copy. The original example file is excluded from this operation.

Validation covers the supplied fixtures on Linux. Other platforms, large
production boards, all custom-rule combinations and electrical calibration
remain unverified.
