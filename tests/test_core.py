"""Analytical fixtures independent of the planner and KiCad."""

from math import pi

import pytest
from hypothesis import given
from hypothesis import strategies as st
from weavesync.core import Frame, leg


def test_full_period():
    angle, added = leg(5, 0.6)
    assert angle == pytest.approx(6.84277, abs=0.00001)
    assert 2 * added == pytest.approx(0.07174, abs=0.00001)


@given(st.floats(-pi, pi), st.floats(-300, 300), st.floats(-300, 300))
def test_board_round_trip(angle, x, y):
    f = Frame(angle)
    assert f.local(f.board(x, y)) == pytest.approx((x, y), abs=0.000001)
