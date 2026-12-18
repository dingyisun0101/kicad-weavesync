# WeaveSync

[![WeaveSync checks](https://github.com/dingyisun0101/kicad-weavesync/actions/workflows/ci.yml/badge.svg)](https://github.com/dingyisun0101/kicad-weavesync/actions/workflows/ci.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-16776e)](LICENSE)

*Route together. Reduce skew.*

WeaveSync is a KiCad 10 PCB Editor plugin that routes a shared zigzag or
sine wave along the
parallel parts of existing traces. Crossing the fiberglass weave at an angle
helps the traces sample both glass and resin. The plugin preserves track
widths and offsets each lane perpendicular to the common path.

**0.1.0rc2** · [Installation and first run](docs/user-guide.md) ·
[Example board](examples/weave-lab.kicad_pcb) · [Verification](docs/verification.md) · [Release notes](CHANGELOG.md)

![Three-period sine pair routed in KiCad 10.0.8](docs/kicad-sine.png)

## Try it

Copy the contents of [plugin](plugin) into a new directory named
`weavesync` in KiCad's IPC plugins folder. Enable the IPC API and choose
Python with Tk in KiCad Preferences. Restart the editor.

1. Open a copy of the example board. Select a straight track in the top
   differential pair and click the double zigzag icon.
2. Choose **Waveform → Sine** or keep **Zigzag**. Choose a signal
   preset or effective frequency and set the layer's weave
   pitch and orientation. Choose **Engineering** for manual geometry.
3. Click **Preview**. Inspect all listed nets, including adjacent traces you
   did not select. Compare with **Show original** and check the added lengths.
4. **Apply group** makes one undoable edit. Refill zones and run KiCad DRC.

![WeaveSync preview in frequency mode with a nominal 2116 material](docs/sine-preview.png)

Only spans containing at least two adjacent tracks are eligible. The
[staggered bus example](docs/kicad-bus.png) shows how the pattern changes
where a third lane joins or leaves. An oversized gap, a locked track or a
junction can limit a span. An infeasible plan leaves the board
untouched.

## Engineering limits

The [physical model](docs/physical-model.md) documents material assumptions,
offset construction and the extra flight-time budget. Presets are editable
examples. Confirm actual weave pitch, panel rotation, layer delay and spacing
rules. The plugin estimates added path delay. Residual glass-weave skew
requires separate electrical validation.

## Development

From the repository root, with Micromamba and access to conda-forge and PyPI,
run the following commands.

```sh
micromamba create -y -f environment.yml
micromamba activate weavesync
python -m pytest -q
ruff check plugin tools tests
pyright
PYTHONPATH=plugin python tools/visualize_geometry.py
python tools/package_plugin.py
```

The package and checksum appear in `dist/`. A successful
[GitHub Actions run](https://github.com/dingyisun0101/kicad-weavesync/actions/workflows/ci.yml)
also provides the ZIP and checksum in its WeaveSync artifact.
See [architecture](docs/architecture.md) and [verification](docs/verification.md)
for the planner boundaries and editor checks.

## License

[MIT](LICENSE)
