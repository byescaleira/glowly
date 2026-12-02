import math
from pathlib import Path

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.rules import load_rules
from glowly.look.texture import apply_texture, gaussian_blur, grain_sigma
from glowly.models.look import Grain, Texture
from glowly.models.rules import TextureRules

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

Float = NDArray[np.float32]

GRAIN = Texture(grain=Grain(amount=0.5, size=0.4))
FULL = Texture(grain=Grain(amount=0.35, size=0.4), halation=0.5, vignette=0.5)


@pytest.fixture(scope="module")
def rules() -> TextureRules:
    loaded, issues = load_rules(DATA)
    assert loaded is not None, issues
    return loaded.engine.texture


def flat(lightness: float, height: int = 512, width: int = 512) -> Float:
    lab = np.zeros((height, width, 3), dtype=np.float32)
    lab[..., 0] = lightness
    return lab


def test_grain_sigma_follows_size_and_long_side(rules: TextureRules) -> None:
    expected = (rules.grain_blur_base + rules.grain_blur_size * 0.4) * 4032 / rules.grain_reference
    assert grain_sigma(FULL, 4032, rules) == pytest.approx(expected)
    assert grain_sigma(FULL, 8064, rules) == pytest.approx(2 * expected)


def test_intensity_zero_changes_nothing(rules: TextureRules) -> None:
    lab = np.random.default_rng(1).random((64, 80, 3), dtype=np.float32)
    assert np.array_equal(apply_texture(lab, FULL, 0.0, 5, rules), lab)


def test_grain_deviation_on_a_flat_area(rules: TextureRules) -> None:
    lab = flat(0.5)
    expected = rules.grain_sigma * GRAIN.grain.amount
    full = apply_texture(lab, GRAIN, 1.0, 9, rules)
    half = apply_texture(lab, GRAIN, 0.5, 9, rules)
    assert float(full[..., 0].std()) == pytest.approx(expected, rel=0.05)
    assert float(half[..., 0].std()) == pytest.approx(expected / 2, rel=0.05)
    assert float(full[..., 0].mean()) == pytest.approx(0.5, abs=1e-3)
    assert np.array_equal(full[..., 1:], lab[..., 1:])


def test_grain_is_weaker_in_deep_shadows(rules: TextureRules) -> None:
    lab = flat(rules.grain_shadow_level / 2)
    expected = rules.grain_sigma * GRAIN.grain.amount * rules.grain_shadow_factor
    textured = apply_texture(lab, GRAIN, 1.0, 9, rules)
    assert float(textured[..., 0].std()) == pytest.approx(expected, rel=0.05)


def test_grain_follows_the_seed(rules: TextureRules) -> None:
    lab = flat(0.5, 64, 64)
    first = apply_texture(lab, GRAIN, 1.0, 3, rules)
    assert np.array_equal(first, apply_texture(lab, GRAIN, 1.0, 3, rules))
    assert not np.array_equal(first, apply_texture(lab, GRAIN, 1.0, 4, rules))


def test_vignette_darkens_the_corners_only(rules: TextureRules) -> None:
    texture = Texture(grain=Grain(amount=0.0, size=0.0), vignette=1.0)
    lab = flat(0.5, 101, 151)
    result = apply_texture(lab, texture, 1.0, 0, rules)
    assert result[50, 75, 0] == pytest.approx(0.5)
    assert result[0, 0, 0] == pytest.approx(0.5 * (1 - rules.vignette_depth), abs=1e-6)
    assert result[0, 0, 0] < result[25, 37, 0] <= result[50, 75, 0]


def test_halation_warms_around_the_highlights(rules: TextureRules) -> None:
    texture = Texture(grain=Grain(amount=0.0, size=0.0), halation=1.0)
    lab = flat(0.2, 200, 200)
    cv2.circle(lab, (100, 100), 20, (1.0, 0.0, 0.0), -1)
    result = apply_texture(lab, texture, 1.0, 0, rules)
    near = result[100, 122]
    hue = math.degrees(math.atan2(float(near[2]), float(near[1])))
    assert math.hypot(float(near[1]), float(near[2])) > 0.01
    assert hue == pytest.approx(rules.halation_hue, abs=0.5)
    assert np.array_equal(result[:5, :5], lab[:5, :5])
    assert np.array_equal(result[..., 0], lab[..., 0])


def test_wide_blur_matches_the_direct_blur() -> None:
    plane = np.zeros((300, 400), dtype=np.float32)
    cv2.circle(plane, (200, 150), 40, 1.0, -1)
    direct = cv2.GaussianBlur(plane, (0, 0), 20.0)
    assert np.abs(gaussian_blur(plane, 20.0) - direct).max() < 0.03
    assert np.array_equal(gaussian_blur(plane, 0.0), plane)


def test_bad_inputs_are_refused(rules: TextureRules) -> None:
    with pytest.raises(ValueError, match="intensity"):
        apply_texture(flat(0.5, 4, 4), FULL, -0.1, 0, rules)
    with pytest.raises(ValueError, match="height x width x 3"):
        apply_texture(np.zeros((4, 4), dtype=np.float32), FULL, 0.5, 0, rules)
