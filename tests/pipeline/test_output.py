import json
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from functools import cache
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image, ImageCms

from glowly.catalog.loader import load_catalog
from glowly.catalog.rules import load_rules
from glowly.models.enums import Mode
from glowly.models.look import Look
from glowly.pipeline.edit import EditOutcome, EditRequest, Services, edit_photo
from glowly.pipeline.metadata import AI_EDITED, Versions
from glowly.pipeline.output import SIPS, OutputPlan, write_outcome
from glowly.vision.image import save_png, srgb_icc
from tests.pipeline.fakes import FakeSegmenter, scene_detector
from tests.vision.synthetic import Scene, portrait_scene
from tests.vision.test_working import write_deep_tiff

DATA = Path(__file__).resolve().parents[2] / "data"
P3 = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
NOW = datetime(2026, 12, 2, 10, 30)
VERSIONS = Versions("0.3.0", "0.3.0")
MAC = sys.platform == "darwin" and SIPS.is_file()


@cache
def scene() -> Scene:
    return portrait_scene(480, 360)


@cache
def umbrella() -> Look:
    catalog, _ = load_catalog(DATA)
    assert catalog is not None
    found = catalog.by_codename("umbrella")
    assert found is not None
    return found


def codes() -> np.ndarray:
    return (scene().image * 255.0 + 0.5).astype(np.uint8)


def write_jpeg(path: Path, orientation: int = 6) -> Path:
    if not P3.is_file():
        pytest.skip("the system Display P3 profile is not available")
    exif = Image.Exif()
    exif[0x0110] = "ProbeCam"
    exif[0x0112] = orientation
    Image.fromarray(codes()).save(
        path, "JPEG", quality=95, icc_profile=P3.read_bytes(), exif=exif.tobytes()
    )
    return path


def outcome(photo: Path, tmp_path: Path, mode: Mode = Mode.PARAMETRIC) -> EditOutcome:
    rules, _ = load_rules(DATA)
    assert rules is not None
    services = Services(
        rules, None, None, scene_detector(scene()), FakeSegmenter(scene()), tmp_path / "work"
    )
    return edit_photo(EditRequest(photo, umbrella(), Mode.PARAMETRIC, 0.7, 3), services)


def plan(base: Path, platform: str = sys.platform, default: Path | None = None) -> OutputPlan:
    return OutputPlan(base, default or base / "default", NOW, VERSIONS, platform)


def profile_name(icc: bytes) -> str:
    return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(icc))).strip()


def test_a_jpeg_keeps_its_profile_and_exif_and_gets_the_glowly_xmp(tmp_path: Path) -> None:
    photo = write_jpeg(tmp_path / "foto.jpg")
    before = photo.read_bytes()
    files, warnings = write_outcome(outcome(photo, tmp_path), plan(tmp_path / "out"))
    assert warnings == ()
    assert files.folder == tmp_path / "out" / "2026-12-02"
    assert files.image == files.folder / "foto-glowly-umbrella.jpg"
    assert files.image is not None
    with Image.open(files.image) as image:
        assert image.format == "JPEG"
        assert image.size == (360, 480)
        assert profile_name(image.info["icc_profile"]) == "Display P3"
        exif = image.getexif()
        assert exif[0x0110] == "ProbeCam"
        assert exif[0x0112] == 1
        assert "look umbrella, mode parametric" in exif[0x0131]
        xmp = image.info["xmp"].decode("utf-8")
    assert 'glowly:Look="umbrella"' in xmp
    assert 'glowly:Mode="parametric"' in xmp
    assert "DigitalSourceType" not in xmp
    for side in (files.report, files.cube, files.cdl, files.compare):
        assert side is not None
        assert side.is_file()
    assert files.compare is not None
    with Image.open(files.compare) as compare:
        assert max(compare.size) <= 2048
    assert photo.read_bytes() == before


def test_an_ai_mode_marks_the_xmp_and_keeps_the_model_output(tmp_path: Path) -> None:
    photo = write_jpeg(tmp_path / "foto.jpg")
    model = tmp_path / "model.jpg"
    model.write_bytes(b"raw model output")
    edited = replace(outcome(photo, tmp_path), delivered=Mode.FAITHFUL, model_output=model)
    files, _ = write_outcome(edited, plan(tmp_path / "out"))
    assert files.image is not None
    with Image.open(files.image) as image:
        assert f'Iptc4xmpExt:DigitalSourceType="{AI_EDITED}"' in image.info["xmp"].decode()
    assert files.model == files.folder / "foto-glowly-umbrella-model.jpg"
    assert files.model is not None
    assert files.model.read_bytes() == b"raw model output"


