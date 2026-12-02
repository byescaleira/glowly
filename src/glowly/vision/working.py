import hashlib
import io
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageCms, ImageOps, TiffImagePlugin

from glowly.vision import icc
from glowly.vision.image import (
    MAX_PIXELS,
    SIXTEEN_BIT_MAX,
    SIXTEEN_BIT_MODES,
    SRGB,
    ImageError,
    srgb_icc,
)
from glowly.vision.oklab import LINEAR_LIMIT, SRGB_TO_P3, XYZ_TO_P3

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Codes = NDArray[np.uint8] | NDArray[np.uint16]

EIGHT_BITS = 8
SIXTEEN_BITS = 16
EIGHT_BIT_MAX = 255
CHANNELS = 3
BITS_PER_SAMPLE_TAG = 258
PHOTOMETRIC_TAG = 262
PHOTOMETRIC_RGB = 2
SIXTEEN_BIT_SAMPLES = ((16, 16, 16), (16, 16, 16, 16))
BAND_ROWS = 512
RGB_MODES = frozenset({"RGB", "RGBA", "RGBX", "RGBa", "P", "PA"})
GRAY_MODES = frozenset({"L", "LA", "La", "1"})
CMS_MODES = frozenset({"RGB", "CMYK", "L"})
SRGB_CURVE = icc.Curve(
    icc.CurveKind.PARAMETRIC, (2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, LINEAR_LIMIT), 3
)


class ProfileKind(StrEnum):
    MATRIX = "matrix"
    CONVERTED = "converted"


@dataclass(frozen=True)
class Source:
    format: str
    bit_depth: int
    icc: bytes | None
    profile: ProfileKind
    exif: bytes | None
    width: int
    height: int


@dataclass(frozen=True)
class Original:
    linear_p3: Float
    source: Source
    sha256: str


@dataclass(frozen=True)
class _Space:
    to_p3: Double
    curves: tuple[icc.Curve, icc.Curve, icc.Curve]


SRGB_SPACE = _Space(SRGB_TO_P3, (SRGB_CURVE, SRGB_CURVE, SRGB_CURVE))


@dataclass(frozen=True)
class _Decoded:
    codes: Codes
    space: _Space
    kind: ProfileKind
    bit_depth: int


def _space(profile: icc.MatrixProfile | None) -> _Space:
    if profile is None:
        return SRGB_SPACE
    return _Space(XYZ_TO_P3 @ profile.to_xyz_d65, profile.curves)


def _unreadable(path: Path) -> ImageError:
    return ImageError(f"{path.name} is not a readable image")


def _open(data: bytes, path: Path, max_pixels: int) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise _unreadable(path) from error
    if image.width * image.height > max_pixels:
        image.close()
        raise ImageError(f"image is larger than {max_pixels // 1_000_000} megapixels")
    return image


def _metadata(image: Image.Image, key: str) -> bytes | None:
    value = image.info.get(key)
    return value if isinstance(value, bytes) and value else None


def _is_sixteen_bit_rgb(image: Image.Image) -> bool:
    if not isinstance(image, TiffImagePlugin.TiffImageFile):
        return False
    bits = image.tag_v2.get(BITS_PER_SAMPLE_TAG)
    photometric = image.tag_v2.get(PHOTOMETRIC_TAG)
    return bits in SIXTEEN_BIT_SAMPLES and photometric == PHOTOMETRIC_RGB


def _sixteen_bit_codes(data: bytes) -> NDArray[np.uint16]:
    raw = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.dtype != np.uint16 or raw.ndim != CHANNELS or raw.shape[2] < CHANNELS:
        raise ValueError("not a 16-bit RGB image")
    return np.asarray(raw, dtype=np.uint16)[..., CHANNELS - 1 :: -1]


def _eight_bit_gray(image: Image.Image) -> Image.Image:
    values = np.asarray(image, dtype=np.float32) / SIXTEEN_BIT_MAX
    gray = np.clip(values * EIGHT_BIT_MAX + 0.5, 0, EIGHT_BIT_MAX).astype(np.uint8)
    return Image.fromarray(gray, "L")


