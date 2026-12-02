import numpy as np
import pytest

from glowly.vision.color import delta_e2000, mean_delta_e, srgb_to_lab

REFERENCE_PAIRS = [
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
    ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
]


@pytest.mark.parametrize(("first", "second", "expected"), REFERENCE_PAIRS)
def test_ciede2000_reference_pairs(
    first: tuple[float, float, float], second: tuple[float, float, float], expected: float
) -> None:
    value = delta_e2000(np.array(first), np.array(second))
    assert abs(float(value) - expected) <= 0.0001


def test_lab_of_white_and_black() -> None:
    pixels = np.array([[[1.0, 1.0, 1.0], [0.0, 0.0, 0.0]]], dtype=np.float32)
    lab = srgb_to_lab(pixels)
    assert lab[0, 0, 0] == pytest.approx(100.0, abs=0.01)
    assert abs(lab[0, 0, 1]) < 0.01 and abs(lab[0, 0, 2]) < 0.01
    assert lab[0, 1, 0] == pytest.approx(0.0, abs=0.01)


def test_mean_delta_e_respects_the_mask() -> None:
    first = np.zeros((2, 2, 3), dtype=np.float32)
    second = first.copy()
    second[0, 0] = (1.0, 0.0, 0.0)
    assert mean_delta_e(first, first) == 0.0
    mask = np.array([[False, True], [True, True]])
    assert mean_delta_e(first, second, mask) == 0.0
    assert mean_delta_e(first, second) > 0.0
    assert mean_delta_e(first, second, np.zeros((2, 2), dtype=bool)) == 0.0
