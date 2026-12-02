import hashlib
import struct
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image, ImageCms

from glowly.vision.image import ImageError, load_image, srgb_icc, to_uint8
from glowly.vision.oklab import SRGB_TO_P3, srgb_decode, srgb_to_linear_p3
from glowly.vision.working import ProfileKind, quantize, read_original, to_encoded

PROFILES = Path("/System/Library/ColorSync/Profiles")
SHORT = 3
LONG = 4
UNDEFINED = 7


def system_profile(name: str) -> bytes:
    path = PROFILES / name
    if not path.is_file():
        pytest.skip(f"no {name} on this system")
    return path.read_bytes()


def random_pixels(height: int, width: int, seed: int = 0) -> NDArray[np.uint8]:
    return np.random.default_rng(seed).integers(0, 256, (height, width, 3), dtype=np.uint8)


def write_deep_tiff(
    path: Path, codes: NDArray[np.uint16], orientation: int, profile: bytes
) -> Path:
    height, width, _ = codes.shape
    body = codes.astype("<u2").tobytes()
    padded = profile + b"\0" * (len(profile) % 2)
    count = 12
    bits_at = 8 + 2 + 12 * count + 4
    profile_at = bits_at + 6
    data_at = profile_at + len(padded)
    fields = [
        (256, SHORT, 1, width),
        (257, SHORT, 1, height),
        (258, SHORT, 3, bits_at),
        (259, SHORT, 1, 1),
        (262, SHORT, 1, 2),
        (273, LONG, 1, data_at),
        (274, SHORT, 1, orientation),
        (277, SHORT, 1, 3),
        (278, SHORT, 1, height),
        (279, LONG, 1, len(body)),
        (284, SHORT, 1, 1),
        (34675, UNDEFINED, len(profile), profile_at),
    ]
    entries = b"".join(struct.pack("<HHII", *field) for field in fields)
    ifd = struct.pack("<H", count) + entries + struct.pack("<I", 0)
    header = b"II*\0" + struct.pack("<I", 8)
    path.write_bytes(header + ifd + struct.pack("<3H", 16, 16, 16) + padded + body)
    return path


def round_trip_png(tmp_path: Path, profile: bytes) -> None:
    pixels = random_pixels(48, 64)
    path = tmp_path / "photo.png"
    Image.fromarray(pixels).save(path, "PNG", icc_profile=profile)
    original = read_original(path)
    assert original.linear_p3.dtype == np.float32
    assert original.linear_p3.shape == (48, 64, 3)
    assert original.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    source = original.source
    assert (source.format, source.bit_depth, source.profile) == ("png", 8, ProfileKind.MATRIX)
    assert (source.width, source.height, source.icc) == (64, 48, profile)
    encoded, written = to_encoded(original.linear_p3, source)
    assert written == profile
    assert encoded.dtype == np.float32
    back = quantize(encoded, source.bit_depth)
    assert back.dtype == np.uint8
    assert int(np.abs(back.astype(np.int16) - pixels.astype(np.int16)).max()) <= 1


def test_srgb_png_round_trip(tmp_path: Path) -> None:
    round_trip_png(tmp_path, srgb_icc())


def test_system_srgb_table_png_round_trip(tmp_path: Path) -> None:
    round_trip_png(tmp_path, system_profile("sRGB Profile.icc"))


def test_display_p3_png_round_trip(tmp_path: Path) -> None:
    round_trip_png(tmp_path, system_profile("Display P3.icc"))


def test_display_p3_red_stays_outside_srgb(tmp_path: Path) -> None:
    profile = system_profile("Display P3.icc")
    path = tmp_path / "red.png"
    Image.fromarray(np.full((4, 4, 3), (255, 0, 0), dtype=np.uint8)).save(path, icc_profile=profile)
    red = read_original(path).linear_p3[0, 0]
    assert np.allclose(red, [1.0, 0.0, 0.0], atol=1e-3)
    srgb = tmp_path / "srgb.png"
    Image.fromarray(np.full((4, 4, 3), (255, 0, 0), dtype=np.uint8)).save(srgb)
    assert np.allclose(read_original(srgb).linear_p3[0, 0], SRGB_TO_P3[:, 0], atol=1e-6)


