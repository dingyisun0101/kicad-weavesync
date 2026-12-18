"""Immutable geometry, in mm. Round to KiCad's nm grid before validation."""

import itertools
from dataclasses import dataclass
from math import atan2, cos, degrees, dist, hypot, sin

from shapely import LineString
from shapely.geometry.base import BaseGeometry

Point = tuple[float, float]
EPS = 5e-6  # 5 nm for differences of separately quantized segments


class RoutingError(ValueError):
    """A specific reason why no safe complete edit could be offered."""


def snap(p: Point) -> Point:
    return (round(p[0], 6), round(p[1], 6))


def length(points: tuple[Point, ...]) -> float:
    return sum(dist(a, b) for a, b in itertools.pairwise(points))


def leg(x: float, y: float) -> tuple[float, float]:
    """Return absolute angle in degrees and added length for one straight leg."""
    return degrees(atan2(abs(y), x)), hypot(x, y) - x


@dataclass(frozen=True)
class Frame:
    """Rotation about the board origin. x runs along the traces, y across them."""

    angle: float

    def local(self, p: Point) -> Point:
        c, s = cos(self.angle), sin(self.angle)
        return (c * p[0] + s * p[1], -s * p[0] + c * p[1])

    def board(self, x: float, y: float) -> Point:
        c, s = cos(self.angle), sin(self.angle)
        return snap((c * x - s * y, s * x + c * y))


@dataclass(frozen=True)
class Track:
    """One original straight segment. Identity is the original board UUID."""

    uid: str
    net: str
    a: Point
    b: Point
    width: float = 0.15
    layer: str = "F.Cu"
    locked: bool = False

    @property
    def line(self) -> LineString:
        return LineString([self.a, self.b])


@dataclass(frozen=True)
class Obstacle:
    """Physical outline. A blank layer affects every layer, e.g. a board edge."""

    shape: BaseGeometry
    label: str
    layer: str = ""
    net: str = ""
    edge: bool = False


@dataclass(frozen=True)
class Snapshot:
    tracks: tuple[Track, ...]
    selected: frozenset[str]
    obstacles: tuple[Obstacle, ...] = ()
    revision: str = ""


@dataclass(frozen=True)
class Run:
    """Unbranched straight copper, including collinear split segments."""

    sources: tuple[Track, ...]
    lo: float
    hi: float
    offset: float

    @property
    def track(self) -> Track:
        return self.sources[0]


@dataclass(frozen=True)
class Group:
    frame: Frame
    runs: tuple[Run, ...]
    start: float
    end: float


@dataclass(frozen=True)
class Edit:
    """One connected replacement, with the outer endpoints of the original run."""

    run: Run
    points: tuple[Point, ...]

    @property
    def extra(self) -> float:
        return length(self.points) - sum(dist(t.a, t.b) for t in self.run.sources)


@dataclass(frozen=True)
class Pattern:
    group: Group
    start: float
    end: float
    amplitude: float
    periods: int
    angle: float
    gap: float
    waveform: str = "zigzag"


@dataclass(frozen=True)
class Plan:
    """The preview and transaction consume the same rounded vertices."""

    snapshot: Snapshot
    edits: tuple[Edit, ...]
    patterns: tuple[Pattern, ...]
    notes: tuple[str, ...] = ()
