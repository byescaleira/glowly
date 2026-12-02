import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from glowly.models.rules import BalanceRules

Double = NDArray[np.float64]
Mask = NDArray[np.bool_]

PERCENTILES = (1.0, 5.0, 25.0, 50.0, 75.0, 95.0, 99.0)
MIDTONE_SPAN = 0.5
FULL_TURN = 360.0
MAX_SAMPLES = 1 << 20
TINY = 1e-12


@dataclass(frozen=True)
class RangeTint:
    hue: float
    strength: float

    @property
    def vector(self) -> tuple[float, float]:
        radians = math.radians(self.hue)
        return self.strength * math.cos(radians), self.strength * math.sin(radians)


@dataclass(frozen=True)
class Scopes:
    black_point: float
    white_point: float
    contrast: float
    midtone_slope: float
    shadows: RangeTint
    midtones: RangeTint
    highlights: RangeTint
    chroma: float
    p1: float
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float
    p99: float

    @property
    def tints(self) -> tuple[RangeTint, RangeTint, RangeTint]:
        return self.shadows, self.midtones, self.highlights

    @property
    def percentiles(self) -> tuple[float, float, float, float, float, float, float]:
        return self.p1, self.p5, self.p25, self.p50, self.p75, self.p95, self.p99


def smoothstep(edge0: float, edge1: float, values: NDArray[np.floating]) -> Double:
    width = max(edge1 - edge0, TINY)
    ramp = np.clip((values.astype(np.float64) - edge0) / width, 0.0, 1.0)
    return ramp * ramp * (3.0 - 2.0 * ramp)


def range_weights(
    lightness: NDArray[np.floating], rules: BalanceRules
) -> tuple[Double, Double, Double]:
    half = rules.ramp / 2
    shadows = 1.0 - smoothstep(rules.shadows_below - half, rules.shadows_below + half, lightness)
    highlights = smoothstep(rules.highlights_above - half, rules.highlights_above + half, lightness)
    midtones = np.clip(1.0 - shadows - highlights, 0.0, None)
    return shadows, midtones, highlights


def neutral_weight(chroma: NDArray[np.floating], rules: BalanceRules) -> Double:
    return np.clip(1.0 - chroma.astype(np.float64) / rules.max_strength, 0.0, 1.0)


def _tint(weight: Double, a: Double, b: Double) -> RangeTint:
    total = float(weight.sum())
    if total <= TINY:
        return RangeTint(hue=0.0, strength=0.0)
    mean_a = float((weight * a).sum()) / total
    mean_b = float((weight * b).sum()) / total
    hue = math.degrees(math.atan2(mean_b, mean_a)) % FULL_TURN
    return RangeTint(hue=hue, strength=math.hypot(mean_a, mean_b))


def _samples(lab: NDArray[np.floating], mask: Mask | None) -> Double:
    if mask is None:
        pixels = lab.reshape(-1, 3)
    elif mask.shape != lab.shape[:-1]:
        raise ValueError("the mask must match the image")
    else:
        pixels = lab[mask]
    if pixels.shape[0] == 0:
        raise ValueError("no pixels to measure")
    step = -(-pixels.shape[0] // MAX_SAMPLES)
    return pixels[::step].astype(np.float64)


def measure_scopes(
    lab: NDArray[np.floating], rules: BalanceRules, mask: Mask | None = None
) -> Scopes:
    pixels = _samples(lab, mask)
    lightness, a, b = pixels[:, 0], pixels[:, 1], pixels[:, 2]
    p1, p5, p25, p50, p75, p95, p99 = (
        float(value) for value in np.percentile(lightness, PERCENTILES)
    )
    chroma = np.hypot(a, b)
    neutral = neutral_weight(chroma, rules)
    shadows, midtones, highlights = (
        _tint(weight * neutral, a, b) for weight in range_weights(lightness, rules)
    )
    return Scopes(
        black_point=p1,
        white_point=p99,
        contrast=p95 - p5,
        midtone_slope=(p75 - p25) / MIDTONE_SPAN,
        shadows=shadows,
        midtones=midtones,
        highlights=highlights,
        chroma=float(np.median(chroma)),
        p1=p1,
        p5=p5,
        p25=p25,
        p50=p50,
        p75=p75,
        p95=p95,
        p99=p99,
    )
