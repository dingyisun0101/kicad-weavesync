"""Render a deterministic, equally scaled before/after inspection plate as SVG."""

from pathlib import Path

from weavesync.core import Snapshot, Track
from weavesync.routing import Settings, plan


def render() -> str:
    board = Snapshot(
        tuple(
            Track(n, n, (a, y), (b, y))
            for n, a, b, y in [("A", 0, 40, 0), ("B", 5, 35, 0.45), ("C", 12, 28, 0.9)]
        ),
        frozenset("A"),
    )
    result = plan(board, Settings(periods=1))
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 424" width="1320" height="424">',
        '<rect width="1320" height="424" fill="#102437"/>',
        '<g fill="#eaf3f7" font-family="DejaVu Sans, sans-serif" font-size="17">',
    ]

    def text(x, y, s, size=17, color="#eaf3f7"):
        lines.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{s}</text>')

    text(60, 45, "WeaveSync   /   Shared parallel spans", 26)
    text(60, 91, "Original copper")
    text(60, 221, "Synchronized offsets")
    for x in [5, 12, 28, 35]:
        xp = 60 + x * 30
        lines.append(f'<path d="M{xp} 104 V324" stroke="#7299b6" stroke-dasharray="3 6"/>')
        text(xp - 15, 344, f"{x} mm", 14, "#bdd1e2")
    for i, (edit, color) in enumerate(
        zip(result.edits, ("#ffb260", "#65dbcb", "#cbabff"), strict=True)
    ):
        t = edit.run.track
        for base, points in [(128, [t.a, t.b]), (260, edit.points)]:
            pts = " ".join(f"{60 + x * 30:.4f},{base + y * 30:.4f}" for x, y in points)
            lines.append(
                f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="{30 * t.width}"/>'
            )
        text(60 + 225 * i, 393, f"{t.net}    +{edit.extra:.4f} mm", 18, color)
    gap = min(p.gap for p in result.patterns)
    text(810, 393, f"Minimum group gap    {gap:.4f} mm", 18)
    return "\n".join([*lines, "</g></svg>", ""])


if __name__ == "__main__":
    (Path(__file__).resolve().parents[1] / "docs" / "geometry.svg").write_text(render())
