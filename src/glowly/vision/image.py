import hashlib
import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pi_heif
from numpy.typing import NDArray
from PIL import Image, ImageCms, ImageOps

MAX_PIXELS = 100_000_000
JPEG_QUALITY = 95
SEND_NAME = "photo.jpg"
ORIENTATION_TAG = 0x0112
SWAPPED_ORIENTATIONS = frozenset({5, 6, 7, 8})
_CMS = vars(ImageCms)
_create_profile: Callable[[str], object] = _CMS["createProfile"]
_new_profile: Callable[[object], ImageCms.ImageCmsProfile] = _CMS["ImageCmsProfile"]
SRGB = _new_profile(_create_profile("sRGB"))

pi_heif.register_heif_opener()

Float = NDArray[np.float32]


class ImageError(Exception):
    pass


@dataclass(frozen=True)
class SendCopy:
    path: Path
    width: int
    height: int
    sha256: str


def _open(path: Path) -> Image.Image:
    try:
        image = Image.open(path)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ImageError(f"{path.name} is not a readable image") from error
    if image.width * image.height > MAX_PIXELS:
        raise ImageError("image is larger than 100 megapixels")
    return image


def _to_srgb(image: Image.Image) -> Image.Image:
    icc = image.info.get("icc_profile")
    if image.mode not in ("RGB", "CMYK", "L"):
        image = image.convert("RGB")
    if isinstance(icc, bytes) and icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            converted = ImageCms.profileToProfile(image, source, SRGB, outputMode="RGB")
        except ImageCms.PyCMSError:
            converted = None
        if converted is not None:
            return converted
    return image.convert("RGB")


def srgb_icc() -> bytes:
    return SRGB.tobytes()


def open_rgb(path: Path) -> Image.Image:
    image = _open(path)
    try:
        upright = ImageOps.exif_transpose(image)
        upright.load()
    except (OSError, ValueError) as error:
        raise ImageError(f"{path.name} is not a readable image") from error
    return _to_srgb(upright)


def image_size(path: Path) -> tuple[int, int]:
    image = _open(path)
    width, height = image.size
    orientation = image.getexif().get(ORIENTATION_TAG)
    return (height, width) if orientation in SWAPPED_ORIENTATIONS else (width, height)


def to_float(image: Image.Image) -> Float:
    return np.asarray(image.convert("RGB"), dtype=np.float32) / np.float32(255.0)


def to_uint8(image: Float) -> NDArray[np.uint8]:
    return np.clip(image * 255.0 + 0.5, 0, 255).astype(np.uint8)


def load_image(path: Path) -> Float:
    return to_float(open_rgb(path))


def make_send_copy(path: Path, long_side: int, folder: Path) -> SendCopy:
    image = open_rgb(path)
    width, height = image.size
    scale = min(1.0, long_side / max(width, height))
    if scale < 1.0:
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    clean = Image.fromarray(np.asarray(image, dtype=np.uint8))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / SEND_NAME
    clean.save(target, "JPEG", quality=JPEG_QUALITY, subsampling=0)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return SendCopy(path=target, width=clean.width, height=clean.height, sha256=digest)


def save_png(image: Float, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(to_uint8(image)).save(path, "PNG")
