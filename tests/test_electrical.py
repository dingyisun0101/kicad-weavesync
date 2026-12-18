from dataclasses import replace

import pytest
from weavesync.core import RoutingError, Snapshot, Track
from weavesync.electrical import MATERIALS, SIGNALS, Policy, phase_budget
from weavesync.routing import Settings, plan

board = Snapshot(
    (Track("1", "P", (0, 0), (30, 0)), Track("2", "N", (0, 0.45), (30, 0.45))), frozenset("1")
)
policy = Policy(0.2, 0.4, 0, 10, 6, angle=3)


def test_presets_and_phase():
    assert MATERIALS["106"] == pytest.approx((25.4 / 56, 25.4 / 56))
    assert all(v["extra_ps"] > 0 for v in SIGNALS.values())
    assert phase_budget(5, 9) == pytest.approx(5)
    with pytest.raises(RoutingError):
        phase_budget(0, 9)
    with pytest.raises(RoutingError, match="above"):
        plan(board, Settings(), replace(policy, budget=phase_budget(50, 1)))
    with pytest.raises(RoutingError, match="pitches"):
        plan(board, Settings(), replace(policy, warp=0))


def test_crossing_projection():
    def choose(**overrides):
        return plan(board, Settings(), replace(policy, **overrides)).patterns[0]

    assert choose().amplitude >= 0.3
    assert choose(orientation=90).amplitude == pytest.approx(0.6)
    assert choose(warp=0.5).amplitude == pytest.approx(0.75)
    assert choose(orientation=2).angle >= 5 - 1e-6
    with pytest.raises(RoutingError, match="Already angled"):
        choose(orientation=30)
    with pytest.raises(RoutingError, match="No candidate"):
        choose(limit=0.05)


def test_whole_net_budget():
    a = Track("a", "P", (0, 0), (40, 0))
    b = Track("b", "N", (0, 0.4), (20, 0.4))
    c = Track("c", "C", (20, 0.4), (40, 0.4))
    s = Snapshot((a, b, c), frozenset("a"))
    with pytest.raises(RoutingError, match="P needs"):
        plan(s, Settings(), replace(policy, budget=0.25))


def test_frequency_steers_geometry_and_respects_grid_budget():
    angles = []
    for ghz in (5, 20):
        p = replace(policy, budget=phase_budget(ghz, 5), preferred_angle=7)
        result = plan(board, Settings(), p)
        angles.append(result.patterns[0].angle)
        assert max(e.extra for e in result.edits) * p.delay <= p.budget + 0.00003
    assert angles[0] == pytest.approx(7)
    assert 3 < angles[1] < angles[0]


def test_invalid_frequency_target_must_not_fall_back():
    with pytest.raises(RoutingError, match="Target angle"):
        plan(board, Settings(), replace(policy, preferred_angle=1))
