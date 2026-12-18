# WeaveSync release notes

## 0.1.0rc1

First release candidate for KiCad 10 PCB Editor. The action detects adjacent
parallel spans from a selection, plans synchronized offsets, checks local
clearance and previews the change before a single undoable edit.

- Choose signal presets, effective frequency with a phase allowance, or
  manual geometry. Layer settings are stored locally on request.
- Inspect the nominal pitches and orientation for the actual board before
  applying. The displayed time is added flight time, not residual skew.
- Run the full KiCad design-rule check with zones refilled after editing.
- Verified on Ubuntu 26.04.1 x86-64, KiCad 10.0.8 and Python 3.13. Other
  platforms and physical signal-integrity performance are unverified.

See the [setup guide](docs/user-guide.md), [test record](docs/verification.md)
and [physical model](docs/physical-model.md).
