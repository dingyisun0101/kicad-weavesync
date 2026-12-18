"""Read a live KiCad board and apply one validated plan with one undo entry."""

import re
from hashlib import sha256
from itertools import pairwise

from kipy import board_types as bt
from kipy import errors
from kipy.geometry import Vector2
from kipy.kicad import KiCad
from kipy.proto.board.board_types_pb2 import BoardLayer
from shapely import LineString, Polygon, box
from shapely import Point as Dot

from ..core import Obstacle, Plan, Point, RoutingError, Snapshot, Track

NM = 1_000_000
EDITOR_ERRORS = (
    errors.ApiError,
    errors.ConnectionError,
    errors.FutureVersionError,
    ValueError,
    RuntimeError,
    OSError,
    KeyError,
)


def _mm(v) -> Point:
    return v.x / NM, v.y / NM


def _grid(p: Point):
    return Vector2.from_xy(round(p[0] * NM), round(p[1] * NM))


def _boxes(board, items):
    """Use conservative IPC bounding boxes for pads, arcs and unsupported graphics."""
    if not items:
        return
    bounds = board.get_item_bounding_box(items)
    if len(bounds) != len(items):
        raise RoutingError("KiCad could not bound every board item. Refresh the board.")
    for item, b in zip(items, bounds, strict=True):
        x, y = _mm(b.pos)
        w, h = _mm(b.size)
        yield item, box(x, y, x + w, y + h)


def _obstacles(board, layer, tracks):
    """Collect physical exclusion areas for the selected layer only."""
    pads = [
        p for p in board.get_pads() if layer in p.padstack.layers or p.padstack.drill.diameter.x > 0
    ]
    for p, shape in _boxes(board, pads):
        yield Obstacle(shape, "pad " + p.net.name, net=p.net.name)
    for v in board.get_vias():
        yield Obstacle(
            Dot(_mm(v.position)).buffer(
                max(max(layer.size.x, layer.size.y) for layer in v.padstack.copper_layers)
                / (2 * NM)
                / 0.9999,
                quad_segs=64,
            ),
            "via " + v.net.name,
            net=v.net.name,
        )
    for arc, shape in _boxes(board, [t for t in tracks if isinstance(t, bt.ArcTrack)]):
        yield Obstacle(shape, "arc " + arc.net.name, net=arc.net.name)
    for zone in board.get_zones():
        if (
            layer not in zone.layers
            or not zone.is_rule_area()
            or not zone.rule_area_settings.keepout_tracks
        ):
            continue
        nodes = zone.outline.outline.nodes
        if any(n.has_arc for n in nodes) or len(zone.proto.outline.polygons) > 1:
            yield Obstacle(next(_boxes(board, [zone]))[1], "curved keepout")
        else:
            area = Polygon([_mm(n.point) for n in nodes])
            if not area.is_valid:
                raise RoutingError("Invalid keepout polygon in board data.")
            yield Obstacle(area, "track keepout")
    edge_layer = BoardLayer.BL_Edge_Cuts
    graphics = list(board.get_shapes())
    for fp in board.get_footprints():
        graphics.extend(fp.definition.shapes)
    others = []
    for obj in graphics:
        if obj.layer not in (layer, edge_layer):
            continue
        if obj.layer == edge_layer:
            if isinstance(obj, bt.BoardSegment):
                shape = LineString([_mm(obj.start), _mm(obj.end)])
            elif isinstance(obj, bt.BoardRectangle):
                shape = box(*_mm(obj.top_left), *_mm(obj.bottom_right)).boundary
            elif isinstance(obj, bt.BoardCircle):
                shape = Dot(_mm(obj.center)).buffer(obj.radius() / NM, quad_segs=256).boundary
            else:
                others.append(obj)
                continue
            yield Obstacle(shape, "board edge", edge=True)
        else:
            others.append(obj)
    others.extend(t for t in board.get_text() if t.layer == layer)
    for obj, shape in _boxes(board, others):
        yield Obstacle(shape, "drawing or cutout", edge=obj.layer == edge_layer)


def _revision(board, serial: str) -> str:
    """Include the document identity and complete in-memory board in the stale check."""
    return sha256((str(board.document) + serial).encode()).hexdigest()


class Editor:
    """Own one IPC connection and the original item wrappers for the current preview."""

    def __init__(self):
        self.client = KiCad(timeout_ms=10000)
        self.board = self.client.get_board()
        self.sources = {}
        self.layer = ""
        self.stack = ""
        self.key = sha256(str(self.board.document).encode()).hexdigest()[:24]

    def capture(self) -> Snapshot:
        b = self.board
        serial = b.get_as_string()
        items = b.get_selection()
        selected = [t for t in items if isinstance(t, bt.Track)]
        if not selected or len(items) != len(selected):
            raise RoutingError("Select a straight copper track in KiCad, then refresh.")
        layer = selected[0].layer
        if any(t.layer != layer for t in selected):
            raise RoutingError("Select tracks from one layer at a time.")
        self.layer = b.get_layer_name(layer)
        enabled = b.get_enabled_layers()
        self.stack = " · ".join(
            b.get_layer_name(x.layer)
            for x in b.get_stackup().layers
            if x.layer in enabled and x.material_name.lower() == "copper"
        )
        raw = [t for t in b.get_tracks() if t.layer == layer]
        # A native group or generator owns its member identities. Never rewrite them.
        grouped = set(
            re.findall(r"[0-9a-fA-F-]{36}", " ".join(re.findall(r"\(members\s+([^()]*)\)", serial)))
        )
        self.sources = {t.id.value: t for t in raw if isinstance(t, bt.Track)}
        tracks = tuple(
            Track(
                uid,
                t.net.name,
                _mm(t.start),
                _mm(t.end),
                t.width / NM,
                self.layer,
                bool(t.locked or uid in grouped),
            )
            for uid, t in self.sources.items()
        )
        obstacles = tuple(_obstacles(b, layer, raw))
        revision = _revision(b, serial)
        if revision != _revision(b, b.get_as_string()):
            raise RoutingError("The board changed while reading. Refresh before planning.")
        return Snapshot(tracks, frozenset(t.id.value for t in selected), obstacles, revision)

    def apply(self, plan: Plan):
        """Materialize exactly the supplied paths. Never retry an ambiguous IPC result."""
        b = self.board
        old = []
        new = []
        for edit in plan.edits:
            old.extend(self.sources[t.uid] for t in edit.run.sources)
            template = self.sources[edit.run.track.uid]
            for a, c in pairwise(edit.points):
                item = template.clone()
                item.start = _grid(a)
                item.end = _grid(c)
                new.append(item)
        if not old or not new or len(old) != len({t.id.value for t in old}):
            raise RoutingError("Empty or duplicate replacement.")
        live = self.client.get_board()
        if (
            _revision(live, live.get_as_string()) != plan.snapshot.revision
            or frozenset(t.id.value for t in live.get_selection() if isinstance(t, bt.Track))
            != plan.snapshot.selected
        ):
            raise RoutingError("Board or selection changed since preview. Refresh the selection.")
        commit = b.begin_commit()
        try:
            b.remove_items(old)
            created = b.create_items(new)
            if len(created) != len(new):
                raise RoutingError("KiCad returned an incomplete replacement.")
        except Exception:
            b.drop_commit(commit)
            raise
        try:
            b.push_commit(commit, "WeaveSync: route parallel traces")
        except EDITOR_ERRORS as exc:
            raise RoutingError(
                f"Commit status unknown. Inspect the board before retrying. {exc}"
            ) from exc
