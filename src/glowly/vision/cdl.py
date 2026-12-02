from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from numpy.typing import NDArray

from glowly.models.rules import LutRules
from glowly.vision.oklab import LUMA_709

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]
Triple = tuple[float, float, float]

NAMESPACE = "urn:ASC:CDL:v1.2"
CHANNELS = 3
BINS = 256
SEARCH_STEPS = 24
SAMPLES = 1 << 16
GOLDEN = (5**0.5 - 1) / 2
MIN_POINTS = 2
MIN_SATURATION = 0.01
MAX_SATURATION = 4.0
CLIP_MARGIN = 1 / 255


@dataclass(frozen=True)
class Cdl:
    slope: Triple
    offset: Triple
    power: Triple
    saturation: float


Attempt = tuple[Cdl, float]
IDENTITY = Cdl((1.0, 1.0, 1.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 1.0)


def _sop(cdl: Cdl, values: Double) -> Double:
    graded = np.clip(values * np.array(cdl.slope) + np.array(cdl.offset), 0.0, 1.0)
    return graded ** np.array(cdl.power)


def _saturate(values: Double, saturation: float) -> Double:
    luma = (values @ LUMA_709)[..., None]
    return luma + saturation * (values - luma)


def apply_cdl(cdl: Cdl, encoded: Float) -> Float:
    graded = _sop(cdl, encoded.astype(np.float64))
    return _saturate(graded, cdl.saturation).astype(np.float32)


@dataclass(frozen=True)
class _Bins:
    weight: Double
    source: Double
    target: Double
    luma: Double


def _bin(source: Double, target: Double, luma: Double) -> _Bins:
    index = np.minimum((source * BINS).astype(np.intp), BINS - 1)
    count = np.bincount(index, minlength=BINS).astype(np.float64)
    filled = count > 0
    weight = count[filled]
    means = [
        np.bincount(index, weights=values, minlength=BINS)[filled] / weight
        for values in (source, target, luma)
    ]
    return _Bins(weight, means[0], means[1], means[2])


def _fit_channel(bins: _Bins, saturation: float, powers: Double) -> Triple:
    x, weight = bins.source, bins.weight
    y = bins.luma + (bins.target - bins.luma) / saturation
    inner = weight * ((y > CLIP_MARGIN) & (y < 1.0 - CLIP_MARGIN))
    if np.count_nonzero(inner) < MIN_POINTS:
        return 1.0, 0.0, 1.0
    linear = np.clip(y, 0.0, 1.0)[None, :] ** (1.0 / powers[:, None])
    total, mean_x = inner.sum(), (inner * x).sum()
    spread = total * (inner * x * x).sum() - mean_x * mean_x
    sum_y = linear @ inner
    slope = (total * (linear @ (inner * x)) - mean_x * sum_y) / spread
    offset = (sum_y - slope * mean_x) / total
    graded = np.clip(slope[:, None] * x[None, :] + offset[:, None], 0.0, 1.0) ** powers[:, None]
    best = int(np.argmin(((graded - y[None, :]) ** 2) @ weight))
    return float(slope[best]), float(offset[best]), float(powers[best])


def _fit_saturation(graded: Double, target: Double) -> float:
    luma = (graded @ LUMA_709)[:, None]
    chroma = graded - luma
    energy = float((chroma * chroma).sum())
    if energy == 0.0:
        return 1.0
    return max(float(((target - luma) * chroma).sum()) / energy, MIN_SATURATION)


def _column(channels: list[Triple], part: int) -> Triple:
    return channels[0][part], channels[1][part], channels[2][part]


def _attempt(
    inputs: Double, outputs: Double, bins: list[_Bins], saturation: float, powers: Double
) -> Attempt:
    channels = [_fit_channel(channel, saturation, powers) for channel in bins]
    slope, offset, power = (_column(channels, part) for part in range(CHANNELS))
    graded = _sop(Cdl(slope, offset, power, 1.0), inputs)
    fitted = _fit_saturation(graded, outputs)
    residual = _saturate(graded, fitted) - outputs
    return Cdl(slope, offset, power, fitted), float((residual * residual).sum())


def _golden(evaluate: Callable[[float], Attempt]) -> Cdl:
    low, high = np.log(MIN_SATURATION), np.log(MAX_SATURATION)
    left, right = high - GOLDEN * (high - low), low + GOLDEN * (high - low)
    at_left, at_right = evaluate(float(np.exp(left))), evaluate(float(np.exp(right)))
    for _ in range(SEARCH_STEPS):
        if at_left[1] <= at_right[1]:
            high, right, at_right = right, left, at_left
            left = high - GOLDEN * (high - low)
            at_left = evaluate(float(np.exp(left)))
        else:
            low, left, at_left = left, right, at_right
            right = low + GOLDEN * (high - low)
            at_right = evaluate(float(np.exp(right)))
    return min(at_left, at_right, key=lambda attempt: attempt[1])[0]


def fit_cdl(source: Float, target: Float, mask: Mask, rules: LutRules) -> Cdl:
    picked = np.flatnonzero(mask.ravel())
    if picked.size == 0:
        return IDENTITY
    picked = picked[np.linspace(0, picked.size - 1, min(picked.size, SAMPLES)).astype(np.intp)]
    inputs = np.clip(source.reshape(-1, CHANNELS)[picked].astype(np.float64), 0.0, 1.0)
    outputs = target.reshape(-1, CHANNELS)[picked].astype(np.float64)
    luma = outputs @ LUMA_709
    bins = [_bin(inputs[:, channel], outputs[:, channel], luma) for channel in range(CHANNELS)]
    steps = round((rules.cdl_power_max - rules.cdl_power_min) / rules.cdl_power_step)
    powers = np.linspace(rules.cdl_power_min, rules.cdl_power_max, steps + 1)
    return _golden(lambda saturation: _attempt(inputs, outputs, bins, saturation, powers))


def _numbers(values: tuple[float, ...]) -> str:
    return " ".join(f"{round(value, 6) + 0.0:.6f}" for value in values)


def write_cdl(cdl: Cdl, path: Path, identifier: str) -> None:
    root = ElementTree.Element("ColorDecisionList", {"xmlns": NAMESPACE})
    decision = ElementTree.SubElement(root, "ColorDecision")
    correction = ElementTree.SubElement(decision, "ColorCorrection", {"id": identifier})
    sop = ElementTree.SubElement(correction, "SOPNode")
    for name, values in (("Slope", cdl.slope), ("Offset", cdl.offset), ("Power", cdl.power)):
        ElementTree.SubElement(sop, name).text = _numbers(values)
    saturation = ElementTree.SubElement(correction, "SatNode")
    ElementTree.SubElement(saturation, "Saturation").text = _numbers((cdl.saturation,))
    tree = ElementTree.ElementTree(root)
    ElementTree.indent(tree)
    tree.write(path, encoding="utf-8", xml_declaration=True)
