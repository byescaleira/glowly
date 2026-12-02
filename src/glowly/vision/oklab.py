from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

Float = NDArray[np.float32]
Double = NDArray[np.float64]

SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ]
)
P3_TO_XYZ = np.array(
    [
        [0.4865709, 0.2656677, 0.1982173],
        [0.2289746, 0.6917385, 0.0792869],
        [0.0000000, 0.0451134, 1.0439444],
    ]
)
XYZ_TO_P3 = np.linalg.inv(P3_TO_XYZ)
XYZ_TO_SRGB = np.linalg.inv(SRGB_TO_XYZ)
SRGB_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
LMS_TO_OKLAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
OKLAB_TO_LMS = np.linalg.inv(LMS_TO_OKLAB)
P3_TO_LMS = SRGB_TO_LMS @ XYZ_TO_SRGB @ P3_TO_XYZ
LMS_TO_P3 = np.linalg.inv(P3_TO_LMS)
P3_TO_SRGB = XYZ_TO_SRGB @ P3_TO_XYZ
SRGB_TO_P3 = np.linalg.inv(P3_TO_SRGB)
LUMA_709 = np.array([0.2126, 0.7152, 0.0722])
LINEAR_LIMIT = 0.04045
ENCODED_LIMIT = 0.0031308
FULL_TURN = 360.0


def _apply(matrix: Double, pixels: NDArray[np.floating]) -> Float:
    return np.asarray(pixels, dtype=np.float32) @ matrix.T.astype(np.float32)


def srgb_decode(encoded: NDArray[np.floating]) -> Float:
    values = np.asarray(encoded, dtype=np.float32)
    magnitude = np.abs(values)
    linear = np.where(
        magnitude <= LINEAR_LIMIT,
        magnitude / np.float32(12.92),
        ((magnitude + np.float32(0.055)) / np.float32(1.055)) ** np.float32(2.4),
    )
    return (np.sign(values) * linear).astype(np.float32)


def srgb_encode(linear: NDArray[np.floating]) -> Float:
    values = np.asarray(linear, dtype=np.float32)
    magnitude = np.abs(values)
    encoded = np.where(
        magnitude <= ENCODED_LIMIT,
        magnitude * np.float32(12.92),
        np.float32(1.055) * magnitude ** np.float32(1 / 2.4) - np.float32(0.055),
    )
    return (np.sign(values) * encoded).astype(np.float32)


def linear_p3_to_oklab(pixels: NDArray[np.floating]) -> Float:
    lms = _apply(P3_TO_LMS, pixels)
    return _apply(LMS_TO_OKLAB, np.cbrt(lms)).astype(np.float32)


def oklab_to_linear_p3(lab: NDArray[np.floating]) -> Float:
    root = _apply(OKLAB_TO_LMS, lab)
    return _apply(LMS_TO_P3, root**3).astype(np.float32)


def linear_srgb_to_oklab(pixels: NDArray[np.floating]) -> Float:
    lms = _apply(SRGB_TO_LMS, pixels)
    return _apply(LMS_TO_OKLAB, np.cbrt(lms)).astype(np.float32)


def linear_p3_to_srgb(pixels: NDArray[np.floating]) -> Float:
    linear = _apply(P3_TO_SRGB, pixels)
    return np.clip(srgb_encode(linear), 0.0, 1.0).astype(np.float32)


def srgb_to_linear_p3(encoded: NDArray[np.floating]) -> Float:
    return _apply(SRGB_TO_P3, srgb_decode(encoded)).astype(np.float32)


def hue_chroma(lab: NDArray[np.floating]) -> tuple[Double, Double]:
    a = lab[..., 1].astype(np.float64)
    b = lab[..., 2].astype(np.float64)
    return np.degrees(np.arctan2(b, a)) % FULL_TURN, np.hypot(a, b)


def from_hue_chroma(lightness: NDArray[np.floating], hue: Double, chroma: Double) -> Float:
    radians = np.radians(hue)
    stacked = np.stack(
        [lightness.astype(np.float64), chroma * np.cos(radians), chroma * np.sin(radians)],
        axis=-1,
    )
    return stacked.astype(np.float32)


def vectorscope_angle(encoded_srgb: NDArray[np.floating]) -> Double:
    values = encoded_srgb.astype(np.float64)
    luma = values @ LUMA_709
    cb = (values[..., 2] - luma) / (2 * (1 - LUMA_709[2]))
    cr = (values[..., 0] - luma) / (2 * (1 - LUMA_709[0]))
    return np.degrees(np.arctan2(cr, cb)) % FULL_TURN


def hue_distance(first: Double, second: Double | float) -> Double:
    return (np.asarray(first - second) + FULL_TURN / 2) % FULL_TURN - FULL_TURN / 2


def map_rows(
    image: NDArray[np.floating], function: Callable[[Float], Float], rows: int = 512
) -> Float:
    result = np.empty(image.shape, dtype=np.float32)
    for start in range(0, image.shape[0], rows):
        band = slice(start, start + rows)
        result[band] = function(np.asarray(image[band], dtype=np.float32))
    return result
