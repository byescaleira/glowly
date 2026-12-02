import math
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.loader import Catalog, load_catalog
from glowly.catalog.rules import load_rules
from glowly.look.render import global_grade, grain_seed, render_look, tone_curve
from glowly.models.enums import Band
from glowly.models.look import Look, SkinAdjust
from glowly.models.rules import EngineRules
from glowly.vision.metrics import gradient_ssim
from glowly.vision.oklab import (
    from_hue_chroma,
    hue_chroma,
    hue_distance,
    linear_p3_to_oklab,
    linear_p3_to_srgb,
    oklab_to_linear_p3,
    srgb_to_linear_p3,
    vectorscope_angle,
)
from glowly.vision.scopes import Scopes, measure_scopes
from tests.vision.synthetic import texture

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]

PHOTO = (
    (0.0, 0.0),
    (0.01, 0.02),
    (0.05, 0.095),
    (0.25, 0.245),
    (0.5, 0.495),
    (0.75, 0.745),
    (0.95, 0.895),
    (0.99, 0.97),
    (1.0, 0.99),
)
CRUSHED = ((0.0, 0.0), (0.02, 0.0), (0.05, 0.03), (0.5, 0.5), (0.95, 0.93), (1.0, 1.0))


@pytest.fixture(scope="module")
def rules() -> EngineRules:
    loaded, issues = load_rules(DATA)
    assert loaded is not None, issues
    return loaded.engine


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    loaded, issues = load_catalog(DATA)
    assert loaded is not None, issues
    return loaded


@pytest.fixture(scope="module")
def umbrella(catalog: Catalog) -> Look:
    look = catalog.by_codename("umbrella")
    assert look is not None
    return look


def neutral_lab(
    points: tuple[tuple[float, float], ...], height: int = 192, width: int = 256
) -> Float:
    count = height * width
    quantiles = [quantile for quantile, _ in points]
    levels = [level for _, level in points]
    lightness = np.interp((np.arange(count) + 0.5) / count, quantiles, levels)
    lab = np.zeros((height, width, 3), dtype=np.float32)
    lab[..., 0] = np.random.default_rng(1).permutation(lightness).reshape(height, width)
    return lab


def scopes_of(linear_p3: Float, rules: EngineRules) -> Scopes:
    return measure_scopes(linear_p3_to_oklab(linear_p3), rules.balance)


def hue_gap(hue: float, target: float) -> float:
    return abs(float(hue_distance(np.array(hue), target)))


def with_tone(look: Look, **changes: float) -> Look:
    tone = look.look.tone.model_copy(update=changes)
    return look.model_copy(update={"look": look.look.model_copy(update={"tone": tone})})


def with_skin(look: Look, offset: float) -> Look:
    skin = SkinAdjust(hue_offset_deg=offset, sat=1.0)
    color = look.look.color.model_copy(update={"skin": skin})
    return look.model_copy(update={"look": look.look.model_copy(update={"color": color})})


def textured_scene() -> Float:
    lab = linear_p3_to_oklab(srgb_to_linear_p3(texture(320, 240, 7)))
    low, high = np.percentile(lab[..., 0], [1, 99])
    lab[..., 0] = 0.1 + 0.82 * (lab[..., 0] - low) / (high - low)
    lab[..., 1:] *= 0.4
    return linear_p3_to_srgb(oklab_to_linear_p3(lab))


def test_intensity_zero_returns_the_original(rules: EngineRules, umbrella: Look) -> None:
    original = np.random.default_rng(2).random((64, 96, 3), dtype=np.float32)
    rendered = render_look(original, umbrella, 0.0, rules)
    assert np.abs(rendered.final - original).max() <= 1e-6
    assert np.abs(rendered.graded - original).max() <= 1e-6


def test_umbrella_reaches_its_numbers(rules: EngineRules, umbrella: Look) -> None:
    photo = oklab_to_linear_p3(neutral_lab(PHOTO))
    before = scopes_of(photo, rules)
    assert before.black_point == pytest.approx(0.02, abs=1e-3)
    assert before.white_point == pytest.approx(0.97, abs=1e-3)
    assert before.contrast == pytest.approx(0.80, abs=1e-3)
    after = scopes_of(render_look(photo, umbrella, 1.0, rules).graded, rules)
    assert after.black_point == pytest.approx(0.05, abs=0.01)
    assert after.white_point == pytest.approx(0.94, abs=0.01)
    assert after.contrast == pytest.approx(0.45, abs=0.02)
    assert hue_gap(after.shadows.hue, 330.0) <= 10.0
    assert after.shadows.strength == pytest.approx(0.04, abs=0.01)


