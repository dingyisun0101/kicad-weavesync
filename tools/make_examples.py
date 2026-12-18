"""Generate a small self-contained KiCad fixture with five independent test areas."""

from math import cos, radians, sin
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5


def generate():
    parts = [
        """(kicad_pcb (version 20240108) (generator "weavesync")
    (general (thickness 1.6)) (paper "A4")
    (layers (0 "F.Cu" signal) (31 "B.Cu" signal)
        (35 "F.Paste" user "F.Paste") (37 "F.SilkS" user "F.Silkscreen")
        (39 "F.Mask" user "F.Mask") (44 "Edge.Cuts" user))
    (setup (pad_to_mask_clearance 0))
    (net 0 "")"""
    ]
    nets = []

    def uid(key):
        return str(uuid5(NAMESPACE_URL, "weavesync/" + key))

    def track(net, y, a=0, b=40, angle=0, offset=0):
        nets.append(net)
        i = len(nets)
        theta = radians(angle)

        def at(x):
            return f"{105 + x * cos(theta) - offset * sin(theta):.6f} {y + x * sin(theta) + offset * cos(theta):.6f}"

        parts.append(f'(net {i} "{net}")')
        for j, x in enumerate((a, b)):
            ref = f"TP{2 * i - 1 + j}"
            parts.append(f'''(footprint "WeaveSync_TestPad" (layer "F.Cu")
                (uuid "{uid(ref)}") (at {at(x)})
                (property "Reference" "{ref}" (at 0 0) (layer "F.SilkS") hide
                    (effects (font (size 1 1) (thickness 0.15))))
                (property "Value" "Test" (at 0 0) (layer "F.SilkS") hide
                    (effects (font (size 1 1) (thickness 0.15))))
                (attr smd board_only exclude_from_pos_files exclude_from_bom)
                (pad "1" smd circle (at 0 0) (size 0.30 0.30) (layers "F.Cu")
                  (net {i} "{net}") (uuid "{uid(ref + "pad")}")))''')
        parts.append(
            f'(segment (start {at(a)}) (end {at(b)}) (width 0.20) (layer "F.Cu") (net {i}) (uuid "{uid(net)}"))'
        )

    track("PAIR_P", 65)
    track("PAIR_N", 65.6)
    track("BUS_A", 71)
    track("BUS_B", 71.6, 5, 35)
    track("BUS_C", 72.2, 12, 28)
    track("ROT_P", 77, angle=12)
    track("ROT_N", 77, angle=12, offset=0.6)
    track("TIGHT_P", 91)
    track("TIGHT_N", 91.6)
    track("BLOCK_P", 97)
    track("BLOCK_N", 97.6)
    for x, y, h in [(115, 92.05, 1), (106, 96.1, 0.5), (106, 98, 0.5)]:
        end = x + (2 if y < 93 else 38)
        parts.append(f'''(zone (net 0) (net_name "") (layer "F.Cu") (uuid "{uid(str(y))}")
          (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.1)
          (keepout (tracks not_allowed) (vias allowed) (pads allowed) (copperpour allowed) (footprints allowed))
          (fill (thermal_gap 0.3) (thermal_bridge_width 0.3))
          (polygon (pts (xy {x} {y})(xy {end} {y})(xy {end} {y + h})(xy {x} {y + h}))))''')
    parts.append(
        f'(gr_rect (start 101 61) (end 149 102) (stroke (width .05) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{uid("outline")}"))'
    )
    return "\n".join([*parts, ")", ""])


if __name__ == "__main__":
    (Path(__file__).resolve().parents[1] / "examples" / "weave-lab.kicad_pcb").write_text(
        generate()
    )
