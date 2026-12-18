# WeaveSync implementation plan

**Approved scope** · The first target is KiCad 10 PCB Editor, Python and the
[KiCad IPC API](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/for-addon-developers/).

Implementation reached 0.1.0rc1. See [verification](verification.md) for tested results and open limits.

The first release will take an existing selection, find shared straight runs
of two or more adjacent traces on one copper layer, and propose a synchronized
zigzag to reduce exposure to glass-weave skew. The user will see every affected
net before applying a change.

## Phase 1 — Define the model and test cases

Document the weave axes, pitch, signal inputs, units, geometric tolerances and
limits of the electrical estimates. Define an immutable board snapshot, a
routing group and a routing plan in the Python package `weavesync`. Keep
KiCad objects outside the calculation modules.

**Acceptance** — A focused test suite runs without KiCad. Hand-calculated
examples check the zigzag angle, lateral travel and added length. The model
distinguishes a geometric prediction from measured skew.

## Phase 2 — Find shared parallel spans

Start from the selection. Merge collinear pieces for analysis, project the
traces onto a common axis and sort neighbors across it. Split spans at
changes in membership. Respect junctions, vias, pads, layer changes and
locked copper. Preserve the original segment identities for later editing.

**Acceptance** — For adjacent traces A from 0 to 40 mm, B from 5 to 35 mm
and C from 12 to 28 mm, detection returns the following candidates before
allowing space for transitions.

| Span (mm) | Members |
| --- | --- |
| 5–12 | A, B |
| 12–28 | A, B, C |
| 28–35 | A, B |

Rotating the fixture or reversing a segment's endpoints leaves membership
unchanged. The two exposed ends of A remain untouched.

## Phase 3 — Generate and inspect group geometry

Build one shallow zigzag and derive each trace by perpendicular offset.
Fit entry and exit transitions, test the full copper widths against obstacles
and check gaps after rounding to board coordinates. Produce a standalone
before-and-after drawing with per-trace length changes and minimum gaps.

**Acceptance** — Pair and bus fixtures preserve connectivity, endpoints,
widths, lane order and gaps within the specified tolerances. Adjacent spans
produce a single consistent edit per original segment. An obstructed fixture
returns a reason without a partial edit.

**First review milestone** — Inspect the drawings and numerical checks before
connecting the planner to a live board.

## Phase 4 — Choose the pattern automatically

Add versioned signal and material profiles with sources and board overrides.
Use the layer's weave orientation and pitch to evaluate each zigzag leg.
For an initially weave-aligned run, start with the configurable three-pitch
traversal guideline in [Altera AN 528, Figure 14](https://docs.altera.com/api/khub/documents/nJxHAiCEO5vHsSh63C27Qw/content#page=17).

Use a signal profile's timing budget or an effective frequency paired with
an explicit phase allowance. Apply documented profile limits to candidate
patterns, then prefer less added length and fewer bends. Show which inputs
determined the choice. Engineering mode exposes the geometric controls.

**Acceptance** — Changing pitch or orientation changes candidate selection
in known fixtures. A tighter signal constraint rejects a candidate that
exceeds its documented limit. Missing material data prompts for the missing
values or offers manual geometry. If skew cannot be predicted from available
data, the preview labels the result as geometry-only. An already suitable
route can remain unchanged.

## Phase 5 — Preview and apply in KiCad

Read the selection, surrounding copper, keepouts and stackup through
`kipy`. Show group membership, proposed copper, clearances, added length and
model assumptions. Before applying, check that the relevant board state
still matches the snapshot. Use the exact previewed plan for a single
[undoable transaction](https://docs.kicad.org/kicad-python-0.7.1/board.html).

**Acceptance** — On disposable KiCad boards, cancel, stale previews and
failed edits leave the original routing intact. Apply changes only the
previewed spans. One Undo restores the original traces. Record any design
rules that must be checked in KiCad's Design Rules Checker.

## Phase 6 — Verify and package the first release candidate

Exercise the complete workflow on differential pairs, staggered buses,
rotated traces, constrained areas and blocked routes. Compare connectivity
and KiCad design-rule results before and after each edit. Package the plugin,
its profiles, the MIT license and a setup guide.

**Acceptance** — A clean KiCad installation on a documented test platform
loads the package. The example boards introduce no new design-rule violations
or disconnected nets. The release notes list tested versions, known limits
and outstanding electrical validation.

## Development checkpoints

Commit and push each coherent, checked milestone, including intermediate
milestones in longer phases. Record which checks ran and what remains
unverified. Keep test boards synthetic or explicitly cleared for publication.

The first release targets selected routing groups. Whole-board automation
and calibrated predictions of residual skew in picoseconds are separate
follow-up work.
