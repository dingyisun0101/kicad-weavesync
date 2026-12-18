"""Local centerline shapes and the geometry shared by all lanes."""

from collections.abc import Iterator
from itertools import pairwise
from math import ceil, cos, hypot, pi, sin, sqrt

from .core import Point, RoutingError

WAVEFORMS = ("zigzag", "sine")
SINE_TOLERANCE = 0.002  # mm, interpolation error before coordinate rounding
_QUADRATURE = tuple(cos((i + 0.5) * pi / 64) for i in range(32))


def sine_slope_limit(extra_ratio: float) -> float:
    """Maximum peak-to-trough chord slope allowed by fractional extra length."""
    lo, hi = 0.0, 2 / pi
    for _ in range(36):
        slope = (lo + hi) / 2
        peak = slope * pi / 2
        ratio = sum(hypot(1, peak * c) for c in _QUADRATURE) / len(_QUADRATURE)
        if ratio <= 1 + extra_ratio:
            lo = slope
        else:
            hi = slope
    return lo


def _sine(span: float, amplitude: float, periods: int) -> Iterator[Point]:
    """Sample the sine with eased end quarters and exact peak/zero samples."""
    m = max(8, ceil(pi / 4 * sqrt(abs(amplitude) / SINE_TOLERANCE)))
    count = 4 * m * periods
    for i in range(1, count):
        if i < m or i > count - m:
            u = min(i, count - i) / m
            y = (1 - cos(pi * u)) / 2
            if i > count - m:
                y = -y
        else:
            y = sin(pi * (i % (4 * m)) / (2 * m))
        yield span * i / count, amplitude * y


def centerline(
    shape: str, span: float, amplitude: float, periods: int, extent: float
) -> list[Point]:
    """Construct one local path. Signed amplitude determines the first side."""
    step = span / (2 * periods)
    slope = 2 * abs(amplitude) / step
    if shape == "sine":
        k = pi / step
        if abs(amplitude) * k > 1 + 1e-12:
            raise RoutingError("Sine slope exceeds 45°. Reduce amplitude or periods.")
        if extent * 2 * abs(amplitude) * k * k >= 1:
            raise RoutingError(
                "Sine turns are too tight for the group width. Reduce amplitude or periods."
            )
        points = _sine(span, amplitude, periods)
    elif shape == "zigzag":
        if slope > 1 + 1e-12:
            raise RoutingError("Slope exceeds 45°. Reduce amplitude or periods.")
        points = (
            ((j + 0.5) * step, amplitude * (1 if j % 2 == 0 else -1)) for j in range(2 * periods)
        )
    else:
        raise RoutingError(f"Unknown waveform {shape!r}.")
    return [(0.0, 0.0), *points, (span, 0.0)]


def offset_vectors(points: list[Point]) -> Iterator[Point]:
    """Intersect both unit-offset lines at each join, including horizontal leads.

    The intersection vector has dot product one with each incident normal.
    Scale it by the signed lane offset to preserve perpendicular spacing.
    """
    normals = [(0.0, 1.0)]
    for (x, y), (u, v) in pairwise(points):
        size = hypot(u - x, v - y)
        normals.append(((y - v) / size, (u - x) / size))
    normals.append((0.0, 1.0))
    for (nx, ny), (mx, my) in pairwise(normals):
        denom = 1 + nx * mx + ny * my
        yield (nx + mx) / denom, (ny + my) / denom
