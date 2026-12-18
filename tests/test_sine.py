"""Check actual offset copper against independent sine and delay references."""

from dataclasses import replace
from itertools import pairwise
from math import pi, sin

import pytest
from shapely import LineString, box
from weavesync.core import EPS, Frame, Obstacle, RoutingError, Snapshot, Track
from weavesync.electrical import Policy, phase_budget
from weavesync.routing import Settings, plan
from weavesync.waveforms import SINE_TOLERANCE, centerline


def pair(angle=0, obstacles=()):
    frame = Frame(angle)
    lanes = tuple(
        Track(net, net, frame.board(0, y), frame.board(40, y), width)
        for net, y, width in (("P", 0, 0.15), ("N", 0.6, 0.25))
    )
    return Snapshot(lanes, frozenset({"P"}), obstacles)


@pytest.mark.parametrize("n,amp", [(1, 0.1), (2, 0.6), (3, 1.1)])
def test_sine_interpolation(n, amp):
    span = 40
    guide = centerline("sine", span, amp, n, 0.3)
    assert guide[0] == (0, 0) and guide[-1] == (span, 0)
    assert sum(y == amp for _, y in guide) == n
    assert sum(y == -amp for _, y in guide) == n
    assert len(guide) > 32
    for (x, y), (u, v) in pairwise(guide):
        # Evaluate at chord midpoints, including the raised-cosine joins.
        t = 2 * pi * n * (x + u) / (2 * span)
        if t < pi / 2:
            ref = amp * sin(t) ** 2
        elif t > 2 * pi * n - pi / 2:
            ref = -amp * sin(t) ** 2
        else:
            ref = amp * sin(t)
        assert abs((y + v) / 2 - ref) <= SINE_TOLERANCE


@pytest.mark.parametrize("angle", [0, pi / 2, pi / 9, 2.4])
def test_grid_rounded_offsets(angle):
    out = plan(pair(angle), Settings(waveform="sine", amplitude=0.65, periods=3))
    assert out.patterns[0].waveform == "sine"
    p, q = out.edits
    for e in out.edits:
        assert {e.points[0], e.points[-1]} == {e.run.track.a, e.run.track.b}
        assert LineString(e.points).is_simple
    assert p.extra == pytest.approx(q.extra, abs=EPS)
    # Every chord must be spaced correctly, including the joins to straight copper.
    for a, b in zip(pairwise(p.points), pairwise(q.points), strict=True):
        assert LineString(a).distance(LineString(b)) == pytest.approx(0.6, abs=EPS)


def test_sine_takes_obstacle_into_account():
    top = Obstacle(box(5.6, 0.85, 5.9, 0.92), "top via")
    bottom = Obstacle(box(5.6, -0.4, 5.9, -0.25), "bottom via")
    cfg = Settings(waveform="sine")
    out = plan(pair(obstacles=(top,)), cfg)
    assert out.edits[0].points[2][1] < 0
    with pytest.raises(RoutingError, match="via"):
        plan(pair(obstacles=(top, bottom)), cfg)


def test_shape_limits_and_unchanged_default():
    assert plan(pair(), Settings()) == plan(pair(), Settings(waveform="zigzag"))
    with pytest.raises(RoutingError, match="waveform"):
        plan(pair(), Settings(waveform="unknown"))
    with pytest.raises(RoutingError, match="slope"):
        plan(pair(), Settings(waveform="sine", periods=10, amplitude=1))
    with pytest.raises(RoutingError, match="too tight"):
        centerline("sine", 5, 0.5, 1, 1)


def test_sine_added_length_and_frequency():
    cfg = Settings(waveform="sine")
    policy = Policy(0.2, 0.2, 0, 5, 6, angle=3, preferred_angle=7)
    first = plan(pair(), cfg, policy)
    assert first.edits[0].extra > plan(pair(), Settings(), policy).edits[0].extra
    tight = replace(policy, budget=phase_budget(20, 5))
    result = plan(pair(), cfg, tight)
    assert result.patterns[0].angle < first.patterns[0].angle
    for e in result.edits:
        assert 0.98 * tight.budget < e.extra * tight.delay <= tight.budget + EPS
    with pytest.raises(RoutingError, match="above"):
        plan(pair(), cfg, replace(policy, budget=0.01))