def test_umbrella_goes_seventy_percent_of_the_way(rules: EngineRules, umbrella: Look) -> None:
    photo = oklab_to_linear_p3(neutral_lab(PHOTO))
    before = scopes_of(photo, rules)
    after = scopes_of(render_look(photo, umbrella, 0.7, rules).graded, rules)
    tone = umbrella.look.tone
    for start, goal, reached in (
        (before.black_point, tone.black_point, after.black_point),
        (before.white_point, tone.white_point, after.white_point),
        (before.contrast, tone.contrast, after.contrast),
    ):
        assert reached == pytest.approx(start + 0.7 * (goal - start), abs=0.02)
    assert hue_gap(after.shadows.hue, 330.0) <= 10.0
    assert after.shadows.strength == pytest.approx(0.7 * 0.04, abs=0.02)


def test_green_band_keeps_its_share_of_chroma(rules: EngineRules, umbrella: Look) -> None:
    lab = np.zeros((64, 64, 3), dtype=np.float32)
    hue = math.radians(rules.color.band_hues[Band.GREEN])
    lab[..., 0] = 0.55
    lab[..., 1] = 0.2 * math.cos(hue)
    lab[..., 2] = 0.2 * math.sin(hue)
    photo = oklab_to_linear_p3(lab)
    graded = render_look(photo, umbrella, 1.0, rules).graded
    before = hue_chroma(linear_p3_to_oklab(photo))[1].mean()
    after = hue_chroma(linear_p3_to_oklab(graded))[1].mean()
    assert after / before == pytest.approx(0.42, abs=0.03)


def test_black_point_shift_is_limited(rules: EngineRules, umbrella: Look) -> None:
    look = with_tone(umbrella, black_point=0.25)
    photo = oklab_to_linear_p3(neutral_lab(CRUSHED))
    before = scopes_of(photo, rules)
    after = scopes_of(render_look(photo, look, 1.0, rules).graded, rules)
    assert before.black_point == pytest.approx(0.0, abs=1e-6)
    assert after.black_point - before.black_point <= rules.tone.max_shift + 1e-4
    assert after.black_point >= rules.tone.max_shift - 0.01
    curve = tone_curve(before, look.look.tone, 1.0, rules.tone)
    assert np.all(np.diff(curve(np.linspace(-0.2, 1.3, 30001))) > 0.0)


@pytest.mark.parametrize("intensity", [0.3, 1.0])
def test_every_curve_is_strictly_increasing(
    rules: EngineRules, catalog: Catalog, intensity: float
) -> None:
    grid = np.linspace(-0.2, 1.3, 30001)
    for points in (PHOTO, CRUSHED):
        scopes = measure_scopes(neutral_lab(points), rules.balance)
        for look in catalog.looks:
            curve = tone_curve(scopes, look.look.tone, intensity, rules.tone)
            assert np.all(np.diff(curve(grid)) > 0.0), look.codename


def test_curve_is_the_identity_at_zero(rules: EngineRules, umbrella: Look) -> None:
    scopes = measure_scopes(neutral_lab(PHOTO), rules.balance)
    curve = tone_curve(scopes, umbrella.look.tone, 0.0, rules.tone)
    grid = np.linspace(-0.1, 1.1, 1201)
    assert np.abs(curve(grid) - grid).max() < 1e-9


def test_same_photo_same_pixels(rules: EngineRules, umbrella: Look) -> None:
    photo = oklab_to_linear_p3(neutral_lab(PHOTO))
    first = render_look(photo, umbrella, 0.7, rules)
    second = render_look(photo, umbrella, 0.7, rules)
    assert np.array_equal(first.final, second.final)
    renamed = umbrella.model_copy(update={"codename": "umbrella-two"})
    other = render_look(photo, renamed, 0.7, rules)
    assert np.array_equal(first.graded, other.graded)
    assert not np.array_equal(first.final, other.final)


