# Model and limits

## Objective

On a selected straight run, move two or more neighboring tracks across the
glass yarns together. Preserve their terminal connections, transverse order,
nominal perpendicular gaps and widths. A change in group membership ends
one pattern and starts a new one. Avoid extra copper length when several
patterns satisfy the same constraints.

A homogeneous propagation speed is useful for computing a *common added flight
time*. It cannot predict the difference between a lane over glass and a lane
over resin. No result here certifies residual skew, impedance or a protocol.
See [AMD XAPP1392](https://docs.amd.com/r/en-US/xapp1392-pcb-chan-design-guidelines/Intra-pair-Trace-Length-Matching)
for the mechanism and mitigation options.

## Geometry

All internal distances are in millimeters. A unit vector along the run and
its left normal in board coordinates form a local frame. Positive angles
turn toward increasing Y from increasing X. The warp angle is relative to
the board, including any panel rotation. The two pitches are measured
*perpendicular* to their respective yarns. Use fabrication data for the
dielectric adjacent to this signal layer. A single effective weave cannot
resolve several independently rotated plies.

For a full leg with longitudinal projection L and transverse travel W,

- angle = atan(W / L)
- length = hypot(L, W)
- ideal excess length = hypot(L, W) − L

A pattern with n periods over distance D has L = D / (2n) and amplitude
W / 2. Start and finish on the original baseline with half legs. For
L = 5 mm and W = 0.6 mm, the angle is 6.843° and one period adds 0.0717 mm.
The optimizer checks the full-leg transverse projection onto each yarn normal
for both signs of slope. Use three pitches for a weave-aligned pass by
default, following [Altera AN 528, Figure 14](https://docs.altera.com/api/khub/documents/nJxHAiCEO5vHsSh63C27Qw/content#page=17).
This is a configurable layout guideline. End transitions are truncated.
Material registration and actual manufacturing tolerances remain unknown.

For each lane offset d, shift both incident lines by d along their unit
normals and intersect them at each corner. Straight leads at both ends
preserve the endpoints. Quantize vertices to the 1 nm board grid before
measuring lengths and clearances. The geometry tests allow 5 nm for
rounding and collinearity. Measure copper gap as centerline separation
less both half widths. Reject crossings, reversals or unavailable space.

## Timing and selection

For an effective frequency f in GHz and allowed extra phase φ in degrees,
the extra flight-time budget is 1000 φ / (360 f) ps. With a specified
positive layer delay in ps/mm, multiply each lane's excess length by
that delay and sum across affected spans on the same net. This bounds
added latency, not inter-lane skew. A profile may instead specify an
explicit extra-flight-time allowance. Presets are editable design
assumptions. A clock rate or data rate does not determine a material pitch.

Auto mode uses the board material, crossing constraints and latency budget.
Manual mode specifies an amplitude and a whole number of periods per span.
A clearance failure or missing input is never an instruction to change one
lane independently. Inspect the preview and run the board's own design-rule
checker after applying.

## Frequency mode

The target tilt is a routing preference relative to the straight run. The
default 7° is editable. For a treated baseline D and remaining extra length
B = budget / unit delay − length already added, the ideal delay limit caps
the target at acos(D / (D + B)). This follows from the length of an angled
leg. Candidate sweeps closest to that capped target are tried first, with
less added length and fewer bends breaking ties. Crossing constraints and
the final rounded length budget still take precedence. If an earlier span
uses too much of the shared budget the planner retries the whole selection
at minimum feasible sweep. This is a bounded search rather than a proof
that no other routing exists.
