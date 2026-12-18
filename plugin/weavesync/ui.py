"""WeaveSync's external editor window. The board changes only on Apply."""

import json
from collections import defaultdict
from math import log10
from pathlib import Path
from tkinter import BooleanVar, Canvas, StringVar, Tk, messagebox, ttk

from shapely import Polygon

from .core import Plan, RoutingError
from .electrical import MATERIALS, SIGNALS, Policy, phase_budget
from .kicad.adapter import EDITOR_ERRORS, Editor
from .routing import Settings, plan
from .waveforms import WAVEFORMS

INK = "#142939"
TEAL = "#0c746c"
PAPER = "#f4f6f8"
NAVY = "#102437"
COLORS = ("#ffb260", "#65dbcb", "#cbabff", "#90c9ff", "#ff929b", "#d2e68f")
LAYER_FIELDS = (
    "material",
    "warp",
    "fill",
    "orientation",
    "delay",
    "clearance",
    "edge",
    "neighbor",
    "lead",
)
MANUAL = "Engineering"
FREQUENCY = "Effective frequency"
PICK = "Choose glass style"


class Preview(Canvas):
    """Equal-scale display in group coordinates. Scroll to zoom, drag to pan."""

    def __init__(self, parent):
        super().__init__(parent, bg=NAVY, highlightthickness=0, width=550, height=255)
        self.result: Plan | None = None
        self.original = False
        self.zoom = 1.0
        self.dx = self.dy = 0.0
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<ButtonPress-1>", self.start)
        self.bind("<B1-Motion>", self.pan)
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(event, self.wheel)

    def start(self, e):
        self.drag = (e.x - self.dx, e.y - self.dy)

    def pan(self, e):
        self.dx, self.dy = e.x - self.drag[0], e.y - self.drag[1]
        self.draw()

    def wheel(self, e):
        old = self.zoom
        self.zoom = min(80, max(1, old * (1.3 if e.num == 4 or e.delta > 0 else 1 / 1.3)))
        if self.zoom == 1:
            self.fit()
            return
        x, y = e.x - self.winfo_width() / 2, e.y - self.winfo_height() / 2
        self.dx = x - (x - self.dx) * self.zoom / old
        self.dy = y - (y - self.dy) * self.zoom / old
        self.draw()

    def fit(self):
        self.zoom = 1.0
        self.dx = self.dy = 0.0
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        result = self.result
        if not result:
            self.create_text(
                w / 2, h / 2, text="No active preview", fill="#b0c5d8", font=("Helvetica", 12)
            )
            return
        frame = result.patterns[0].group.frame
        pts = [frame.local(p) for e in result.edits for p in e.points]
        xl, xh = min(p[0] for p in pts), max(p[0] for p in pts)
        yl, yh = min(p[1] for p in pts), max(p[1] for p in pts)
        scale = self.zoom * max(0.1, min((w - 68) / (xh - xl + 0.5), (h - 80) / (yh - yl + 0.5)))

        def pos(x, y):
            return (
                w / 2 + self.dx + (x - (xl + xh) / 2) * scale,
                h / 2 + self.dy + (y - (yl + yh) / 2) * scale,
            )

        step = 10 ** round(log10(45 / scale))
        for axis, dim in enumerate((w, h)):
            origin = pos(0, 0)[axis] % (step * scale)
            while origin < dim:
                self.create_line(
                    *((origin, 0, origin, h) if axis == 0 else (0, origin, w, origin)),
                    fill="#19354a",
                )
                origin += step * scale
        for p in result.patterns:
            for x in (p.group.start, p.group.end):
                xp = pos(x, 0)[0]
                self.create_line(xp, 35, xp, h - 35, dash=(3, 6), fill="#58718b")

        def project(p):
            return pos(*frame.local(p))

        changed = {t.uid for e in result.edits for t in e.run.sources}
        for t in result.snapshot.tracks:
            if t.uid not in changed:
                self.create_line(
                    *project(t.a),
                    *project(t.b),
                    fill="#546b81",
                    width=max(1, scale * t.width),
                    capstyle="round",
                )
        for o in result.snapshot.obstacles:
            shape = o.shape
            if isinstance(shape, Polygon):
                ring = shape.exterior.coords
            elif shape.geom_type in ("LineString", "LinearRing"):
                ring = shape.coords
            else:
                continue
            coords = [v for p in ring for v in project(p)]
            if isinstance(shape, Polygon):
                self.create_polygon(
                    *coords,
                    fill="#593745" if "keepout" in o.label else "#354d62",
                    outline="#a06875" if "keepout" in o.label else "#567b99",
                )
            else:
                self.create_line(*coords, fill="#567b99")
        for i, e in enumerate(result.edits):
            line = [project(p) for p in e.points]
            if self.original:
                line = [line[0], line[-1]]
            self.create_line(
                *line,
                fill=COLORS[i % len(COLORS)],
                width=max(1, e.run.track.width * scale),
                capstyle="round",
                joinstyle="round",
            )
        self.create_text(
            15,
            16,
            anchor="w",
            text="ORIGINAL" if self.original else "PROPOSED   /   LOCAL AXES",
            fill="#aec5d8",
        )
        self.create_text(
            15,
            h - 16,
            anchor="w",
            text=f"Grid  {step:g} mm     ·     Scroll to zoom, drag to pan",
            fill="#aec5d8",
        )


