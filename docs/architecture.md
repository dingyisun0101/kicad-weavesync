# Architecture

The unit of work is a local group of neighboring straight tracks on one layer.
The UI holds an immutable snapshot and a proposed plan. Only the KiCad adapter
owns mutable IPC objects. The rest of the planner works in millimeters.

| Module under `plugin/weavesync` | Responsibility |
| --- | --- |
| `core.py` | Board observations, group membership, offsets, geometry units and proposed edits |
| `detection.py` | Merge compatible split segments, find neighbors and split at membership changes |
| `electrical.py` and `profiles/` | Material inputs, signal presets, phase allowance and candidate sweeps |
| `waveforms.py` | Zigzag and sine centerlines, offset vectors and sine length estimation |
| `routing.py` | Group geometry, clearance search, joins and final plan validation |
| `kicad/adapter.py` | IPC snapshot, identity checks, transaction and rollback |
| `ui.py` | Board-specific preferences, review, comparison and apply |

## From selection to proposal

Take a serialized board fingerprint before and after collecting copper. A
changed board requires a new snapshot. Preserve the identities of the
original straight tracks while planning. Exclude locked and grouped tracks.
Project start and end points into a common local frame and sort intervals by
lateral position. The neighbor limit is an edge-to-edge distance. Every
proposed span contains a selected run. An unrelated distant track cannot
split a span.

The selected waveform applies to the whole request. The solver searches at most 200 periods, beginning with the lowest-cost
candidate for the selected mode. Try both orientations. Check the actual
grid-rounded centerlines and copper radii against a Shapely spatial index.
Entry and exit vertices are intersections of offset lines. Keep endpoints
fixed, rejoin adjacent spans, verify the final copper gap and recheck the
aggregate delay allowance. A failed interval rejects the full request.
The [model](physical-model.md) describes the search objective and limits.

## Apply and recovery

Every input change invalidates the current preview. Apply consumes those
exact vertices, checks the live board fingerprint and selection, then sends
a grouped remove and create operation. Each new track inherits attributes
from its original run. An incomplete creation drops the open commit. A lost
response to the final commit requires checking the board and undo history.
No files are automatically saved and no retry is sent after a commit error.

The geometric preflight is deliberately conservative about pad, arc and
drawing envelopes. KiCad DRC remains necessary for actual custom rules,
copper pours, and constraints that the IPC interface does not expose.
