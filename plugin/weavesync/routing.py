"""Offset a common path, validate rounded copper, then assemble one edit per run."""

from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import combinations, pairwise
from math import atan, degrees, isfinite

from shapely import LineString, STRtree
from shapely.geometry.base import BaseGeometry

from .core import (
    EPS,
    Edit,
    Group,
    Pattern,
    Plan,
    Point,
    RoutingError,
    Run,
    Snapshot,
    length,
)
from .detection import detect
from .waveforms import WAVEFORMS, centerline, offset_vectors


@dataclass(frozen=True)
class Settings:
    """Design limits in mm. Amplitude is measured from the baseline to a peak."""

    neighbor: float = 0.55
    clearance: float = 0.10
    lead: float = 1.0
    amplitude: float = 0.3
    periods: int = 2
    edge: float = 0.5
    waveform: str = "zigzag"

    def check(self):
        if self.waveform not in WAVEFORMS:
            raise RoutingError(f"Unknown waveform {self.waveform!r}.")
        if not all(
            isfinite(v) and v > 0
            for v in (self.neighbor, self.clearance, self.lead, self.amplitude, self.edge)
        ):
            raise RoutingError("All dimensions must be positive finite numbers.")
        if not isinstance(self.periods, int) or not 1 <= self.periods <= 200:
            raise RoutingError("Use 1 to 200 whole periods.")


class Surroundings:
    """Index unchanged copper by centerline, keeping radius separate for exact gaps."""

    def __init__(self, board: Snapshot, layer: str):
        self.items: list[tuple[BaseGeometry, float, str, str, str, bool]] = [
            (t.line, t.width / 2, t.uid, t.net, t.net or "unnamed track", False)
            for t in board.tracks
            if t.layer == layer
        ]
        self.items.extend(
            (o.shape, 0.0, "", o.net, o.label, o.edge)
            for o in board.obstacles
            if o.layer in ("", layer)
        )
        self.margin = max(w for _, w, *_ in self.items)
        self.tree = STRtree([s[0] for s in self.items])

    def validate(self, run: Run, line: LineString, excluded: set[str], cfg: Settings):
        """Check new clearance and guard every old contact inside the changed span."""
        t = run.track
        original = LineString([line.coords[0], line.coords[-1]])
        search = max(cfg.edge, cfg.clearance) + self.margin + t.width / 2
        for i in sorted(self.tree.query(line.envelope.buffer(search))):
            shape, radius, uid, net, label, edge = self.items[i]
            if uid and uid in excluded:
                continue
            radius += t.width / 2
            if original.distance(shape) <= radius + EPS and t.net == net:
                raise RoutingError(f"{t.net} has an existing contact with {label} inside the span.")
            gap = line.distance(shape) - radius
            limit = cfg.edge if edge else cfg.clearance
            if gap < limit - EPS:
                raise RoutingError(
                    f"{t.net} near {label}: {gap:.4f} mm free, {limit:g} mm required."
                )


def paths(g: Group, cfg: Settings, sign: int = 1) -> tuple[Pattern, dict[Run, tuple[Point, ...]]]:
    """Intersect parallel offsets of incident lines, including both horizontal leads."""
    a, b = g.start + cfg.lead, g.end - cfg.lead
    if b - a <= EPS:
        raise RoutingError("Span too short for both straight leads.")
    step = (b - a) / (2 * cfg.periods)
    angle = atan(2 * cfg.amplitude / step)
    center = (g.runs[0].offset + g.runs[-1].offset) / 2
    extent = max(abs(r.offset - center) + r.track.width / 2 for r in g.runs)
    guide = centerline(cfg.waveform, b - a, sign * cfg.amplitude, cfg.periods, extent)
    vectors = tuple(offset_vectors(guide))
    result = {}
    for r in g.runs:
        d = r.offset - center
        vertices = [
            (a + x + d * nx, center + y + d * ny)
            for (x, y), (nx, ny) in zip(guide, vectors, strict=True)
        ]
        if (
            vertices[0][0] <= g.start + EPS
            or vertices[-1][0] >= g.end - EPS
            or any(nxt[0] - cur[0] <= EPS for cur, nxt in pairwise(vertices))
        ):
            raise RoutingError("Offset bends overlap. Increase leads or reduce the slope.")
        result[r] = tuple(g.frame.board(x, y) for x, y in vertices)
    minimum = float("inf")
    for p, q in pairwise(g.runs):
        gap = (
            LineString(result[p]).distance(LineString(result[q]))
            - (p.track.width + q.track.width) / 2
        )
        expected = q.offset - p.offset - (p.track.width + q.track.width) / 2
        if gap < cfg.clearance - EPS or abs(gap - expected) > EPS:
            raise RoutingError(
                f"Insufficient group gap between {p.track.net} and {q.track.net} ({gap:.4f} mm)."
            )
        minimum = min(gap, minimum)
    return Pattern(
        g, a, b, cfg.amplitude, cfg.periods, degrees(angle), minimum, cfg.waveform
    ), result


