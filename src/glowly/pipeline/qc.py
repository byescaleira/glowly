from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.models.enums import Region
from glowly.models.rules import FrameThresholds, ModelThresholds, RegionThresholds
from glowly.vision.align import Alignment, align, warp
from glowly.vision.color import srgb_to_lab
from glowly.vision.faces import Face, FaceMetrics, compare_faces
from glowly.vision.metrics import structure_map
from glowly.vision.oklab import (
    linear_p3_to_oklab,
    linear_p3_to_srgb,
    oklab_to_linear_p3,
    srgb_to_linear_p3,
)
from glowly.vision.segmentation import Regions, RegionSegmenter

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]
AFFINE_SAMPLES = 16
AFFINE_RANK = 4
HALF = 0.5


class Failure(StrEnum):
    FRAME = "frame"
    LOW_VALID = "low_valid"
    FACE = "face"
    HAIR = "hair"
    CLOTHES = "clothes"
    BODY = "body"
    OBJECTS = "objects"


GLOBAL_FAILURES = frozenset({Failure.FRAME, Failure.LOW_VALID})
REGION_FAILURES = {
    Region.FACE: Failure.FACE,
    Region.HAIR: Failure.HAIR,
    Region.CLOTHES: Failure.CLOTHES,
    Region.BODY: Failure.BODY,
}


@dataclass(frozen=True)
class RegionResult:
    region: Region
    iou: float | None
    ssim: float | None
    delta_e_extra: float | None
    passed: bool
    guarded: bool


@dataclass(frozen=True)
class ModelCheck:
    alignment: Alignment
    frame_ok: bool
    composition_ssim: float | None
    blobs: int
    faces: FaceMetrics | None
    regions: tuple[RegionResult, ...]
    valid: Mask
    guarded: Mask
    valid_share: float
    failures: tuple[Failure, ...]

    @property
    def global_failure(self) -> bool:
        return any(failure in GLOBAL_FAILURES for failure in self.failures)

    @property
    def regional_failures(self) -> tuple[Failure, ...]:
        return tuple(failure for failure in self.failures if failure not in GLOBAL_FAILURES)


class FaceFinder(Protocol):
    def detect(self, image: Float) -> list[Face]: ...


def frame_passes(alignment: Alignment, frame: FrameThresholds) -> bool:
    return (
        alignment.converged
        and alignment.translation_pct <= frame.max_translation_pct
        and frame.min_scale <= alignment.scale <= frame.max_scale
        and abs(alignment.rotation_deg) <= frame.max_rotation_deg
    )


