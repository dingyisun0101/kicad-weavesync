# Install and use WeaveSync

## Requirements

Use KiCad PCB Editor 10.0.8 and CPython 3.11 or newer with Tk, pip and
venv support. The tested platform is Ubuntu Linux x86-64 with Python 3.13.
Run `python -m tkinter` in the intended interpreter to check Tk support.

1. Extract the distribution ZIP into the **plugins** directory in KiCad's
   versioned user data directory. On the tested Linux system the manifest
   is at `~/.local/share/kicad/10.0/plugins/weavesync/plugin.json`. With a
   source checkout, copy the entire `plugin` directory there as `weavesync`.
   This is a manual IPC plugin install.
2. In KiCad Preferences, enable the IPC API and choose the Python interpreter
   with Tk support. Restart PCB Editor. Allow time for KiCad to prepare its
   environment and install packages from `requirements.txt`. First launch may
   need internet access. Look for the teal and orange double zigzag icon.
3. If the action is missing, check the plugin list and interpreter. After
   changing Python or requirements, use **Recreate Plugin Environment** on
   the plugin action in Preferences. See the
   [KiCad IPC guide](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/for-addon-developers/).

## First run

Open a copy of `weave-lab.kicad_pcb`. Select one straight segment of the
upper pair and click **WeaveSync**. Choose **LVDS** and **2116** to exercise
the nominal starting settings. Click **Preview**. Inspect both listed nets,
the added length, estimated extra flight time and group gap. Scroll to zoom,
drag to pan, and use **Show original** to compare. Turn off the comparison
before pressing **Apply group**. Run KiCad DRC with zones refilled. One
Undo restores the original copper.

The second row is a staggered bus. Select BUS_A and set **Custom** warp and
fill pitches to 0.20 mm for this synthetic case. The middle span includes all
three tracks. The third row is rotated 12° and already crosses the default
weave. Try a 12° warp setting to align it. The fourth row forces an obstacle
check. The bottom pair is deliberately blocked and should stay unchanged.

## Waveform

Use **Waveform → Sine** for smooth waves or keep **Zigzag** for straight
diagonal legs. Either waveform works with all three routing controls.
Changing the waveform clears the previous preview. Click **Preview** again
before applying. In Engineering mode, try Sine with 0.60 mm amplitude and
two periods on the upper pair.

The sine centerline eases into and out of the straight leads. Each trace
uses many short, editable segments. The minimum and target angles refer to
the chord joining a peak to the next trough. The instantaneous slope passes
through zero at the peaks. Check the resulting extra delay in the preview,
since a sine wave adds more length than a zigzag with the same amplitude
and period. If the turns are too tight for the group, reduce the amplitude
or number of periods. No improvement in electrical skew over zigzag routing
has been measured.

## Design inputs

- **Signal profile** supplies an editable extra-delay allowance and minimum
  crossing angle. Presets are examples. Use your timing budget and the
  board manufacturer's stackup for production routing.
- **Effective frequency** converts the allowed extra phase in degrees and
  frequency in GHz to an additional flight-time limit. It aims for the
  target tilt up to the angle that budget supports. A tighter budget can
  exclude every candidate. Frequency alone cannot identify a weave pitch.
- **Engineering** uses a manual amplitude in mm and integer period count for
  each common span. It skips electrical estimates and automatic weave checks.
- **Weave** supplies nominal pitches, or enter measured values perpendicular
  to each set of yarns. Set warp direction in degrees from board +X toward +Y.
  Confirm panel rotation. Unit delay in ps/mm is for this signal layer.
  **Save layer** stores material and spacing preferences locally under
  `~/.weavesync/` by board path and layer. No board changes occur on save.
- **Max. neighbor gap** is the largest edge gap in mm at which parallel traces
  may join the group. Check every member, including unselected neighbors.
  Enter copper clearance, board-edge clearance and straight lead length in mm.
  Leads refer to the center path. Individual joins shift slightly for spacing.

## Boundaries

Select parallel straight tracks on one layer. Only shared spans are changed.
The planner respects locks, contact points and track keepouts. It conservatively
bounds pads, arcs and some graphics, so an apparently open corridor can fail.
Reduce the neighbor limit to exclude unrelated traces or select a different
run. A span too short for the configured pattern blocks the edit. **Refresh
selection** after changing the board or selection.

WeaveSync writes ordinary straight segments. It does not shove unrelated
copper or create native tuning objects. KiCad 10 IPC does not expose all
project rules. Set clearance values explicitly and run KiCad DRC after
refilling zones. Check reference-plane continuity, special net classes, pad
clearance overrides, copper pours, impedance and timing separately. The
preview estimates added delay in a uniform medium. It cannot measure or
certify residual weave skew. If the IPC connection drops during Apply,
inspect the board and undo history before attempting another edit.
