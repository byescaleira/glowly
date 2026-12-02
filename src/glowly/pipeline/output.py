import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image

from glowly.pipeline.edit import EditOutcome
from glowly.pipeline.metadata import Versions, glowly_xmp, software, upright_exif
from glowly.pipeline.qc import resize_to
from glowly.pipeline.report import build_report
from glowly.vision.cdl import write_cdl
from glowly.vision.image import srgb_icc
from glowly.vision.lut import write_cube
from glowly.vision.oklab import linear_p3_to_srgb
from glowly.vision.working import ProfileKind, Source, quantize, to_encoded

Float = NDArray[np.float32]

SIPS = Path("/usr/bin/sips")
SIPS_TIMEOUT = 60
HEIC_QUALITY = "90"
JPEG_QUALITY = 95
INTERMEDIATE_QUALITY = 100
COMPARE_LONG_SIDE = 2048
XMP_TAG = 700
HEIC_FORMATS = frozenset({"heif", "heic"})
TIFF_FORMAT = "tiff"
DARWIN = "darwin"
HEIC_AS_JPEG = "HEIC written as JPEG on this system"
TIFF_METADATA = "EXIF and XMP are not copied into 16-bit TIFF yet"
SIXTEEN = 16


@dataclass(frozen=True)
class OutputFiles:
    folder: Path
    image: Path | None
    report: Path
    cube: Path | None
    cdl: Path | None
    compare: Path | None
    model: Path | None


@dataclass(frozen=True)
class OutputPlan:
    folder: Path
    default_folder: Path
    now: datetime
    versions: Versions
    platform: str = sys.platform
    sips: Path = SIPS


def _writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def _taken(names: set[str], stem: str) -> bool:
    return any(name.startswith((f"{stem}.", f"{stem}-")) for name in names)


def _unique_stem(folder: Path, stem: str) -> str:
    names = {path.name for path in folder.iterdir()}
    candidate, index = stem, 1
    while _taken(names, candidate):
        index += 1
        candidate = f"{stem}-{index}"
    return candidate


