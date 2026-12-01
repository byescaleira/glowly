from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from glowly.vision import image as image_module
from glowly.vision.image import (
    ImageError,
    image_size,
    load_image,
    make_send_copy,
    save_png,
    srgb_icc,
    to_uint8,
)


def write_photo(path: Path, size: tuple[int, int], orientation: int | None = None) -> Path:
    pixels = np.zeros((size[1], size[0], 3), dtype=np.uint8)
    pixels[:, : size[0] // 2] = (200, 40, 40)
    pixels[:, size[0] // 2 :] = (40, 40, 200)
    exif = Image.Exif()
    exif[0x010F] = "Camera"
    if orientation is not None:
        exif[0x0112] = orientation
    Image.fromarray(pixels).save(path, "JPEG", exif=exif.tobytes(), icc_profile=srgb_icc())
    return path


def test_send_copy_rotates_reduces_and_strips_metadata(tmp_path: Path) -> None:
    source = write_photo(tmp_path / "in.jpg", (400, 300), orientation=6)
    assert image_size(source) == (300, 400)
    copy = make_send_copy(source, 200, tmp_path / "task")
    assert copy.path.name == "photo.jpg"
    assert (copy.width, copy.height) == (150, 200)
    with Image.open(copy.path) as sent:
        assert sent.format == "JPEG"
        assert "icc_profile" not in sent.info
        assert len(sent.getexif()) == 0
    assert len(copy.sha256) == 64


def test_send_copy_never_enlarges(tmp_path: Path) -> None:
    source = write_photo(tmp_path / "small.jpg", (80, 60))
    copy = make_send_copy(source, 2048, tmp_path / "task")
    assert (copy.width, copy.height) == (80, 60)


def test_load_image_is_float_srgb(tmp_path: Path) -> None:
    source = write_photo(tmp_path / "in.jpg", (40, 20))
    loaded = load_image(source)
    assert loaded.dtype == np.float32
    assert loaded.shape == (20, 40, 3)
    assert float(loaded.min()) >= 0.0 and float(loaded.max()) <= 1.0
    assert loaded[10, 5, 0] > loaded[10, 5, 2]


def test_refuses_huge_and_broken_images(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = write_photo(tmp_path / "in.jpg", (40, 20))
    monkeypatch.setattr(image_module, "MAX_PIXELS", 100)
    with pytest.raises(ImageError, match="larger than 100 megapixels"):
        load_image(source)
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")
    with pytest.raises(ImageError, match="not a readable image"):
        load_image(broken)


def test_png_round_trip(tmp_path: Path) -> None:
    pixels = np.full((4, 6, 3), 0.5, dtype=np.float32)
    save_png(pixels, tmp_path / "out" / "a.png")
    assert np.array_equal(to_uint8(load_image(tmp_path / "out" / "a.png")), to_uint8(pixels))