def test_sixteen_bit_tiff_keeps_sixteen_bits(tmp_path: Path) -> None:
    codes = np.random.default_rng(1).integers(0, 65536, (48, 64, 3), dtype=np.uint16)
    path = tmp_path / "deep.tif"
    assert cv2.imwrite(str(path), np.ascontiguousarray(codes[..., ::-1]))
    original = read_original(path)
    source = original.source
    assert (source.format, source.bit_depth, source.profile) == ("tiff", 16, ProfileKind.MATRIX)
    assert source.icc is None
    encoded, written = to_encoded(original.linear_p3, source)
    assert written == srgb_icc()
    error = np.abs(encoded.astype(np.float64) - codes / 65535.0)
    assert float(error.max()) <= 1 / 65535
    back = quantize(encoded, source.bit_depth)
    assert back.dtype == np.uint16
    assert int(np.abs(back.astype(np.int32) - codes.astype(np.int32)).max()) <= 1


@pytest.mark.parametrize("orientation", range(1, 9))
def test_sixteen_bit_orientation_matches_pillow(tmp_path: Path, orientation: int) -> None:
    pixels = random_pixels(6, 10, seed=orientation)
    deep = write_deep_tiff(
        tmp_path / "deep.tif", pixels.astype(np.uint16) * 257, orientation, srgb_icc()
    )
    flat = tmp_path / "flat.png"
    exif = Image.Exif()
    exif[0x0112] = orientation
    Image.fromarray(pixels).save(flat, "PNG", exif=exif.tobytes(), icc_profile=srgb_icc())
    sixteen = read_original(deep)
    eight = read_original(flat)
    assert sixteen.source.bit_depth == 16
    assert sixteen.source.icc == srgb_icc()
    assert sixteen.source.profile is ProfileKind.MATRIX
    assert sixteen.linear_p3.shape == eight.linear_p3.shape
    assert (sixteen.source.width, sixteen.source.height) == (
        eight.source.width,
        eight.source.height,
    )
    assert float(np.abs(sixteen.linear_p3 - eight.linear_p3).max()) <= 1e-6


def test_jpeg_without_profile_is_srgb(tmp_path: Path) -> None:
    path = tmp_path / "plain.jpg"
    Image.fromarray(random_pixels(20, 30)).save(path, "JPEG", quality=95)
    original = read_original(path)
    source = original.source
    assert (source.format, source.icc, source.profile) == ("jpeg", None, ProfileKind.MATRIX)
    with Image.open(path) as image:
        decoded = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    assert float(np.abs(original.linear_p3 - srgb_to_linear_p3(decoded)).max()) <= 1e-6
    _, written = to_encoded(original.linear_p3, source)
    assert written == srgb_icc()


def test_cmyk_jpeg_with_profile_is_converted(tmp_path: Path) -> None:
    profile = system_profile("Generic CMYK Profile.icc")
    path = tmp_path / "print.jpg"
    Image.new("CMYK", (30, 20), (20, 160, 200, 10)).save(path, "JPEG", icc_profile=profile)
    original = read_original(path)
    source = original.source
    assert source.profile is ProfileKind.CONVERTED
    assert source.icc == profile
    encoded, written = to_encoded(original.linear_p3, source)
    assert written == srgb_icc()
    expected = to_uint8(load_image(path)).astype(np.int16)
    assert int(np.abs(quantize(encoded, 8).astype(np.int16) - expected).max()) <= 1