def test_grain_seed_follows_pixels_and_codename() -> None:
    photo = np.random.default_rng(3).random((8, 8, 3), dtype=np.float32)
    seed = grain_seed(photo, "umbrella")
    assert seed == grain_seed(photo.copy(), "umbrella")
    assert seed != grain_seed(photo, "neon")
    changed = photo.copy()
    changed[0, 0, 0] += 0.01
    assert seed != grain_seed(changed, "umbrella")


def test_every_look_keeps_the_structure(rules: EngineRules, catalog: Catalog) -> None:
    scene = textured_scene()
    photo = srgb_to_linear_p3(scene)
    assert len(catalog.looks) == 32
    for look in catalog.looks:
        rendered = render_look(photo, look, 1.0, rules)
        assert np.isfinite(rendered.graded).all(), look.codename
        assert np.isfinite(rendered.final).all(), look.codename
        assert gradient_ssim(scene, linear_p3_to_srgb(rendered.graded)) >= 0.95, look.codename


def test_global_grade_matches_the_render(rules: EngineRules, umbrella: Look) -> None:
    lab = neutral_lab(PHOTO)
    lab[..., 1] = 0.03
    photo = oklab_to_linear_p3(lab)
    lab = linear_p3_to_oklab(photo)
    scopes = measure_scopes(lab, rules.balance)
    direct = global_grade(lab, umbrella.look, 0.8, rules, scopes)
    rendered = render_look(photo, umbrella, 0.8, rules)
    assert np.abs(linear_p3_to_oklab(rendered.graded) - direct).max() < 1e-4
    lattice = lab.reshape(-1, 3)[:500]
    flat = global_grade(lattice, umbrella.look, 0.8, rules, scopes)
    assert flat.shape == lattice.shape
    assert np.abs(flat - direct.reshape(-1, 3)[:500]).max() < 1e-6


def skin_scene(rules: EngineRules) -> tuple[Float, Mask, Mask]:
    hues = np.arange(0.0, 360.0, 0.25)
    chroma = np.full(hues.shape, 0.08)
    swatches = from_hue_chroma(np.full(hues.shape, 0.7), hues, chroma)
    angles = vectorscope_angle(linear_p3_to_srgb(oklab_to_linear_p3(swatches)))
    skin_hue = hues[np.argmin(np.abs(hue_distance(angles, 140.0)))]
    height, width = 192, 256
    lab = np.zeros((height, width, 3), dtype=np.float32)
    lab[..., 0] = np.linspace(0.1, 0.9, height * width).reshape(height, width)
    mask = np.zeros((height, width), dtype=np.bool_)
    mask[48:144, 64:192] = True
    lab[mask] = from_hue_chroma(np.array([0.7]), np.array([skin_hue]), np.array([0.08]))[0]
    reach = math.ceil(4 * rules.color.skin_feather * width) + 1
    inner = np.zeros_like(mask)
    inner[48 + reach : 144 - reach, 64 + reach : 192 - reach] = True
    far = np.ones_like(mask)
    far[48 - reach : 144 + reach, 64 - reach : 192 + reach] = False
    return oklab_to_linear_p3(lab), mask, inner | far


@pytest.mark.parametrize("offset", [0.0, 8.0])
def test_skin_moves_to_the_skin_line(rules: EngineRules, umbrella: Look, offset: float) -> None:
    photo, mask, checked = skin_scene(rules)
    inner = checked & mask
    far = checked & ~mask
    look = with_skin(umbrella, offset)
    rendered = render_look(photo, look, 1.0, rules, mask)
    plain = render_look(photo, look, 1.0, rules)
    angle = np.median(vectorscope_angle(linear_p3_to_srgb(rendered.graded[inner])))
    before = np.median(vectorscope_angle(linear_p3_to_srgb(plain.graded[inner])))
    target = rules.color.skin_line_deg + offset
    assert angle == pytest.approx(target, abs=1.0)
    assert abs(before - target) > 5.0
    assert np.array_equal(rendered.graded[far], plain.graded[far])


def test_bad_inputs_are_refused(rules: EngineRules, umbrella: Look) -> None:
    photo = np.zeros((8, 8, 3), dtype=np.float32)
    with pytest.raises(ValueError, match="intensity"):
        render_look(photo, umbrella, 1.5, rules)
    with pytest.raises(ValueError, match="height x width x 3"):
        render_look(photo[..., :2], umbrella, 0.5, rules)
    with pytest.raises(ValueError, match="skin mask"):
        render_look(photo, umbrella, 0.5, rules, np.ones((4, 4), dtype=np.bool_))
