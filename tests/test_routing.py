"""Invariants measured on final grid-rounded paths."""

from math import pi

import pytest
from hypothesis import given
from hypothesis import strategies as st
from shapely import LineString, box
from weavesync.core import EPS, Frame, Obstacle, RoutingError, Snapshot, Track
from weavesync.routing import Settings, plan


def pair(angle=0, obstacles=()):
    f = Frame(angle)
    return Snapshot(
        tuple(
            Track(n, n, f.board(0, y), f.board(40, y), w)
            for n, y, w in (("A", 0, 0.16), ("B", 0.4, 0.24))
        ),
        frozenset("A"),
        obstacles,
    )


@given(st.floats(0, pi), st.integers(1, 6))
def test_offset_geometry(angle, n):
    board = pair(angle)
    out = plan(board, Settings(periods=n))
    a, b = out.edits
    for e in out.edits:
        assert {e.points[0], e.points[-1]} == {e.run.track.a, e.run.track.b}
    assert LineString(a.points).distance(LineString(b.points)) == pytest.approx(0.4, abs=EPS)
    assert a.extra == pytest.approx(b.extra, abs=EPS)
    assert a.extra > 0


def test_staggered_bus():
    board = Snapshot(
        tuple(
            Track(n, n, (a, y), (b, y))
            for n, a, b, y in [("A", 0, 40, 0), ("B", 5, 35, 0.45), ("C", 12, 28, 0.9)]
        ),
        frozenset("A"),
    )
    out = plan(board, Settings(periods=1))
    assert len(out.patterns) == 3
    assert len(out.edits) == 3
    assert out.edits[0].points[1][0] > 5
    assert out.edits[0].points[-2][0] < 35


def test_obstacle_and_reversal():
    upper = Obstacle(box(5.5, 0.69, 6, 0.8), "via")
    out = plan(pair(obstacles=(upper,)), Settings())
    assert out.edits[0].points[2][1] < 0
    with pytest.raises(RoutingError, match="via"):
        plan(pair(obstacles=(upper, Obstacle(box(5.5, -0.4, 6, -0.25), "via"))), Settings())


def test_anchor_inside_span():
    with pytest.raises(RoutingError, match="existing contact"):
        plan(pair(obstacles=(Obstacle(box(7, -0.1, 8, 0.1), "pad", net="A"),)), Settings())
