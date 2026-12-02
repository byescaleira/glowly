import hashlib
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from glowly.look.texture import (
    apply_texture,
    band_rows,
    check_image,
    check_intensity,
    gaussian_blur,
)
from glowly.models.look import Color, HueShift, Look, LookSpec, SkinAdjust, Tone
from glowly.models.rules import BalanceRules, ColorRules, EngineRules, ToneRules
from glowly.vision.oklab import (
    hue_distance,
    linear_p3_to_oklab,
    linear_p3_to_srgb,
    oklab_to_linear_p3,
    vectorscope_angle,
)
from glowly.vision.scopes import (
    FULL_TURN,
    MIDTONE_SPAN,
    RangeTint,
    Scopes,
    measure_scopes,
    range_weights,
)

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]

SHOULDER_STEPS = 60
SHOULDER_EDGE = 1e-12
HUE_STEPS = 3600
TWO_NODES = 2
FEATHER_REACH = 4.0
SKIN_SAMPLES = 1 << 16
SKIN_STEPS = 8
SKIN_TOLERANCE = 1e-3
SKIN_LIMIT = 90.0
HUE_TABLE = np.linspace(0.0, FULL_TURN, HUE_STEPS + 1)


@dataclass(frozen=True, eq=False)
class Rendered:
    graded: Float
    final: Float


@dataclass(frozen=True)
class _Node:
    x: float
    y: float
    rank: int


def _shoulder(values: Double, knee: float, height: float, amount: float) -> Double:
    excess = np.maximum(values - knee, 0.0)
    rolled = knee + height * (1.0 - np.exp(-excess / height))
    return np.where(values > knee, values + amount * (rolled - values), values)


def _shoulder_inverse(targets: Double, knee: float, height: float, amount: float) -> Double:
    if amount <= 0.0:
        return targets.copy()
    share = np.clip((targets - knee) / height, 0.0, 1.0 - SHOULDER_EDGE)
    low = targets.copy()
    high = np.maximum(knee - height * np.log1p(-share), targets)
    for _ in range(SHOULDER_STEPS):
        middle = (low + high) / 2
        above = _shoulder(middle, knee, height, amount) > targets
        high = np.where(above, middle, high)
        low = np.where(above, low, middle)
    return np.where(targets > knee, (low + high) / 2, targets)


def _slopes(xs: Double, ys: Double) -> Double:
    if xs.size == 1:
        return np.ones(1)
    widths = np.diff(xs)
    secants = np.diff(ys) / widths
    slopes = np.empty(xs.size)
    slopes[0] = secants[0]
    slopes[-1] = secants[-1]
    if xs.size > TWO_NODES:
        first = 2 * widths[1:] + widths[:-1]
        second = widths[1:] + 2 * widths[:-1]
        slopes[1:-1] = (first + second) / (first / secants[:-1] + second / secants[1:])
    return slopes


def _hermite(xs: Double, ys: Double, slopes: Double, values: Double) -> Double:
    below = ys[0] + (values - xs[0]) * slopes[0]
    if xs.size == 1:
        return below
    above = ys[-1] + (values - xs[-1]) * slopes[-1]
    index = np.clip(np.searchsorted(xs, values, side="right") - 1, 0, xs.size - 2)
    start = xs[index]
    width = xs[index + 1] - start
    t = np.clip((values - start) / width, 0.0, 1.0)
    square = t * t
    cube = square * t
    inside = (
        (2 * cube - 3 * square + 1) * ys[index]
        + (cube - 2 * square + t) * width * slopes[index]
        + (3 * square - 2 * cube) * ys[index + 1]
        + (cube - square) * width * slopes[index + 1]
    )
    return np.where(values < xs[0], below, np.where(values > xs[-1], above, inside))


@dataclass(frozen=True, eq=False)
class ToneCurve:
    xs: Double
    ys: Double
    slopes: Double
    knee: float
    height: float
    amount: float

    def __call__(self, lightness: NDArray[np.floating]) -> Double:
        values = np.asarray(lightness, dtype=np.float64)
        shaped = _hermite(self.xs, self.ys, self.slopes, values)
        return _shoulder(shaped, self.knee, self.height, self.amount)


