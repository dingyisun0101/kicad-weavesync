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
at minimum feasible sweep. This bounded search cannot prove
that no other routing exists.

## Sine waveform

For n whole periods over distance D, set k = 2πn / D. In local coordinates
the common centerline is y = A sin(kx), with amplitude A, between the first
and last extrema. Over the opening quarter period use
y = A(1 − cos(2kx)) / 2. Reflect that transition through the midpoint for
the last quarter. This keeps the endpoints on the baseline, matches the
horizontal leads with zero analytic slope, and retains exactly n crests and
n troughs. The planner can reflect the whole waveform to avoid obstacles.

The pitch and angle tests refer to the chord between opposite extrema,
with L = D / (2n) and W = 2A. The local tangent is horizontal at the extrema.
The maximum slope is Ak = πW / (2L) and is limited to 1 (45°). The maximum
curvature is 2Ak² on the end transitions. Reject any group whose outer
copper extent from the common axis reaches the corresponding radius.

KiCad receives an offset polyline. At m equal steps per quarter wave,
the interpolation bound max|y″| times step² / 8 is Aπ² / (16m²). Choose
at least eight steps per quarter and keep that bound at or below 0.002 mm
on the centerline before rounding. Intersect adjacent offset chords at
each vertex. Validate the resulting gaps, obstacles and lengths on the
actual 1 nm grid. The first and last finite chords approximate the smooth
joins, so the output has small angular steps.

In frequency mode the ideal length ratio is the mean of
sqrt(1 + (Ak cos u)²) over a quarter cycle. The two end transitions have
the same mean. Estimate this ratio at 32 midpoint samples and use bisection
to cap the requested chord slope by the remaining delay budget. The rounded
copper length is the final timing check. No electrical improvement over the
zigzag waveform is assumed.