@pytest.mark.skipif(not MAC, reason="HEIC is written by sips on macOS")
def test_a_heic_comes_back_as_heic_on_macos(tmp_path: Path) -> None:
    jpeg = write_jpeg(tmp_path / "source.jpg", orientation=1)
    heic = tmp_path / "foto.heic"
    subprocess.run([str(SIPS), "-s", "format", "heic", str(jpeg), "--out", str(heic)], check=True)
    files, warnings = write_outcome(outcome(heic, tmp_path), plan(tmp_path / "out"))
    assert warnings == ()
    assert files.image is not None
    assert files.image.suffix == ".heic"
    with Image.open(files.image) as image:
        assert image.format == "HEIF"
        assert profile_name(image.info["icc_profile"]) == "Display P3"
        exif = image.getexif()
    assert exif[0x0110] == "ProbeCam"
    assert "look umbrella" in exif[0x0131]


def test_a_heic_becomes_jpeg_without_sips(tmp_path: Path) -> None:
    jpeg = write_jpeg(tmp_path / "foto.jpg", orientation=1)
    edited = outcome(jpeg, tmp_path)
    source = replace(edited.original.source, format="HEIF")
    edited = replace(edited, original=replace(edited.original, source=source))
    files, warnings = write_outcome(edited, plan(tmp_path / "out", platform="linux"))
    assert files.image is not None
    assert files.image.suffix == ".jpg"
    assert warnings == ("HEIC written as JPEG on this system",)


def test_a_sixteen_bit_tiff_stays_sixteen_bit(tmp_path: Path) -> None:
    photo = tmp_path / "foto.tif"
    deep = (scene().image * 65535.0 + 0.5).astype(np.uint16)
    cv2.imwrite(str(photo), np.ascontiguousarray(deep[..., ::-1]))
    files, warnings = write_outcome(outcome(photo, tmp_path), plan(tmp_path / "out"))
    assert files.image is not None
    assert files.image.suffix == ".tif"
    written = cv2.imread(str(files.image), cv2.IMREAD_UNCHANGED)
    assert written is not None
    assert written.dtype == np.uint16
    assert "EXIF and XMP are not copied into 16-bit TIFF yet" in warnings


def test_names_never_collide_and_the_report_has_no_paths(tmp_path: Path) -> None:
    photo = tmp_path / "foto.png"
    save_png(scene().image, photo)
    edited = outcome(photo, tmp_path)
    names = [write_outcome(edited, plan(tmp_path / "out"))[0].image for _ in range(3)]
    assert [path.name if path else None for path in names] == [
        "foto-glowly-umbrella.jpg",
        "foto-glowly-umbrella-2.jpg",
        "foto-glowly-umbrella-3.jpg",
    ]
    report = (tmp_path / "out" / "2026-12-02" / "foto-glowly-umbrella.report.json").read_text()
    payload = json.loads(report)
    assert payload["status"] == "delivered"
    assert payload["mode"] == {"requested": "parametric", "delivered": "parametric"}
    assert str(tmp_path) not in report
    assert payload["files"]["image"] == "foto-glowly-umbrella.jpg"


def test_an_unwritable_folder_falls_back_to_the_default(tmp_path: Path) -> None:
    photo = tmp_path / "foto.png"
    save_png(scene().image, photo)
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        chosen = plan(locked, default=tmp_path / "default")
        files, warnings = write_outcome(outcome(photo, tmp_path), chosen)
    finally:
        locked.chmod(0o700)
    assert files.folder == tmp_path / "default" / "2026-12-02"
    assert warnings == ("could not write to locked; saved to the default folder",)
    report = files.report.read_text(encoding="utf-8")
    assert str(tmp_path) not in report


def test_a_failed_identity_check_writes_only_the_report(tmp_path: Path) -> None:
    photo = tmp_path / "foto.png"
    save_png(scene().image, photo)
    failed = replace(outcome(photo, tmp_path), final=None, delivered=None)
    files, _ = write_outcome(failed, plan(tmp_path / "out"))
    assert files.image is None
    assert files.cube is None
    payload = json.loads(files.report.read_text())
    assert payload["status"] == "structure_failed"
    assert sorted(path.name for path in files.folder.iterdir()) == [files.report.name]


def test_a_sixteen_bit_tiff_with_orientation_six_comes_out_upright(tmp_path: Path) -> None:
    deep = (scene().image * 65535.0 + 0.5).astype(np.uint16)
    photo = write_deep_tiff(tmp_path / "foto.tif", deep, 6, srgb_icc())
    files, _ = write_outcome(outcome(photo, tmp_path), plan(tmp_path / "out"))
    assert files.image is not None
    written = cv2.imread(str(files.image), cv2.IMREAD_UNCHANGED)
    assert written is not None
    assert written.shape[:2] == (480, 360)