def _run_sips(plan: OutputPlan, arguments: list[str]) -> bool:
    try:
        completed = subprocess.run(
            [str(plan.sips), *arguments],
            capture_output=True,
            timeout=SIPS_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


def _has_sips(plan: OutputPlan) -> bool:
    return plan.platform == DARWIN and plan.sips.is_file()


def _jpeg(
    codes: NDArray[np.uint8], path: Path, metadata: tuple[bytes, bytes, bytes], quality: int
) -> None:
    icc, exif, xmp = metadata
    image = Image.fromarray(codes, "RGB")
    options: dict[str, object] = {
        "quality": quality,
        "subsampling": 0,
        "icc_profile": icc,
        "exif": exif,
    }
    image.save(path, "JPEG", xmp=xmp, **options)


def _write_heic(
    codes: NDArray[np.uint8],
    target: Path,
    metadata: tuple[bytes, bytes, bytes],
    plan: OutputPlan,
) -> bool:
    with tempfile.TemporaryDirectory(prefix="glowly-heic-") as temporary:
        intermediate = Path(temporary) / "intermediate.jpg"
        _jpeg(codes, intermediate, metadata, INTERMEDIATE_QUALITY)
        arguments = ["-s", "format", "heic", "-s", "formatOptions", HEIC_QUALITY]
        return _run_sips(plan, [*arguments, str(intermediate), "--out", str(target)])


def _write_tiff16(encoded: Float, icc: bytes, target: Path, plan: OutputPlan) -> None:
    codes = quantize(encoded, SIXTEEN)
    with tempfile.TemporaryDirectory(prefix="glowly-tiff-") as temporary:
        plain = Path(temporary) / "plain.tif"
        cv2.imwrite(str(plain), np.ascontiguousarray(codes[..., ::-1]))
        profile = Path(temporary) / "profile.icc"
        profile.write_bytes(icc)
        embedded = _run_sips(
            plan, ["--embedProfile", str(profile), str(plain), "--out", str(target)]
        )
        if not embedded:
            shutil.copyfile(plain, target)


def _srgb_source(source: Source) -> Source:
    return Source(source.format, source.bit_depth, None, ProfileKind.CONVERTED, source.exif, 0, 0)


def _write_image(
    outcome: EditOutcome, final: Float, folder: Path, stem: str, plan: OutputPlan
) -> tuple[Path, list[str]]:
    source = outcome.original.source
    request = outcome.request
    warnings: list[str] = []
    mode = outcome.delivered or request.mode
    xmp = glowly_xmp(request.look.codename, mode, request.intensity, plan.versions)
    tool = software(request.look.codename, mode, request.intensity, plan.versions)
    exif = upright_exif(source.exif, tool)
    fmt = source.format.lower()
    if fmt == TIFF_FORMAT and source.bit_depth == SIXTEEN:
        target = folder / f"{stem}.tif"
        chosen = source if _has_sips(plan) else _srgb_source(source)
        encoded, icc = to_encoded(final, chosen)
        if _has_sips(plan):
            _write_tiff16(encoded, icc, target, plan)
        else:
            cv2.imwrite(str(target), np.ascontiguousarray(quantize(encoded, SIXTEEN)[..., ::-1]))
        warnings.append(TIFF_METADATA)
        return target, warnings
    encoded, icc = to_encoded(final, source)
    codes = np.asarray(quantize(encoded, 8), dtype=np.uint8)
    metadata = (icc, exif, xmp)
    if fmt in HEIC_FORMATS:
        target = folder / f"{stem}.heic"
        if _has_sips(plan) and _write_heic(codes, target, metadata, plan):
            return target, warnings
        warnings.append(HEIC_AS_JPEG)
    if fmt == TIFF_FORMAT:
        target = folder / f"{stem}.tif"
        options: dict[str, object] = {"icc_profile": icc, "tiffinfo": {XMP_TAG: xmp}, "exif": exif}
        Image.fromarray(codes, "RGB").save(target, "TIFF", **options)
        return target, warnings
    target = folder / f"{stem}.jpg"
    _jpeg(codes, target, metadata, JPEG_QUALITY)
    return target, warnings


def _compare(original: Float, final: Float, target: Path) -> None:
    height, width = original.shape[:2]
    factor = min(1.0, COMPARE_LONG_SIDE / max(2 * width, height))
    size = (max(1, round(width * factor)), max(1, round(height * factor)))
    left = linear_p3_to_srgb(resize_to(original, size))
    right = linear_p3_to_srgb(resize_to(final, size))
    pair = np.concatenate([left, right], axis=1)
    codes = np.clip(pair * 255.0 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(codes, "RGB").save(target, "JPEG", quality=90, icc_profile=srgb_icc())


def _folder(plan: OutputPlan) -> tuple[Path, list[str]]:
    day = plan.now.date().isoformat()
    folder = plan.folder / day
    if _writable(folder):
        return folder, []
    fallback = plan.default_folder / day
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback, [f"could not write to {plan.folder.name}; saved to the default folder"]


def write_outcome(outcome: EditOutcome, plan: OutputPlan) -> tuple[OutputFiles, tuple[str, ...]]:
    folder, warnings = _folder(plan)
    request = outcome.request
    stem = _unique_stem(folder, f"{request.photo.stem}-glowly-{request.look.codename}")
    image = cube = cdl = compare = model = None
    if outcome.final is not None:
        image, image_warnings = _write_image(outcome, outcome.final, folder, stem, plan)
        warnings.extend(image_warnings)
        cube = folder / f"{stem}.cube"
        write_cube(outcome.lut, cube, f"glowly {request.look.codename}")
        cdl = folder / f"{stem}.cdl"
        write_cdl(outcome.cdl, cdl, f"glowly-{request.look.codename}")
        compare = folder / f"{stem}-compare.jpg"
        _compare(outcome.original.linear_p3, outcome.final, compare)
        if outcome.model_output is not None and outcome.model_output.is_file():
            model = folder / f"{stem}-model{outcome.model_output.suffix.lower()}"
            shutil.copyfile(outcome.model_output, model)
    report = folder / f"{stem}.report.json"
    names = {
        "image": image.name if image else None,
        "cube": cube.name if cube else None,
        "cdl": cdl.name if cdl else None,
        "compare": compare.name if compare else None,
        "model": model.name if model else None,
    }
    payload = build_report(outcome, names, tuple(warnings), plan.versions, plan.now)
    report.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    files = OutputFiles(folder, image, report, cube, cdl, compare, model)
    return files, tuple(warnings)
