import numpy as np
import pytest

from glowly.vision.oklab import (
    P3_TO_SRGB,
    SRGB_TO_P3,
    hue_chroma,
    hue_distance,
    linear_p3_to_oklab,
    linear_p3_to_srgb,
    linear_srgb_to_oklab,
    oklab_to_linear_p3,
    srgb_decode,
    srgb_encode,
    srgb_to_linear_p3,
    vectorscope_angle,
)


def test_srgb_white_and_red_match_the_reference() -> None:
    lab = linear_srgb_to_oklab(np.array([[1.0, 1.0, 1.0], [1.0, 0.0, 0.0]], dtype=np.float32))
    assert lab[0] == pytest.approx([1.0, 0.0, 0.0], abs=1e-5)
    assert lab[1] == pytest.approx([0.627955, 0.224863, 0.125846], abs=1e-5)


def test_p3_red_and_the_way_back() -> None:
    red = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    lab = linear_p3_to_oklab(red)
    assert lab[0] == pytest.approx([0.6485, 0.2620, 0.1450], abs=1e-3)
    assert oklab_to_linear_p3(lab)[0] == pytest.approx([1.0, 0.0, 0.0], abs=1e-5)


def test_p3_and_srgb_paths_agree() -> None:
    rng = np.random.default_rng(3)
    srgb = rng.random((32, 3)).astype(np.float32)
    through_p3 = linear_p3_to_oklab(srgb @ SRGB_TO_P3.T.astype(np.float32))
    direct = linear_srgb_to_oklab(srgb)
    assert np.abs(through_p3 - direct).max() < 1e-5
    assert np.abs((SRGB_TO_P3 @ P3_TO_SRGB) - np.eye(3)).max() < 1e-12


def test_transfer_curve_round_trip_keeps_the_sign() -> None:
    values = np.linspace(-0.2, 1.2, 50).astype(np.float32)
    assert np.abs(srgb_decode(srgb_encode(values)) - values).max() < 1e-5
    assert srgb_decode(np.array([0.5], dtype=np.float32))[0] == pytest.approx(0.214041, abs=1e-6)


def test_encoded_srgb_round_trip_through_p3() -> None:
    rng = np.random.default_rng(4)
    encoded = rng.random((10, 10, 3)).astype(np.float32)
    back = linear_p3_to_srgb(srgb_to_linear_p3(encoded))
    assert np.abs(back - encoded).max() < 1e-5


def test_vectorscope_angle_of_skin_and_primaries() -> None:
    colors = np.array(
        [[194, 150, 130], [115, 82, 68], [255, 0, 0], [255, 255, 0]], dtype=np.float32
    )
    angles = vectorscope_angle(colors / 255.0)
    assert angles[0] == pytest.approx(123.3, abs=0.1)
    assert angles[1] == pytest.approx(122.2, abs=0.1)
    assert angles[2] == pytest.approx(102.9, abs=0.1)
    assert angles[3] == pytest.approx(174.8, abs=0.1)


def test_hue_helpers() -> None:
    lab = np.array([[0.5, 0.0, 0.1]], dtype=np.float32)
    hue, chroma = hue_chroma(lab)
    assert hue[0] == pytest.approx(90.0)
    assert chroma[0] == pytest.approx(0.1)
    assert hue_distance(np.array([350.0]), 10.0)[0] == pytest.approx(-20.0)