def _limited(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def _spaced(candidates: list[_Node], gap: float) -> list[_Node]:
    kept: list[_Node] = []
    for node in sorted(candidates, key=lambda item: item.rank):
        if all(abs(node.x - other.x) >= gap for other in kept):
            kept.append(node)
    return sorted(kept, key=lambda item: item.x)


def _with_gaps(nodes: list[_Node], gap: float) -> Double:
    ys = [node.y for node in nodes]
    fixed: list[int] = []
    for index in sorted(range(len(nodes)), key=lambda item: nodes[item].rank):
        lower = max((ys[j] + gap * (index - j) for j in fixed if j < index), default=-math.inf)
        upper = min((ys[j] - gap * (j - index) for j in fixed if j > index), default=math.inf)
        ys[index] = min(max(ys[index], lower), upper)
        fixed.append(index)
    return np.array(ys, dtype=np.float64)


def tone_curve(scopes: Scopes, tone: Tone, intensity: float, rules: ToneRules) -> ToneCurve:
    check_intensity(intensity)
    limit, gap = rules.max_shift, rules.min_gap
    p1, p5, p25, median, p75, p95, p99 = scopes.percentiles
    black = p1 + _limited(intensity * (tone.black_point - p1), limit)
    white = p99 + _limited(intensity * (tone.white_point - p99), limit)
    span = p99 - p1
    slope = (white - black) / span if span > gap else 1.0

    def line(x: float) -> float:
        return black + (x - p1) * slope

    def inner(x: float, target: float) -> float:
        return line(x) + _limited(x + intensity * (target - x) - line(x), limit)

    half_contrast = tone.contrast / 2
    half_midtones = tone.midtone_slope * MIDTONE_SPAN / 2
    candidates = [
        _Node(median, median, 0),
        _Node(p1, black, 1),
        _Node(p99, white, 1),
        _Node(p5, inner(p5, median - half_contrast), 2),
        _Node(p95, inner(p95, median + half_contrast), 2),
        _Node(p25, inner(p25, median - half_midtones), 3),
        _Node(p75, inner(p75, median + half_midtones), 3),
    ]
    if p1 >= gap:
        candidates.append(_Node(0.0, min(limit, max(0.0, line(0.0))), 4))
    nodes = _spaced(candidates, gap)
    ys = _with_gaps(nodes, gap)
    knee = rules.knee[tone.highlight_rolloff]
    height = max(1.0, float(ys.max())) + max(1.0 - knee, gap) - knee
    xs = np.array([node.x for node in nodes], dtype=np.float64)
    shaped = _shoulder_inverse(ys, knee, height, intensity)
    return ToneCurve(
        xs=xs,
        ys=shaped,
        slopes=_slopes(xs, shaped),
        knee=knee,
        height=height,
        amount=intensity,
    )


def _band_gains(hue: Double, color: Color, rules: ColorRules) -> tuple[Double, Double]:
    total = np.zeros_like(hue)
    saturation = np.zeros_like(hue)
    lightness = np.zeros_like(hue)
    for band, center in rules.band_hues.items():
        distance = np.abs(hue_distance(hue, center)) / rules.band_half_width
        weight = 0.5 * (1.0 + np.cos(np.pi * np.minimum(distance, 1.0)))
        total += weight
        adjust = color.bands.get(band)
        if adjust is not None:
            saturation += weight * (adjust.sat - 1.0)
            lightness += weight * (adjust.lum - 1.0)
    norm = np.maximum(total, 1.0)
    return 1.0 + saturation / norm, 1.0 + lightness / norm


def _gain_tables(color: Color, intensity: float, rules: ColorRules) -> tuple[Double, Double]:
    band_saturation, band_lightness = _band_gains(HUE_TABLE, color, rules)
    base = 1.0 + intensity * (color.saturation - 1.0)
    chroma = np.clip(base * (1.0 + intensity * (band_saturation - 1.0)), 0.0, rules.max_chroma_gain)
    return chroma, 1.0 + intensity * (band_lightness - 1.0)


def _hue_position(hue: Double) -> tuple[NDArray[np.intp], Double]:
    position = (hue % FULL_TURN) * (HUE_STEPS / FULL_TURN)
    index = np.minimum(position.astype(np.intp), HUE_STEPS - 1)
    return index, position - index


def _lookup(table: Double, index: NDArray[np.intp], fraction: Double) -> Double:
    return table[index] * (1.0 - fraction) + table[index + 1] * fraction


def _balance_step(
    cast: RangeTint,
    target: HueShift,
    intensity: float,
    chroma_table: Double,
    rules: BalanceRules,
) -> tuple[float, float]:
    goal = RangeTint(hue=target.hue, strength=min(target.strength, rules.max_strength))
    goal_a, goal_b = goal.vector
    cast_a, cast_b = cast.vector
    gain = float(_lookup(chroma_table, *_hue_position(np.array([cast.hue])))[0])
    wanted_a = cast_a + intensity * (goal_a - cast_a)
    wanted_b = cast_b + intensity * (goal_b - cast_b)
    return wanted_a - gain * cast_a, wanted_b - gain * cast_b


@dataclass(frozen=True, eq=False)
class _GlobalGrade:
    curve: ToneCurve
    chroma_table: Double
    lightness_table: Double
    steps: tuple[tuple[float, float], ...]
    band_chroma: float
    balance: BalanceRules

    def __call__(self, lab: NDArray[np.floating]) -> Float:
        values = np.asarray(lab, dtype=np.float64)
        a, b = values[..., 1], values[..., 2]
        index, fraction = _hue_position(np.degrees(np.arctan2(b, a)))
        chroma_gain = _lookup(self.chroma_table, index, fraction)
        presence = np.minimum(1.0, np.hypot(a, b) / self.band_chroma)
        shift = _lookup(self.lightness_table, index, fraction) - 1.0
        lightness_gain = 1.0 + shift * presence
        lightness = self.curve(values[..., 0]) * lightness_gain
        graded = np.empty(values.shape, dtype=np.float32)
        graded[..., 0] = lightness
        graded[..., 1] = a * chroma_gain
        graded[..., 2] = b * chroma_gain
        weights = range_weights(lightness, self.balance)
        for weight, (step_a, step_b) in zip(weights, self.steps, strict=True):
            graded[..., 1] += weight * step_a
            graded[..., 2] += weight * step_b
        return graded


def _prepare(spec: LookSpec, intensity: float, rules: EngineRules, scopes: Scopes) -> _GlobalGrade:
    check_intensity(intensity)
    chroma_table, lightness_table = _gain_tables(spec.color, intensity, rules.color)
    targets = (spec.balance.shadows, spec.balance.midtones, spec.balance.highlights)
    steps = tuple(
        _balance_step(cast, target, intensity, chroma_table, rules.balance)
        for cast, target in zip(scopes.tints, targets, strict=True)
    )
    return _GlobalGrade(
        curve=tone_curve(scopes, spec.tone, intensity, rules.tone),
        chroma_table=chroma_table,
        lightness_table=lightness_table,
        steps=steps,
        band_chroma=rules.color.band_chroma,
        balance=rules.balance,
    )


def global_grade(
    lab: NDArray[np.floating],
    spec: LookSpec,
    intensity: float,
    rules: EngineRules,
    scopes: Scopes,
) -> Float:
    return _prepare(spec, intensity, rules, scopes)(lab)


def _span(mask: Mask, axis: int, margin: int) -> slice:
    found = np.flatnonzero(mask.any(axis=axis))
    return slice(max(0, int(found[0]) - margin), int(found[-1]) + margin + 1)


def _turned(lab: Double, degrees: Double | float, scale: Double | float) -> Double:
    radians = np.radians(degrees)
    cosine, sine = np.cos(radians), np.sin(radians)
    a, b = lab[..., 1], lab[..., 2]
    turned = lab.copy()
    turned[..., 1] = (a * cosine - b * sine) * scale
    turned[..., 2] = (a * sine + b * cosine) * scale
    return turned


def _skin_miss(skin: Double, degrees: float, gain: float, target: float) -> float:
    srgb = linear_p3_to_srgb(oklab_to_linear_p3(_turned(skin, degrees, gain)))
    return float(np.median(hue_distance(vectorscope_angle(srgb), target)))


def _skin_rotation(skin: Double, gain: float, target: float) -> float:
    previous, miss = 0.0, _skin_miss(skin, 0.0, gain, target)
    degrees = -miss
    for _ in range(SKIN_STEPS):
        current = _skin_miss(skin, degrees, gain, target)
        if abs(current) < SKIN_TOLERANCE or abs(current - miss) < SKIN_TOLERANCE:
            break
        slope = (current - miss) / (degrees - previous)
        previous, miss = degrees, current
        degrees = max(-SKIN_LIMIT, min(SKIN_LIMIT, degrees - current / slope))
    return degrees


def _grade_skin(
    lab: Float, mask: Mask, adjust: SkinAdjust, intensity: float, rules: ColorRules
) -> None:
    if not mask.any():
        return
    sigma = rules.skin_feather * max(mask.shape)
    margin = math.ceil(FEATHER_REACH * sigma) + 1
    window = (_span(mask, 1, margin), _span(mask, 0, margin))
    weight = gaussian_blur(mask[window].astype(np.float32), sigma).astype(np.float64)
    skin = lab[mask].astype(np.float64)
    skin = skin[:: -(-skin.shape[0] // SKIN_SAMPLES)]
    gain = min(1.0 + intensity * (adjust.sat - 1.0), rules.max_chroma_gain)
    target = (rules.skin_line_deg + adjust.hue_offset_deg) % FULL_TURN
    degrees = intensity * _skin_rotation(skin, gain, target)
    part = lab[window]
    part[...] = _turned(part.astype(np.float64), degrees * weight, 1.0 + weight * (gain - 1.0))


def _by_rows(values: Float, convert: Callable[[Float], Float], out: Float) -> Float:
    rows = band_rows(values.shape[1])
    for start in range(0, values.shape[0], rows):
        out[start : start + rows] = convert(values[start : start + rows])
    return out


def grain_seed(linear_p3: NDArray[np.floating], codename: str) -> int:
    pixels = np.ascontiguousarray(linear_p3, dtype=np.float32)
    digest = hashlib.sha256()
    digest.update(repr(pixels.shape).encode("ascii"))
    digest.update(pixels.data)
    digest.update(codename.encode("utf-8"))
    return int.from_bytes(digest.digest()[:8], "big")


def render_look(
    linear_p3: NDArray[np.floating],
    look: Look,
    intensity: float,
    rules: EngineRules,
    skin: Mask | None = None,
) -> Rendered:
    check_intensity(intensity)
    check_image(linear_p3)
    pixels = np.asarray(linear_p3, dtype=np.float32)
    spec = look.look
    if skin is not None and skin.shape != pixels.shape[:2]:
        raise ValueError("the skin mask must match the image")
    if intensity == 0.0:
        original = pixels.copy()
        return Rendered(graded=original, final=original.copy())
    lab = _by_rows(pixels, linear_p3_to_oklab, np.empty(pixels.shape, dtype=np.float32))
    grade = _prepare(spec, intensity, rules, measure_scopes(lab, rules.balance))
    _by_rows(lab, grade, lab)
    if skin is not None and spec.color.skin is not None:
        _grade_skin(lab, skin, spec.color.skin, intensity, rules.color)
    seed = grain_seed(pixels, look.codename)
    textured = apply_texture(lab, spec.texture, intensity, seed, rules.texture)
    return Rendered(
        graded=_by_rows(lab, oklab_to_linear_p3, lab),
        final=_by_rows(textured, oklab_to_linear_p3, textured),
    )
