"""Discover maximal intervals of constant membership on a selected layer."""

from collections import Counter
from itertools import pairwise
from math import atan2, dist, pi

from shapely import Point as Dot

from .core import EPS, Frame, Group, RoutingError, Run, Snapshot


def _runs(board: Snapshot, frame: Frame, layer: str) -> list[Run]:
    """Only erase artificial splits at degree-two points without a pad or via."""
    tracks = [t for t in board.tracks if t.layer == layer]
    degree = Counter(p for t in tracks for p in (t.a, t.b))
    anchors = [o for o in board.obstacles if not o.layer or o.layer == layer]
    pieces = []
    for t in tracks:
        (x, y), (u, v) = sorted((frame.local(t.a), frame.local(t.b)))
        if abs(y - v) <= EPS and u - x > EPS:
            pieces.append(Run((t,), x, u, (y + v) / 2))
    # Use shared endpoint identity instead of comparing all pairs of segments.
    joined: dict[tuple, Run] = {}
    for run in sorted(pieces, key=lambda r: r.lo):
        t = run.track
        a, b = sorted((t.a, t.b), key=frame.local)
        key = (a, t.net, t.width, t.locked)
        prev = joined.get(key)
        if (
            prev
            and degree[a] == 2
            and abs(prev.offset - run.offset) <= EPS
            and not any(o.shape.distance(Dot(a)) <= t.width / 2 + EPS for o in anchors)
        ):
            del joined[key]
            run = Run(prev.sources + (t,), prev.lo, run.hi, prev.offset)
        end = (b, t.net, t.width, t.locked)
        if end in joined:
            raise RoutingError(f"Overlapping duplicate copper on {t.net}.")
        joined[end] = run
    return list(joined.values())


def _clusters(active: list[Run], gap: float):
    """Locked tracks and unnamed copper divide clusters, even if very close."""
    pending: list[Run] = []
    for r in sorted(active, key=lambda row: row.offset):
        eligible = r.track.net and not r.track.locked
        if pending and (
            not eligible
            or r.offset - pending[-1].offset
            > gap + (pending[-1].track.width + r.track.width) / 2 + EPS
        ):
            yield pending
            pending = []
        if eligible:
            pending.append(r)
    if pending:
        yield pending


def detect(board: Snapshot, gap: float) -> tuple[Group, ...]:
    """Find all nearby parallel lanes for a selection of straight parallel seeds."""
    seeds = [t for t in board.tracks if t.uid in board.selected]
    if not seeds or len(seeds) != len(board.selected):
        raise RoutingError("Select a straight track or parallel tracks on one layer.")
    if any(t.locked or not t.net or dist(t.a, t.b) <= EPS for t in seeds):
        raise RoutingError("Choose unlocked straight tracks on assigned nets.")
    seed = max(seeds, key=lambda t: dist(t.a, t.b))
    dx, dy = seed.b[0] - seed.a[0], seed.b[1] - seed.a[1]
    frame = Frame(atan2(dy, dx) % pi)
    if any(
        t.layer != seed.layer or abs(frame.local(t.a)[1] - frame.local(t.b)[1]) > EPS for t in seeds
    ):
        raise RoutingError("Select parallel tracks on a single layer.")
    runs = _runs(board, frame, seed.layer)
    chosen = {r for r in runs if any(t.uid in board.selected for t in r.sources)}
    intervals: dict[tuple[Run, ...], list[Group]] = {}
    for target in chosen:
        nearby = [r for r in runs if r.hi > target.lo + EPS and r.lo < target.hi - EPS]
        cuts = sorted(
            {target.lo, target.hi}
            | {x for r in nearby for x in (r.lo, r.hi) if target.lo + EPS < x < target.hi - EPS}
        )
        for a, b in pairwise(cuts):
            if b - a <= EPS:
                continue
            mid = (a + b) / 2
            active = [r for r in nearby if r.lo < mid < r.hi]
            for lanes in _clusters(active, gap):
                if target not in lanes or len(lanes) < 2:
                    continue
                # A second selected member must not generate a duplicate edit.
                if target != next(r for r in lanes if r in chosen):
                    continue
                members = tuple(lanes)
                spans = intervals.setdefault(members, [])
                if spans and abs(spans[-1].end - a) <= EPS:
                    a = spans.pop().start
                spans.append(Group(frame, members, a, b))
    groups = tuple(
        sorted(
            (g for spans in intervals.values() for g in spans),
            key=lambda g: (g.start, g.runs[0].offset),
        )
    )
    if not groups:
        raise RoutingError("No shared parallel span. Check layer, locks and maximum neighbor gap.")
    return groups