def test_cmyk_jpeg_without_profile_is_converted(tmp_path: Path) -> None:
    path = tmp_path / "print.jpg"
    Image.new("CMYK", (30, 20), (20, 160, 200, 10)).save(path, "JPEG")
    original = read_original(path)
    assert original.source.profile is ProfileKind.CONVERTED
    assert original.source.icc is None
    _, written = to_encoded(original.linear_p3, original.source)
    assert written == srgb_icc()


def test_orientation_six_is_upright(tmp_path: Path) -> None:
    path = tmp_path / "turned.jpg"
    exif = Image.Exif()
    exif[0x010F] = "Camera"
    exif[0x0112] = 6
    Image.fromarray(random_pixels(300, 400)).save(path, "JPEG", exif=exif.tobytes())
    original = read_original(path)
    assert original.linear_p3.shape == (400, 300, 3)
    assert (original.source.width, original.source.height) == (300, 400)
    assert original.source.exif is not None
    kept = Image.Exif()
    kept.load(original.source.exif)
    assert kept[0x010F] == "Camera"


def test_sixteen_bit_gray_png_is_scaled(tmp_path: Path) -> None:
    path = tmp_path / "gray16.png"
    Image.fromarray(np.full((10, 12), 32768, dtype=np.uint16)).save(path)
    original = read_original(path)
    expected = float(srgb_decode(np.array([128 / 255]))[0])
    assert original.source.profile is ProfileKind.MATRIX
    assert np.allclose(original.linear_p3, expected, atol=1e-3)


def test_refuses_huge_and_broken_images(tmp_path: Path) -> None:
    path = tmp_path / "wide.jpg"
    Image.fromarray(random_pixels(300, 4000)).save(path, "JPEG")
    with pytest.raises(ImageError, match="image is larger than 1 megapixels"):
        read_original(path, 1_000_000)
    assert read_original(path).linear_p3.shape == (300, 4000, 3)
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")
    with pytest.raises(ImageError, match=r"broken\.jpg is not a readable image"):
        read_original(broken)
    with pytest.raises(ImageError, match=r"missing\.jpg is not a readable image"):
        read_original(tmp_path / "missing.jpg")


def test_to_encoded_clips_out_of_gamut(tmp_path: Path) -> None:
    path = tmp_path / "srgb.png"
    Image.fromarray(random_pixels(4, 4)).save(path, icc_profile=srgb_icc())
    source = read_original(path).source
    pixels = np.array([[[1.0, 0.0, 0.0], [2.0, -0.5, 0.5]]], dtype=np.float32)
    encoded, _ = to_encoded(pixels, source)
    assert float(encoded.min()) >= 0.0
    assert float(encoded.max()) <= 1.0
    assert np.allclose(encoded[0, 0], [1.0, 0.0, 0.0])


def test_quantize_rounds_and_clips() -> None:
    values = np.array([0.0, 0.5, 1.0, 1.2, -0.1], dtype=np.float32)
    assert quantize(values, 8).tolist() == [0, 128, 255, 255, 0]
    assert quantize(values, 16).tolist() == [0, 32768, 65535, 65535, 0]
    with pytest.raises(ValueError, match="bit depth must be 8 or 16"):
        quantize(values, 12)


def test_sixteen_bit_tiff_with_lab_profile_is_converted(tmp_path: Path) -> None:
    create: Callable[[str], object] = vars(ImageCms)["createProfile"]
    wrap: Callable[[object], ImageCms.ImageCmsProfile] = vars(ImageCms)["ImageCmsProfile"]
    lab = wrap(create("LAB")).tobytes()
    codes = random_pixels(6, 10).astype(np.uint16) * 257
    original = read_original(write_deep_tiff(tmp_path / "lab.tif", codes, 1, lab))
    assert original.source.profile is ProfileKind.CONVERTED
    assert original.source.bit_depth == 16
    assert original.source.icc == lab
    _, written = to_encoded(original.linear_p3, original.source)
    assert written == srgb_icc()
