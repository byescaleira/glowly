from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import ImageCms

from glowly.vision.icc import (
    Curve,
    CurveKind,
    MatrixProfile,
    decode,
    encode,
    parse_matrix_profile,
)
from glowly.vision.image import srgb_icc
from glowly.vision.oklab import P3_TO_XYZ, SRGB_TO_XYZ, srgb_decode

PROFILES = Path("/System/Library/ColorSync/Profiles")
ADOBE_RGB_TO_XYZ = np.array(
    [
        [0.5767309, 0.1855540, 0.1881852],
        [0.2973769, 0.6273491, 0.0752741],
        [0.0270343, 0.0706872, 0.9911085],
    ]
)
SRGB_PARAMETERS = (2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045)
_CMS = vars(ImageCms)
_create_profile: Callable[[str], object] = _CMS["createProfile"]
_new_profile: Callable[[object], ImageCms.ImageCmsProfile] = _CMS["ImageCmsProfile"]


def system_profile(name: str) -> bytes:
    path = PROFILES / name
    if not path.is_file():
        pytest.skip(f"no {name} on this system")
    return path.read_bytes()


def parsed(icc: bytes) -> MatrixProfile:
    profile = parse_matrix_profile(icc)
    assert profile is not None
    return profile


def ramp() -> NDArray[np.float64]:
    return np.linspace(0.0, 1.0, 1001)


def test_pillow_srgb_profile_is_parametric() -> None:
    profile = parsed(srgb_icc())
    assert profile.red.kind is CurveKind.PARAMETRIC
    assert profile.red.function == 3
    assert float(np.abs(profile.to_xyz_d65 - SRGB_TO_XYZ).max()) <= 2e-3
    assert abs(float(profile.red.decode(np.array([0.5]))[0]) - 0.2140) <= 1e-3
    gray = decode(profile, np.full((1, 3), 0.5))
    assert abs(float(gray[0, 1]) - 0.2140) <= 1e-3


@pytest.mark.parametrize(
    ("name", "expected", "kind"),
    [
        ("sRGB Profile.icc", SRGB_TO_XYZ, CurveKind.TABLE),
        ("Display P3.icc", P3_TO_XYZ, CurveKind.PARAMETRIC),
        ("AdobeRGB1998.icc", ADOBE_RGB_TO_XYZ, CurveKind.GAMMA),
    ],
)
def test_system_matrix_profiles(name: str, expected: NDArray[np.float64], kind: CurveKind) -> None:
    profile = parsed(system_profile(name))
    assert profile.red.kind is kind
    assert float(np.abs(profile.to_xyz_d65 - expected).max()) <= 2e-3
    pixels = np.random.default_rng(3).random((50, 40, 3))
    assert float(np.abs(encode(profile, decode(profile, pixels)) - pixels).max()) <= 1e-9


def test_system_srgb_table_decodes_half() -> None:
    profile = parsed(system_profile("sRGB Profile.icc"))
    assert len(profile.red.parameters) == 1024
    assert abs(float(profile.red.decode(np.array([0.5]))[0]) - 0.2140) <= 1e-3


def test_non_matrix_and_broken_profiles_are_none() -> None:
    lab = _new_profile(_create_profile("LAB")).tobytes()
    assert parse_matrix_profile(lab) is None
    assert parse_matrix_profile(np.random.default_rng(7).bytes(600)) is None
    assert parse_matrix_profile(b"") is None
    assert parse_matrix_profile(srgb_icc()[:300]) is None
    broken = bytearray(srgb_icc())
    broken[broken.index(b"para") : broken.index(b"para") + 4] = b"junk"
    assert parse_matrix_profile(bytes(broken)) is None


def test_gray_and_cmyk_system_profiles_are_none() -> None:
    assert parse_matrix_profile(system_profile("Generic Gray Gamma 2.2 Profile.icc")) is None
    assert parse_matrix_profile(system_profile("Generic CMYK Profile.icc")) is None


def test_encode_does_not_clip() -> None:
    profile = parsed(srgb_icc())
    red = encode(profile, P3_TO_XYZ[:, 0])
    assert float(red[0]) > 1.0
    assert float(red[1]) < 0.0


@pytest.mark.parametrize(
    ("curve", "start"),
    [
        (Curve(CurveKind.PARAMETRIC, (2.2,), 0), 0.0),
        (Curve(CurveKind.PARAMETRIC, (2.0, 1.0, -0.1), 1), 0.1),
        (Curve(CurveKind.PARAMETRIC, (2.0, 1.0, -0.1, 0.05), 2), 0.1),
        (Curve(CurveKind.PARAMETRIC, SRGB_PARAMETERS, 3), 0.0),
        (Curve(CurveKind.PARAMETRIC, (*SRGB_PARAMETERS, 0.01, 0.01), 4), 0.0),
        (Curve(CurveKind.GAMMA, (1.8,)), 0.0),
        (Curve(CurveKind.TABLE, (0.0, 0.1, 0.3, 0.6, 1.0)), 0.0),
    ],
)
def test_curves_invert(curve: Curve, start: float) -> None:
    values = np.linspace(start, 1.0, 501)
    assert float(np.abs(curve.encode(curve.decode(values)) - values).max()) <= 1e-12
    positive = values[values > 0]
    assert float(np.abs(curve.decode(-positive) + curve.decode(positive)).max()) <= 1e-12


def test_parametric_functions_follow_the_specification() -> None:
    half = np.array([0.05, 0.6])
    gamma = Curve(CurveKind.PARAMETRIC, (2.2,), 0)
    assert np.allclose(gamma.decode(half), half**2.2)
    clipped = Curve(CurveKind.PARAMETRIC, (2.0, 1.0, -0.1), 1)
    assert np.allclose(clipped.decode(half), [0.0, 0.25])
    lifted = Curve(CurveKind.PARAMETRIC, (2.0, 1.0, -0.1, 0.05), 2)
    assert np.allclose(lifted.decode(half), [0.05, 0.3])
    srgb = Curve(CurveKind.PARAMETRIC, SRGB_PARAMETERS, 3)
    assert np.allclose(srgb.decode(ramp()), srgb_decode(ramp()), atol=1e-6)
    offset = Curve(CurveKind.PARAMETRIC, (*SRGB_PARAMETERS, 0.01, 0.02), 4)
    points = np.array([0.02, 0.6])
    expected = [0.02 / 12.92 + 0.02, float(srgb_decode(points)[1]) + 0.01]
    assert np.allclose(offset.decode(points), expected, atol=1e-6)


def test_table_and_gamma_curves() -> None:
    table = Curve(CurveKind.TABLE, (0.0, 0.25, 1.0))
    assert np.allclose(table.decode(np.array([0.25, 0.75])), [0.125, 0.625])
    assert np.allclose(table.encode(np.array([0.125, 0.625])), [0.25, 0.75])
    gamma = Curve(CurveKind.GAMMA, (2.0,))
    assert np.allclose(gamma.decode(np.array([0.5])), [0.25])
    assert np.allclose(gamma.encode(np.array([0.25])), [0.5])