def _assemble(g: Group, run: Run, pieces: list[tuple[Point, ...]]) -> Edit:
    """Keep original split points outside each edited interval and exact terminal IDs in the plan."""
    frame = g.frame
    endpoints = sorted({p for t in run.sources for p in (t.a, t.b)}, key=frame.local)
    points = []
    cursor = 0
    for piece in pieces:
        while (
            cursor < len(endpoints)
            and frame.local(endpoints[cursor])[0] < frame.local(piece[0])[0] - EPS
        ):
            points.append(endpoints[cursor])
            cursor += 1
        points.extend(piece)
        while (
            cursor < len(endpoints)
            and frame.local(endpoints[cursor])[0] <= frame.local(piece[-1])[0] + EPS
        ):
            cursor += 1
    points.extend(endpoints[cursor:])
    if (
        points[0] != endpoints[0]
        or points[-1] != endpoints[-1]
        or not LineString(points).is_simple
        or any(frame.local(v)[0] <= frame.local(u)[0] for u, v in pairwise(points))
    ):
        raise RoutingError(f"Invalid replacement topology on {run.track.net}.")
    return Edit(run, tuple(points))


def plan(board: Snapshot, cfg: Settings, policy=None) -> Plan:
    """Find feasible candidates per interval. Any unresolved conflict blocks the whole plan."""
    if policy and policy.preferred_angle is not None:
        policy.check()
        try:
            return _plan(board, cfg, policy)
        except RoutingError:
            # A first span may have consumed the next span's budget. Retry
            # the whole request at minimum feasible sweep, never part of it.
            return _plan(board, cfg, replace(policy, preferred_angle=None))
    return _plan(board, cfg, policy)


def _plan(board: Snapshot, cfg: Settings, policy) -> Plan:
    cfg.check()
    groups = detect(board, cfg.neighbor)
    world = Surroundings(board, groups[0].runs[0].track.layer)
    pieces = defaultdict(list)
    patterns = []
    notes = []
    spent: dict[str, float] = defaultdict(float)
    if policy:
        policy.check()
        notes.append(policy.summary())
    for group in groups:
        excluded = {t.uid for r in group.runs for t in r.sources}
        if policy and policy.already_crosses(group):
            notes.append("A span already crosses the weave at a suitable angle. Left unchanged.")
            continue
        if policy:
            remaining = policy.budget / policy.delay - max(spent[r.track.net] for r in group.runs)
            choices = policy.candidates(group, cfg, remaining)
        else:
            choices = [cfg]
        failure = None
        found = False
        for choice in choices:
            for sign in (1, -1):
                try:
                    pattern, curves = paths(group, choice, sign)
                    added: dict[str, float] = defaultdict(float)
                    for r, points in curves.items():
                        line = LineString(points)
                        world.validate(r, line, excluded, choice)
                        added[r.track.net] += length(points) - (pattern.end - pattern.start)
                    if policy:
                        policy.check_added(added, spent)
                except RoutingError as err:
                    # Preserve the reason the best candidate failed. Later,
                    # denser patterns may hit unrelated curvature limits.
                    if failure is None:
                        failure = str(err)
                    continue
                patterns.append(pattern)
                for r, points in curves.items():
                    pieces[r].append(points)
                for net, value in added.items():
                    spent[net] += value
                found = True
                break
            if found:
                break
        if not found:
            failure = failure or "No candidate meets the weave traversal and angle constraints."
            raise RoutingError(f"Cannot route {group.end - group.start:.2f} mm span. {failure}")
    if not patterns:
        raise RoutingError("Already angled across the weave. No routing changes needed.")
    edits = tuple(_assemble(groups[0], r, ps) for r, ps in pieces.items())
    if policy:
        actual: dict[str, float] = defaultdict(float)
        for e in edits:
            actual[e.run.track.net] += e.extra
        policy.check_added(actual, {})
    for e, f in combinations(edits, 2):
        # The complete runs include the joins between adjacent patterns.
        clearance = (
            LineString(e.points).distance(LineString(f.points))
            - (e.run.track.width + f.run.track.width) / 2
        )
        if e.run.track.net != f.run.track.net and clearance < cfg.clearance - EPS:
            raise RoutingError(
                f"Joined spans violate clearance on {e.run.track.net} and {f.run.track.net}."
            )
    return Plan(board, edits, tuple(patterns), tuple(notes))