class Dialog:
    """Validate edits before enabling Apply and invalidate the plan on every field change."""

    def __init__(self, root: Tk, editor: Editor):
        self.root, self.editor = root, editor
        self.snapshot = None
        self.setting_material = False
        self.inputs = {}
        self.rows = {}
        root.title("WeaveSync  ·  " + editor.board.name)
        root.minsize(930, 645)
        root.geometry(
            f"{min(root.winfo_screenwidth() - 40, 1120)}x{min(root.winfo_screenheight() - 80, 742)}"
        )
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=PAPER, foreground=INK, font=("Helvetica", 10))
        style.configure("TButton", padding=(11, 6), background="#e3eaf0", borderwidth=0)
        style.configure("Go.TButton", foreground="white", background=TEAL)
        style.map(
            "Go.TButton",
            background=[("disabled", "#95a7ae"), ("active", "#095851")],
            foreground=[("disabled", "white")],
        )
        style.configure("Head.TLabel", font=("Helvetica", 15, "bold"))
        style.configure("Label.TLabel", font=("Helvetica", 9, "bold"), foreground=TEAL)
        style.configure("Treeview", rowheight=25, background="white", fieldbackground="white")
        root.configure(bg=PAPER)
        top = ttk.Frame(root, padding=(18, 12))
        top.pack(fill="x")
        ttk.Label(top, text="WeaveSync", style="Head.TLabel").pack(side="left")
        self.subtitle = ttk.Label(top)
        self.subtitle.pack(side="left", padx=20)
        ttk.Button(top, text="Refresh selection", command=self.capture).pack(side="right")
        footer = ttk.Frame(root, padding=(18, 10))
        footer.pack(side="bottom", fill="x")
        self.apply_button = ttk.Button(
            footer, text="Apply group", style="Go.TButton", command=self.apply, state="disabled"
        )
        self.apply_button.pack(side="right")
        ttk.Button(footer, text="Cancel", command=root.destroy).pack(side="right", padx=8)
        self.status = ttk.Label(footer, wraplength=650, justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        left = ttk.Frame(root, padding=(18, 0, 16, 0))
        left.pack(side="left", fill="y")
        self.fields = ttk.Frame(left)
        self.fields.pack(fill="x")
        self.heading("01    ROUTING MODE")
        self.field("waveform", "Waveform", "Zigzag", tuple(w.title() for w in WAVEFORMS))
        self.field("mode", "Control", "Signal profile", ("Signal profile", FREQUENCY, MANUAL))
        self.field("signal", "Signal", "LVDS", tuple(SIGNALS))
        self.field("budget", "Extra delay · ps", "4")
        self.field("ghz", "Frequency · GHz", "5")
        self.field("phase", "Extra phase · deg", "5")
        self.field("aim", "Target angle · deg", "7")
        self.field("angle", "Min. angle · deg", "4")
        self.field("limit", "Max. amplitude · mm", "1.1")
        self.field("cross", "Traverse · pitches", "3")
        self.field("amp", "Amplitude · mm", "0.30")
        self.field("periods", "Periods per span", "2")
        self.heading("02    LAYER MATERIAL", "layer")
        self.field("material", "Weave", PICK, (PICK, "Custom", *MATERIALS))
        self.field("warp", "Warp pitch · mm", "")
        self.field("fill", "Fill pitch · mm", "")
        self.field("orientation", "Warp angle · deg", "0")
        self.field("delay", "Unit delay · ps/mm", "6")
        self.heading("03    LAYOUT LIMITS", "limits")
        for name, label, value in (
            ("neighbor", "Max. neighbor gap", "0.55"),
            ("clearance", "Copper gap · mm", "0.20"),
            ("edge", "Edge gap · mm", "0.50"),
            ("lead", "Straight lead · mm", "1.0"),
        ):
            self.field(name, label, value)
        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=10)
        ttk.Button(controls, text="Save layer", command=self.save_layer).pack(side="left")
        ttk.Button(controls, text="Preview", command=self.preview, style="Go.TButton").pack(
            side="right"
        )
        right = ttk.Frame(root, padding=(0, 0, 18, 0))
        right.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(right)
        header.pack(fill="x", pady=(0, 7))
        self.caption = ttk.Label(header, text="Route preview", style="Label.TLabel")
        self.caption.pack(side="left")
        ttk.Button(header, text="Fit", command=lambda: self.canvas.fit()).pack(side="right")
        self.original = BooleanVar(value=False)
        ttk.Checkbutton(
            header, text="Show original", variable=self.original, command=self.toggle
        ).pack(side="right", padx=12)
        self.canvas = Preview(right)
        self.canvas.pack(fill="both", expand=True)
        self.details = ttk.Label(right, wraplength=590)
        self.details.pack(fill="x", pady=9)
        box = ttk.Frame(right)
        box.pack(fill="x")
        self.table = ttk.Treeview(
            box, columns=("net", "extra", "time", "gap"), show="headings", height=4
        )
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        for col, label in zip(
            self.table["columns"],
            ["Affected net", "Added mm", "Added ps", "Min. gap mm"],
            strict=True,
        ):
            self.table.heading(col, text=label)
            self.table.column(col, width=118, anchor="center")
        self.table.pack(fill="x", expand=True)
        ttk.Label(
            right,
            text="Timing estimates use uniform delay. Verify the weave, limits and final KiCad DRC.",
            wraplength=590,
        ).pack(fill="x", pady=(9, 0))
        root.bind("<Escape>", lambda _: root.destroy())
        root.bind("<Return>", lambda _: self.preview())
        self.initial = {k: self.val(k) for k in LAYER_FIELDS}
        for key, var in self.inputs.items():
            var.trace_add("write", lambda *_, key=key: self.changed(key))
        self.changed("mode")
        self.capture()

    def heading(self, title, key=None):
        row = ttk.Label(self.fields, text=title, style="Label.TLabel")
        row.grid(row=len(self.rows), columnspan=2, sticky="w", pady=(7, 4))
        self.rows[key or title] = (row,)

    def field(self, key, label, value, options=()):
        var = self.inputs[key] = StringVar(value=value)
        name = ttk.Label(self.fields, text=label)
        item = (
            ttk.Combobox(self.fields, textvariable=var, values=options, state="readonly", width=19)
            if options
            else ttk.Entry(self.fields, textvariable=var, width=20)
        )
        name.grid(row=len(self.rows), column=0, sticky="w", padx=(0, 9))
        item.grid(row=len(self.rows), column=1, sticky="ew", pady=1)
        self.rows[key] = (name, item)

    def val(self, key):
        return self.inputs[key].get()

    def changed(self, key):
        if key == "signal":
            profile = SIGNALS[self.val(key)]
            self.inputs["angle"].set(profile["min_angle_deg"])
            self.inputs["budget"].set(profile["extra_ps"])
        if key == "material" and self.val(key) != "Custom":
            self.setting_material = True
            try:
                values = MATERIALS.get(self.val(key))
                for i, k in enumerate(("warp", "fill")):
                    self.inputs[k].set(f"{values[i]:.6f}" if values else "")
            finally:
                self.setting_material = False
        if (
            key in ("warp", "fill")
            and not self.setting_material
            and self.val(key)
            and self.val("material") != "Custom"
        ):
            self.inputs["material"].set("Custom")
        if key == "waveform":
            kind = "chord" if self.val(key) == "Sine" else "angle"
            self.rows["angle"][0].configure(text=f"Min. {kind} · deg")
            self.rows["aim"][0].configure(text=f"Target {kind} · deg")
        if key == "mode":
            mode = self.val(key)
            self.rows["limits"][0].configure(
                text=("02" if mode == MANUAL else "03") + "    LAYOUT LIMITS"
            )
            for keys, show in (
                ("signal budget", mode == "Signal profile"),
                ("ghz phase aim", mode == FREQUENCY),
                ("angle limit cross layer material warp fill orientation delay", mode != MANUAL),
                ("amp periods", mode == MANUAL),
            ):
                for name in keys.split():
                    for item in self.rows[name]:
                        item.grid() if show else item.grid_remove()
        self.reset("Settings changed. Preview to check the new route.")

    def reset(self, message):
        self.canvas.result = None
        self.canvas.draw()
        self.table.delete(*self.table.get_children())
        self.caption.configure(text="Route preview")
        self.details.configure(
            text="Signal presets are adjustable examples. Confirm your board's material data."
        )
        self.apply_button.configure(state="disabled")
        self.status.configure(text=message, foreground=INK)

    def capture(self):
        self.snapshot = None
        self.reset("Reading selection…")
        try:
            self.snapshot = self.editor.capture()
            self.subtitle.configure(
                text=f"{self.editor.layer}   ·   Stack {self.editor.stack[:42]}    /    {len(self.snapshot.selected)} selected"
            )
            old_file = getattr(self, "file", None)
            self.file = (
                Path.home()
                / ".weavesync"
                / f"{self.editor.key}-{self.snapshot.tracks[0].layer.encode().hex()}.json"
            )
            if self.file != old_file:
                for key, default in self.initial.items():
                    self.inputs[key].set(default)
            if self.file != old_file and self.file.exists():
                saved = json.loads(self.file.read_text(encoding="utf-8"))
                for key in LAYER_FIELDS:
                    if self.val(key) != saved[key]:
                        self.inputs[key].set(saved[key])
            self.preview()
        except EDITOR_ERRORS as exc:
            self.reset(str(exc) or type(exc).__name__)

    def save_layer(self):
        if self.snapshot is None:
            return
        try:
            self.settings()
            self.file.parent.mkdir(exist_ok=True)
            self.file.write_text(
                json.dumps({k: self.val(k) for k in LAYER_FIELDS}, indent=2), encoding="utf-8"
            )
            self.status.configure(
                text="Saved material and layout settings for this board and layer.", foreground=TEAL
            )
        except EDITOR_ERRORS as exc:
            self.reset(str(exc) or type(exc).__name__)

    def toggle(self):
        self.canvas.original = self.original.get()
        if self.canvas.result:
            self.apply_button.configure(state="disabled" if self.canvas.original else "normal")
            self.status.configure(
                text="Switch to the proposed route to apply."
                if self.canvas.original
                else "Review all listed nets. Apply creates one undoable edit."
            )
        self.canvas.draw()

    def settings(self):
        def number(k):
            return float(self.val(k))

        mode = self.val("mode")
        manual = mode == MANUAL
        cfg = Settings(
            number("neighbor"),
            number("clearance"),
            number("lead"),
            number("amp") if manual else 0.3,
            int(self.val("periods")) if manual else 1,
            number("edge"),
            waveform=self.val("waveform").lower(),
        )
        cfg.check()
        if manual:
            return cfg, None
        if not self.val("warp") or not self.val("fill"):
            raise RoutingError(
                "Choose a glass style or enter custom pitches. Engineering mode uses manual geometry."
            )
        budget = (
            phase_budget(number("ghz"), number("phase")) if mode == FREQUENCY else number("budget")
        )
        policy = Policy(
            number("warp"),
            number("fill"),
            number("orientation"),
            budget,
            number("delay"),
            number("angle"),
            number("cross"),
            number("limit"),
            number("aim") if mode == FREQUENCY else None,
        )
        policy.check()
        return cfg, policy

    def preview(self):
        self.reset("Planning…")
        if self.snapshot is None:
            self.reset("Select a straight track in KiCad and refresh the selection.")
            return
        try:
            cfg, policy = self.settings()
            result = plan(self.snapshot, cfg, policy)
            self.canvas.result = result
            self.original.set(False)
            self.canvas.original = False
            self.canvas.fit()
            self.caption.configure(
                text=f"{self.val('waveform')}    /    {len(result.edits)} runs    /    {len(result.patterns)} shared span{'s' if len(result.patterns) != 1 else ''}"
            )
            added = defaultdict(float)
            gaps = defaultdict(lambda: float("inf"))
            for e in result.edits:
                added[e.run.track.net] += e.extra
            for p in result.patterns:
                for r in p.group.runs:
                    gaps[r.track.net] = min(gaps[r.track.net], p.gap)
            for i, (net, extra) in enumerate(added.items()):
                self.table.tag_configure(
                    str(i), foreground=COLORS[i % len(COLORS)], background=NAVY
                )
                self.table.insert(
                    "",
                    "end",
                    values=(
                        net,
                        f"{extra:+.5f}",
                        f"{extra * policy.delay:.3f}" if policy else "n/a",
                        f"{gaps[net]:.4f}",
                    ),
                    tags=(str(i),),
                )
            spans = "   ·   ".join(
                f"{p.periods}×  ±{p.amplitude:.3f} mm at {p.angle:.2f}°"
                for p in result.patterns[:4]
            )
            if cfg.waveform == "sine":
                spans = "Peak-to-trough chord   ·   " + spans
            self.details.configure(
                text=spans
                + ("   …" if len(result.patterns) > 4 else "")
                + "\n"
                + (" ".join(dict.fromkeys(result.notes)) or "Engineering mode · Geometry only")
            )
            self.status.configure(
                text="Review all listed nets. Apply creates one undoable edit.", foreground=TEAL
            )
            self.apply_button.configure(state="normal")
        except EDITOR_ERRORS as exc:
            self.reset(str(exc) or type(exc).__name__)

    def apply(self):
        result = self.canvas.result
        if result is None or self.original.get():
            return
        self.apply_button.configure(state="disabled")
        try:
            self.editor.apply(result)
        except EDITOR_ERRORS as exc:
            self.reset(f"Refresh before retrying. {exc}")
            return
        self.root.destroy()


def launch():
    root = Tk()
    try:
        Dialog(root, Editor())
    except EDITOR_ERRORS as exc:
        messagebox.showerror("WeaveSync", str(exc), parent=root)
        root.destroy()
        return
    root.mainloop()