def _to_srgb(image: Image.Image, profile: bytes | None) -> NDArray[np.uint8]:
    if image.mode in GRAY_MODES:
        image = image.convert("L")
    elif image.mode not in CMS_MODES:
        image = image.convert("RGB")
    converted = None
    if profile is not None:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            converted = ImageCms.profileToProfile(image, source, SRGB, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            converted = None
    rgb = converted if converted is not None else image.convert("RGB")
    return np.asarray(rgb, dtype=np.uint8)


def _sixteen_bit(data: bytes, profile_icc: bytes | None) -> _Decoded:
    codes = _sixteen_bit_codes(data)
    profile = icc.parse_matrix_profile(profile_icc) if profile_icc else None
    if profile_icc is None or profile is not None:
        return _Decoded(codes, _space(profile), ProfileKind.MATRIX, SIXTEEN_BITS)
    eight = quantize(codes.astype(np.float32) / SIXTEEN_BIT_MAX, EIGHT_BITS)
    srgb = _to_srgb(Image.fromarray(eight, "RGB"), profile_icc)
    return _Decoded(srgb, SRGB_SPACE, ProfileKind.CONVERTED, SIXTEEN_BITS)


def _eight_bit(image: Image.Image, profile_icc: bytes | None) -> _Decoded:
    upright = ImageOps.exif_transpose(image)
    upright.load()
    if upright.mode in SIXTEEN_BIT_MODES:
        upright = _eight_bit_gray(upright)
    profile = icc.parse_matrix_profile(profile_icc) if profile_icc else None
    if profile is not None and upright.mode in RGB_MODES:
        codes = np.asarray(upright.convert("RGB"), dtype=np.uint8)
        return _Decoded(codes, _space(profile), ProfileKind.MATRIX, EIGHT_BITS)
    if profile_icc is None and upright.mode in RGB_MODES | GRAY_MODES:
        codes = np.asarray(upright.convert("RGB"), dtype=np.uint8)
        return _Decoded(codes, SRGB_SPACE, ProfileKind.MATRIX, EIGHT_BITS)
    return _Decoded(_to_srgb(upright, profile_icc), SRGB_SPACE, ProfileKind.CONVERTED, EIGHT_BITS)


def _linear_p3(codes: Codes, space: _Space) -> Float:
    levels = np.linspace(0.0, 1.0, int(np.iinfo(codes.dtype).max) + 1)
    linear = np.empty(codes.shape, dtype=np.float32)
    for channel, curve in enumerate(space.curves):
        table = curve.decode(levels).astype(np.float32)
        linear[..., channel] = table[codes[..., channel]]
    mixed = linear.reshape(-1, CHANNELS) @ space.to_p3.T.astype(np.float32)
    return mixed.reshape(codes.shape).astype(np.float32, copy=False)


def read_original(path: Path, max_pixels: int = MAX_PIXELS) -> Original:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise _unreadable(path) from error
    with _open(data, path, max_pixels) as image:
        profile_icc = _metadata(image, "icc_profile")
        try:
            if _is_sixteen_bit_rgb(image):
                decoded = _sixteen_bit(data, profile_icc)
            else:
                decoded = _eight_bit(image, profile_icc)
        except (OSError, ValueError, cv2.error) as error:
            raise _unreadable(path) from error
        image_format = (image.format or "").lower()
        exif = _metadata(image, "exif")
    linear = _linear_p3(decoded.codes, decoded.space)
    height, width = linear.shape[:2]
    source = Source(
        format=image_format,
        bit_depth=decoded.bit_depth,
        icc=profile_icc,
        profile=decoded.kind,
        exif=exif,
        width=width,
        height=height,
    )
    return Original(linear, source, hashlib.sha256(data).hexdigest())


def _output(source: Source) -> tuple[_Space, bytes]:
    if source.profile is ProfileKind.MATRIX and source.icc:
        profile = icc.parse_matrix_profile(source.icc)
        if profile is not None:
            return _space(profile), source.icc
    return SRGB_SPACE, srgb_icc()


def to_encoded(linear_p3: NDArray[np.floating], source: Source) -> tuple[Float, bytes]:
    space, output_icc = _output(source)
    from_p3 = np.linalg.inv(space.to_p3).T.astype(np.float32)
    encoded = np.empty(linear_p3.shape, dtype=np.float32)
    for start in range(0, linear_p3.shape[0], BAND_ROWS):
        rows = slice(start, start + BAND_ROWS)
        band = np.asarray(linear_p3[rows], dtype=np.float32)
        rgb = (band.reshape(-1, CHANNELS) @ from_p3).reshape(band.shape)
        for channel, curve in enumerate(space.curves):
            encoded[rows, :, channel] = np.clip(curve.encode(rgb[..., channel]), 0.0, 1.0)
    return encoded, output_icc


def from_encoded(encoded: NDArray[np.floating], source: Source) -> Float:
    space, _ = _output(source)
    to_p3 = space.to_p3.T.astype(np.float32)
    linear = np.empty(encoded.shape, dtype=np.float32)
    for start in range(0, encoded.shape[0], BAND_ROWS):
        rows = slice(start, start + BAND_ROWS)
        band = np.asarray(encoded[rows], dtype=np.float32)
        rgb = np.stack(
            [curve.decode(band[..., channel]) for channel, curve in enumerate(space.curves)],
            axis=-1,
        ).astype(np.float32)
        linear[rows] = (rgb.reshape(-1, CHANNELS) @ to_p3).reshape(band.shape)
    return linear


def quantize(encoded: NDArray[np.floating], bit_depth: int) -> Codes:
    if bit_depth == SIXTEEN_BITS:
        scaled = np.clip(encoded * SIXTEEN_BIT_MAX + 0.5, 0, SIXTEEN_BIT_MAX)
        return scaled.astype(np.uint16)
    if bit_depth == EIGHT_BITS:
        return np.clip(encoded * EIGHT_BIT_MAX + 0.5, 0, EIGHT_BIT_MAX).astype(np.uint8)
    raise ValueError(f"bit depth must be 8 or 16, not {bit_depth}")
