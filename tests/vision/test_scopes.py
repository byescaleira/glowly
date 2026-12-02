import math
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.rules import load_rules
from glowly.models.rules import BalanceRules
from glowly.vision.oklab import hue_distance
from glowly.vision.scopes import measure_scopes, range_weights, smoothstep

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

Float = NDArray[np.float32]


@pytest.fixture(scope="module")
def rules() -> BalanceRules:
    loaded, issues = load_rules(DATA)
    assert loaded is not None, issues
    return loaded.engine.balance


def ramp(height: int = 200, width: int = 300) -> Float:
    lab = np.zeros((height, width, 3), dtype=np.float32)
    lab[..., 0] = np.linspace(0.0, 1.0, height * width, dtype=np.float32).reshape(height, width)
    return lab


def paint(lab: Float, where: NDArray[np.bool_], hue: float, chroma: float) -> None:
    lab[where, 1] = chroma * math.cos(math.radians(hue))
    lab[where, 2] = chroma * math.sin(math.radians(hue))


def test_uniform_ramp_scopes(rules: BalanceRules) -> None:
    scopes = measure_scopes(ramp(), rules)
    assert scopes.black_point == pytest.approx(0.01, abs=0.01)
    assert scopes.white_point == pytest.approx(0.99, abs=0.01)
    assert scopes.contrast == pytest.approx(0.90, abs=0.01)
    assert scopes.midtone_slope == pytest.approx(1.00, abs=0.01)
    assert scopes.p50 == pytest.approx(0.5, abs=0.01)
    assert scopes.chroma == pytest.approx(0.0, abs=1e-9)
    assert all(tint.strength == pytest.approx(0.0, abs=1e-9) for tint in scopes.tints)


def test_tinted_shadows_give_the_hue_and_strength(rules: BalanceRules) -> None:
    lab = ramp()
    paint(lab, lab[..., 0] < rules.shadows_below + rules.ramp / 2, 200.0, 0.05)
    scopes = measure_scopes(lab, rules)
    assert 195.0 <= scopes.shadows.hue <= 205.0
    assert 0.045 <= scopes.shadows.strength <= 0.055
    assert scopes.highlights.strength < 1e-3


def test_range_weights_cover_the_scale(rules: BalanceRules) -> None:
    lightness = np.linspace(0.0, 1.0, 1001)
    shadows, midtones, highlights = range_weights(lightness, rules)
    assert shadows[0] == 1.0
    assert highlights[-1] == 1.0
    assert midtones[500] == pytest.approx(1.0, abs=0.1)
    assert np.all(np.diff(shadows) <= 0.0)
    assert np.all(np.diff(highlights) >= 0.0)
    assert np.all(midtones >= 0.0)
    assert np.abs(shadows + midtones + highlights - 1.0).max() < 1e-9
    assert shadows[lightness < rules.shadows_below - rules.ramp / 2].min() == 1.0
    assert highlights[lightness > rules.highlights_above + rules.ramp / 2].min() == 1.0


def test_smoothstep_is_clamped_and_smooth() -> None:
    values = smoothstep(0.2, 0.6, np.array([0.0, 0.2, 0.4, 0.6, 1.0]))
    assert values.tolist() == pytest.approx([0.0, 0.0, 0.5, 1.0, 1.0])


def test_mask_limits_the_measure(rules: BalanceRules) -> None:
    lab = ramp()
    mask = np.zeros(lab.shape[:2], dtype=np.bool_)
    mask[:100] = True
    scopes = measure_scopes(lab, rules, mask)
    assert scopes.white_point < 0.5
    assert scopes.black_point == pytest.approx(0.005, abs=0.005)


def test_bad_masks_are_refused(rules: BalanceRules) -> None:
    lab = ramp()
    with pytest.raises(ValueError, match="no pixels"):
        measure_scopes(lab, rules, np.zeros(lab.shape[:2], dtype=np.bool_))
    with pytest.raises(ValueError, match="must match"):
        measure_scopes(lab, rules, np.ones((3, 3), dtype=np.bool_))


def test_saturated_colors_are_not_a_cast(rules: BalanceRules) -> None:
    lab = ramp()
    paint(lab, lab[..., 0] < 0.4, 140.0, rules.max_strength)
    paint(lab, lab[..., 0] >= rules.highlights_above - rules.ramp / 2, 300.0, 0.02)
    scopes = measure_scopes(lab, rules)
    assert scopes.shadows.strength < 5e-3
    assert abs(float(hue_distance(np.array(scopes.highlights.hue), 300.0))) < 1.0
    assert scopes.highlights.strength == pytest.approx(0.02, abs=1e-4)
    assert scopes.chroma == pytest.approx(0.02, abs=1e-3)
