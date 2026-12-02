from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from glowly.vision.image import (
    ImageError,
    image_size,
    load_image,
    make_send_copy,
    save_png,
    srgb_icc,
    to_uint8,
)

DISPLAY_P3 = Path("/System/Library/ColorSync/Profiles/Display P3.icc")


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


def test_refuses_huge_and_broken_images(tmp_path: Path) -> None:
    source = write_photo(tmp_path / "in.jpg", (4000, 300))
    with pytest.raises(ImageError, match="image is larger than 1 megapixels"):
        load_image(source, 1_000_000)
    assert load_image(source).shape == (300, 4000, 3)
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")
    with pytest.raises(ImageError, match="not a readable image"):
        load_image(broken)


def test_png_round_trip(tmp_path: Path) -> None:
    pixels = np.full((4, 6, 3), 0.5, dtype=np.float32)
    save_png(pixels, tmp_path / "out" / "a.png")
    assert np.array_equal(to_uint8(load_image(tmp_path / "out" / "a.png")), to_uint8(pixels))


def test_send_copy_is_quality_95(tmp_path: Path) -> None:
    source = write_photo(tmp_path / "in.jpg", (300, 200))
    copy = make_send_copy(source, 2048, tmp_path / "task")
    reference = tmp_path / "reference.jpg"
    with Image.open(copy.path) as sent:
        sent.save(reference, "JPEG", quality=95, subsampling=0)
        tables: object = vars(sent)["quantization"]
    with Image.open(reference) as again:
        assert vars(again)["quantization"] == tables


@pytest.mark.skipif(not DISPLAY_P3.is_file(), reason="no Display P3 profile on this system")
def test_display_p3_is_converted_to_srgb(tmp_path: Path) -> None:
    pixels = np.full((40, 60, 3), (200, 150, 100), dtype=np.uint8)
    profile = DISPLAY_P3.read_bytes()
    source = tmp_path / "p3.jpg"
    Image.fromarray(pixels).save(source, "JPEG", quality=100, icc_profile=profile)
    plain = tmp_path / "plain.jpg"
    Image.fromarray(pixels).save(plain, "JPEG", quality=100)
    converted = to_uint8(load_image(source))[20, 30].astype(int)
    untouched = to_uint8(load_image(plain))[20, 30].astype(int)
    assert int(np.abs(converted - untouched).max()) >= 5
    copy = make_send_copy(source, 2048, tmp_path / "task")
    with Image.open(copy.path) as sent:
        assert "icc_profile" not in sent.info


def test_sixteen_bit_gray_is_scaled(tmp_path: Path) -> None:
    values = np.full((10, 10), 32768, dtype=np.uint16)
    path = tmp_path / "gray16.tif"
    Image.fromarray(values).save(path)
    loaded = load_image(path)
    assert abs(float(loaded.mean()) - 0.5) < 0.01