def resize_to(image: Float, size: tuple[int, int]) -> Float:
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def resize_mask(mask: Mask, size: tuple[int, int]) -> Mask:
    resized = cv2.resize(mask.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    return np.asarray(resized > HALF)


def _soften(image: Float, sigma: float) -> Float:
    if sigma <= 0.0:
        return image
    return cv2.GaussianBlur(image, (0, 0), sigma).astype(np.float32)


def coarse_size(width: int, height: int, long_side: int) -> tuple[int, int]:
    factor = min(1.0, long_side / max(width, height))
    return max(8, round(width * factor)), max(8, round(height * factor))


def srgb_to_oklab(image: Float) -> Float:
    return linear_p3_to_oklab(srgb_to_linear_p3(image))


def fit_affine(source: Float, target: Float, mask: Mask) -> Double | None:
    samples = source[mask].astype(np.float64)
    if samples.shape[0] < AFFINE_SAMPLES:
        return None
    design = np.concatenate([samples, np.ones((samples.shape[0], 1))], axis=1)
    if np.linalg.matrix_rank(design) < AFFINE_RANK:
        return None
    solution, *_ = np.linalg.lstsq(design, target[mask].astype(np.float64), rcond=None)
    return solution.T


def apply_affine(affine: Double, lab: Float) -> Float:
    result = lab.astype(np.float64) @ affine[:, :3].T + affine[:, 3]
    return result.astype(np.float32)


def _iou(first: Mask, second: Mask) -> float | None:
    union = int(np.count_nonzero(first | second))
    if union == 0:
        return None
    return int(np.count_nonzero(first & second)) / union


def _blobs(ssim_map: Float, coverage: Mask, threshold: float, area: float) -> tuple[Mask, int]:
    changed = ((ssim_map < threshold) & coverage).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(changed, connectivity=8)
    limit = area * changed.size
    blob = np.zeros(changed.shape, dtype=np.bool_)
    found = 0
    for index in range(1, count):
        if stats[index, cv2.CC_STAT_AREA] > limit:
            blob |= labels == index
            found += 1
    return blob, found


def _face_mask(face: Face, size: tuple[int, int], dilate: float) -> Mask:
    width, height = size
    hull = cv2.convexHull(face.landmarks.astype(np.float32)).astype(np.int32)
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(mask, hull, 1)
    radius = max(1, round(dilate * face.interocular))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    return np.asarray(cv2.dilate(mask, kernel) > 0)


def _face_box(face: Face, size: tuple[int, int]) -> Mask:
    width, height = size
    low = np.floor(face.landmarks.min(axis=0)).astype(int)
    high = np.ceil(face.landmarks.max(axis=0)).astype(int)
    mask = np.zeros((height, width), dtype=np.bool_)
    mask[max(0, low[1]) : min(height, high[1] + 1), max(0, low[0]) : min(width, high[0] + 1)] = True
    return mask


@dataclass(frozen=True)
class _FaceCheck:
    metrics: FaceMetrics | None
    removed: Mask
    failed: bool


def _check_faces(
    original: Float,
    aligned: Float,
    detector: FaceFinder,
    ssim_map: Float,
    rules: ModelThresholds,
) -> _FaceCheck:
    height, width = original.shape[:2]
    size = (width, height)
    before, after = detector.detect(original), detector.detect(aligned)
    removed = np.zeros((height, width), dtype=np.bool_)
    failed = False
    remaining = list(after)
    full_ssim = cv2.resize(ssim_map, size, interpolation=cv2.INTER_LINEAR)
    for face in before:
        closest = min(
            remaining,
            key=lambda item: float(np.linalg.norm(item.center - face.center)),
            default=None,
        )
        bad = closest is None
        if closest is not None:
            remaining.remove(closest)
            pair = compare_faces([face], [closest])
            box = _face_box(face, size)
            structure = float(full_ssim[box].mean()) if box.any() else 1.0
            bad = (
                (pair.nme or 0.0) > rules.face_nme
                or (pair.blendshape_max or 0.0) > rules.face_blendshape
                or structure < rules.face_ssim
            )
        if bad:
            removed |= _face_mask(face, size, rules.face_dilate)
            failed = True
    metrics = compare_faces(before, after) if before else None
    return _FaceCheck(metrics, removed, failed)


def _region_masks(regions: Regions) -> dict[Region, Mask]:
    return {Region.HAIR: regions.hair, Region.CLOTHES: regions.clothes, Region.BODY: regions.body}


def _thresholds(rules: ModelThresholds) -> dict[Region, RegionThresholds]:
    return {Region.HAIR: rules.hair, Region.CLOTHES: rules.clothes, Region.BODY: rules.body}


def hue_difference(predicted_lab: Float, aligned: Float, mask: Mask) -> float | None:
    if not mask.any():
        return None
    predicted = srgb_to_lab(linear_p3_to_srgb(oklab_to_linear_p3(predicted_lab[mask])))
    measured = srgb_to_lab(aligned[mask])
    chroma = np.sqrt(
        np.hypot(predicted[:, 1], predicted[:, 2]) * np.hypot(measured[:, 1], measured[:, 2])
    )
    angle = np.arctan2(measured[:, 2], measured[:, 1]) - np.arctan2(
        predicted[:, 2], predicted[:, 1]
    )
    angle = (angle + np.pi) % (2 * np.pi) - np.pi
    return float(np.abs(2 * chroma * np.sin(angle / 2)).mean())


@dataclass(frozen=True)
class _RegionCheck:
    results: tuple[RegionResult, ...]
    removed: Mask
    guarded: Mask
    failures: tuple[Failure, ...]


def _check_regions(
    images: tuple[Float, Float],
    segmenter: RegionSegmenter,
    ssim_map: Float,
    valid: Mask,
    rules: ModelThresholds,
) -> _RegionCheck:
    original, aligned = images
    height, width = original.shape[:2]
    before = _region_masks(segmenter.segment(original))
    after = _region_masks(segmenter.segment(aligned))
    full_ssim = cv2.resize(ssim_map, (width, height), interpolation=cv2.INTER_LINEAR)
    source, target = srgb_to_oklab(original), srgb_to_oklab(aligned)
    outside = valid & ~(before[Region.HAIR] | before[Region.CLOTHES])
    affine = fit_affine(source, target, outside)
    if affine is None:
        affine = fit_affine(source, target, valid)
    predicted = apply_affine(affine, source) if affine is not None else None
    removed = np.zeros((height, width), dtype=np.bool_)
    guarded = np.zeros((height, width), dtype=np.bool_)
    results: list[RegionResult] = []
    failures: list[Failure] = []
    for region, limits in _thresholds(rules).items():
        mask_before, mask_after = before[region], after[region]
        iou = _iou(mask_before, mask_after)
        inside = mask_before & valid
        ssim = float(full_ssim[inside].mean()) if inside.any() else None
        extra = None
        if predicted is not None and limits.max_delta_e_extra is not None:
            extra = hue_difference(predicted, aligned, inside)
        shape_ok = (iou is None or iou >= limits.min_iou) and (
            limits.min_ssim is None or ssim is None or ssim >= limits.min_ssim
        )
        color_ok = (
            extra is None or limits.max_delta_e_extra is None or extra <= limits.max_delta_e_extra
        )
        if not shape_ok:
            removed |= mask_before ^ mask_after if region is Region.BODY else mask_before
        if not color_ok:
            removed |= mask_before
            guarded |= mask_before
        if not (shape_ok and color_ok):
            failures.append(REGION_FAILURES[region])
        results.append(RegionResult(region, iou, ssim, extra, shape_ok and color_ok, not color_ok))
    return _RegionCheck(tuple(results), removed, guarded, tuple(failures))


def _frame_failure(alignment: Alignment, aligned: Float) -> ModelCheck:
    height, width = aligned.shape[:2]
    empty = np.zeros((height, width), dtype=np.bool_)
    return ModelCheck(
        alignment=alignment,
        frame_ok=False,
        composition_ssim=None,
        blobs=0,
        faces=None,
        regions=(),
        valid=empty,
        guarded=empty,
        valid_share=0.0,
        failures=(Failure.FRAME,),
    )


def check_model_output(
    original: Float,
    model_output: Float,
    detector: FaceFinder,
    segmenter: RegionSegmenter,
    rules: ModelThresholds,
) -> tuple[ModelCheck, Float]:
    height, width = original.shape[:2]
    size = (width, height)
    alignment, matrix = align(original, model_output)
    aligned, coverage = warp(model_output, matrix, size)
    if not frame_passes(alignment, rules.frame):
        return _frame_failure(alignment, aligned), aligned
    small = coarse_size(width, height, rules.coarse_long_side)
    ssim_map = structure_map(
        _soften(resize_to(original, small), rules.coarse_blur),
        _soften(resize_to(aligned, small), rules.coarse_blur),
        rules.coarse_floor,
    )
    coverage_small = resize_mask(coverage, small)
    composition = float(ssim_map[coverage_small].mean()) if coverage_small.any() else 0.0
    blob_small, blobs = _blobs(ssim_map, coverage_small, rules.blob_ssim, rules.blob_area)
    blob = resize_mask(blob_small, size)
    faces = _check_faces(original, aligned, detector, ssim_map, rules)
    valid = coverage & ~blob & ~faces.removed
    regions = _check_regions((original, aligned), segmenter, ssim_map, valid, rules)
    valid &= ~regions.removed
    share = float(valid.mean())
    failures: list[Failure] = []
    if blobs:
        failures.append(Failure.OBJECTS)
    if faces.failed:
        failures.append(Failure.FACE)
    failures.extend(regions.failures)
    if composition < rules.composition_ssim or share < rules.min_valid_share:
        failures.append(Failure.LOW_VALID)
    check = ModelCheck(
        alignment=alignment,
        frame_ok=True,
        composition_ssim=composition,
        blobs=blobs,
        faces=faces.metrics,
        regions=regions.results,
        valid=valid,
        guarded=regions.guarded,
        valid_share=share,
        failures=tuple(sorted(set(failures), key=list(Failure).index)),
    )
    return check, aligned
