"""Geometric crossing rules and an explicit additional flight-time budget."""

import json
from dataclasses import dataclass, replace
from math import acos, atan2, cos, hypot, isfinite, pi, radians, sin, tan
from pathlib import Path

from .core import EPS, Group, RoutingError
from .routing import Settings
from .waveforms import sine_slope_limit


def _profile(file):
    data = json.loads(
        Path(__file__).with_name("profiles").joinpath(file + ".json").read_text(encoding="utf-8")
    )
    if data["version"] != 1:
        raise RoutingError(f"Unknown {file} profile format.")
    return data


SIGNALS = _profile("signals")["presets"]
MATERIALS = {
    name: (25.4 / w, 25.4 / f) for name, (w, f) in _profile("materials")["counts_per_inch"].items()
}


def phase_budget(ghz: float, phase: float) -> float:
    """Convert an effective frequency and additional phase allowance into ps."""
    if not isfinite(ghz) or ghz <= 0 or not 0 < phase <= 360:
        raise RoutingError("Enter a positive effective frequency and 0 < phase ≤ 360°.")
    return 1000 * phase / (360 * ghz)


@dataclass(frozen=True)
class Policy:
    """Pitch normal to each yarn family, plus editable routing assumptions."""

    warp: float
    fill: float
    orientation: float
    budget: float
    delay: float
    angle: float = 5
    crossings: float = 3
    limit: float = 1.1
    preferred_angle: float | None = None

    def check(self):
        if self.preferred_angle is not None and not self.angle <= self.preferred_angle <= 45:
            raise RoutingError("Target angle must be between the minimum angle and 45°.")
        if (
            not all(
                isfinite(v) and v > 0
                for v in (self.warp, self.fill, self.budget, self.delay, self.crossings, self.limit)
            )
            or not isfinite(self.orientation)
            or not 0 < self.angle < 45
        ):
            raise RoutingError(
                "Enter positive pitches, delay, budget, traverse count and amplitude limit, and an angle between 0° and 45°."
            )

    def summary(self) -> str:
        return (
            f"Warp/fill {self.warp:.3f}/{self.fill:.3f} mm at {self.orientation:g}° · "
            f"min {self.crossings:g} pitches · min {self.angle:g}° · "
            f"delay limit {self.budget:.3g} ps at {self.delay:g} ps/mm"
        )

    def _crosses(self, g: Group, x: float, y: float) -> bool:
        """Projection onto each yarn normal, checked for either leg direction."""
        a = g.frame.angle - radians(self.orientation)
        warp = abs(x * sin(a) + y * cos(a))
        fill = abs(x * cos(a) - y * sin(a))
        return (
            warp + EPS >= self.crossings * self.warp
            and fill + EPS >= self.crossings * self.fill
            and min(warp, fill) + EPS >= sin(radians(self.angle)) * hypot(x, y)
        )

    def already_crosses(self, g: Group) -> bool:
        return self._crosses(g, g.end - g.start, 0.0)

    def candidates(self, g: Group, cfg: Settings, remaining: float | None = None) -> list[Settings]:
        """Enumerate whole periods with the least feasible sweep, then wider alternatives."""
        span = g.end - g.start - 2 * cfg.lead
        if span <= EPS:
            raise RoutingError("Span too short for both straight leads.")
        theta = g.frame.angle - radians(self.orientation)
        c, s = abs(cos(theta)), abs(sin(theta))
        # Nearest yarn family controls the required transverse travel. The
        # shallowest leg has to overcome the existing misalignment as well.
        primary = self.warp if c >= s else self.fill
        delta = atan2(min(c, s), max(c, s))
        # In frequency mode aim for the requested tilt up to the angle the
        # remaining flight-time allowance supports. Always keep the minimum
        # feasible sweep in the candidate set for obstacles and tight boards.
        aim = 0.0
        if self.preferred_angle is not None:
            allowance = self.budget / self.delay if remaining is None else max(0.0, remaining)
            cap = (
                sine_slope_limit(allowance / span)
                if cfg.waveform == "sine"
                else tan(acos(span / (span + allowance)))
            )
            aim = min(cap, tan(radians(self.preferred_angle)))
        max_slope = 2 / pi if cfg.waveform == "sine" else 1.0
        options = []
        for n in range(1, 201):
            x = span / (2 * n)
            target = max(
                (self.crossings * primary + x * min(c, s)) / max(c, s),
                x * tan(delta + radians(self.angle)),
            )
            if target > x * max_slope + EPS:
                break
            for w in sorted({target, 1.2 * target, 1.5 * target, min(x * aim, 2 * self.limit)}):
                if w < target - EPS or w > 2 * self.limit + EPS or w > x * max_slope + EPS:
                    continue
                if all(self._crosses(g, x, sign * w) for sign in (-1, 1)):
                    options.append((round(abs(aim - w / x), 9), round(w / x, 9), n, w))
        return [replace(cfg, periods=n, amplitude=w / 2) for _, _, n, w in sorted(options)]

    def check_added(self, added: dict[str, float], spent: dict[str, float]):
        for net, extra in added.items():
            amount = (spent.get(net, 0) + extra) * self.delay
            if amount > self.budget + EPS * self.delay:
                raise RoutingError(
                    f"{net} needs {amount:.3f} ps extra, above {self.budget:.3f} ps. Check pitch, length and delay budget."
                )
