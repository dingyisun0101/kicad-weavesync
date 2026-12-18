"""Known parallel intervals and topology boundaries."""

from math import pi

import pytest
from shapely import Point
from weavesync.core import Frame, Obstacle, RoutingError, Snapshot, Track
from weavesync.detection import detect


@pytest.mark.parametrize("angle", [0, pi / 2, pi / 4, 2.4])
def test_membership(angle):
    f = Frame(angle)
    board = Snapshot(
        tuple(
            Track(n, n, f.board(b, y), f.board(a, y))
            for n, a, b, y in [
                ("A", 0, 40, 0),
                ("B", 5, 35, 0.45),
                ("C", 12, 28, 0.9),
                ("far", 9, 13, 4),
            ]
        ),
        frozenset("AB"),
    )
    groups = detect(board, 0.4)
    assert ["".join(r.track.net for r in g.runs) for g in groups] == ["AB", "ABC", "AB"]
    assert [g.start for g in groups] == pytest.approx([5, 12, 28], abs=5e-6)
    assert [g.end for g in groups] == pytest.approx([12, 28, 35], abs=5e-6)


def test_merge_and_junction():
    traces = (
        Track("a", "N", (0, 0), (10, 0)),
        Track("b", "N", (20, 0), (10, 0)),
        Track("c", "C", (0, 0), (20, 0.4)),
    )
    lane = Track("d", "D", (0, 0.4), (20, 0.4))
    board = Snapshot((*traces[:2], lane), frozenset("a"))
    assert detect(board, 0.4)[0].end == 20
    branch = Track("x", "N", (10, 0), (10, -3))
    assert detect(Snapshot((*board.tracks, branch), board.selected), 0.4)[0].end == 10
    via = Obstacle(Point(10, 0).buffer(0.1), "via")
    assert detect(Snapshot(board.tracks, board.selected, (via,)), 0.4)[0].end == 10


def test_locked_and_other_layer():
    tracks = tuple(
        Track(n, n, (0, y), (20, y), locked=(n == "B"))
        for n, y in zip("ABC", [0, 0.2, 0.4], strict=True)
    )
    with pytest.raises(RoutingError, match="No shared"):
        detect(
            Snapshot((*tracks, Track("d", "D", (0, 0.3), (20, 0.3), layer="B.Cu")), frozenset("A")),
            1,
        )
