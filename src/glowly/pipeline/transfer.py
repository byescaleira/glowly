from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.models.rules import EngineRules
from glowly.pipeline.qc import ModelCheck, resize_mask
from glowly.vision.bilateral_grid import apply_grid, fit_grid
from glowly.vision.cdl import Cdl, fit_cdl
from glowly.vision.lut import Lut3D, apply_lut, fit_lut
from glowly.vision.oklab import (
    linear_p3_to_oklab,
    map_rows,
    oklab_to_linear_p3,
    srgb_to_linear_p3,
)
from glowly.vision.working import Original, from_encoded, to_encoded

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]


@dataclass(frozen=True)
class LutTransfer:
    final: Float
    lut: Lut3D
    cdl: Cdl


def model_size_original(original: Original, size: tuple[int, int]) -> Float:
    resized = cv2.resize(original.linear_p3, size, interpolation=cv2.INTER_AREA)
    return np.asarray(resized, dtype=np.float32)


def gain(intensity: float, rules: EngineRules) -> float:
    return min(intensity / rules.transfer.model_intensity, rules.transfer.max_gain)


def amplify(original_lab: Float, transformed_lab: Float, factor: float, rows: int) -> Float:
    result = np.empty(original_lab.shape, dtype=np.float32)
    for start in range(0, original_lab.shape[0], rows):
        band = slice(start, start + rows)
        base = original_lab[band]
        result[band] = base + np.float32(factor) * (transformed_lab[band] - base)
    return result


def _feathered(mask: Mask, size: tuple[int, int], feather: float) -> Float:
    width, height = size
    resized = cv2.resize(mask.astype(np.float32), size, interpolation=cv2.INTER_LINEAR)
    sigma = max(1.0, feather * max(width, height))
    blurred = cv2.GaussianBlur(resized, (0, 0), sigma)
    return np.clip(blurred, 0.0, 1.0).astype(np.float32)


def _apply_affine_rows(affine: NDArray[np.float64], lab: Float, rows: int) -> Float:
    matrix = affine[:, :3].T.astype(np.float32)
    offset = affine[:, 3].astype(np.float32)
    return map_rows(lab, lambda band: band @ matrix + offset, rows)


def transfer_faithful(
    original: Original,
    aligned_model: Float,
    check: ModelCheck,
    intensity: float,
    rules: EngineRules,
) -> Float:
    if intensity == 0.0:
        return original.linear_p3.copy()
    height, width = aligned_model.shape[:2]
    rows = rules.transfer.band_rows
    source_lab = linear_p3_to_oklab(model_size_original(original, (width, height)))
    target_lab = linear_p3_to_oklab(srgb_to_linear_p3(aligned_model))
    grid = fit_grid(source_lab, target_lab, check.valid, rules.transfer)
    full_lab = map_rows(original.linear_p3, linear_p3_to_oklab, rows)
    transformed = apply_grid(grid, full_lab, rows)
    if check.guarded.any():
        full_height, full_width = full_lab.shape[:2]
        weight = _feathered(check.guarded, (full_width, full_height), rules.transfer.guard_feather)[
            ..., None
        ]
        global_lab = _apply_affine_rows(grid.global_affine, full_lab, rows)
        transformed = (transformed * (1.0 - weight) + global_lab * weight).astype(np.float32)
    result = amplify(full_lab, transformed, gain(intensity, rules), rows)
    return map_rows(result, oklab_to_linear_p3, rows)


def fit_global(
    original: Original, aligned_model: Float, valid: Mask, rules: EngineRules
) -> tuple[Lut3D, Cdl]:
    height, width = aligned_model.shape[:2]
    source = original.source
    small_encoded, _ = to_encoded(model_size_original(original, (width, height)), source)
    target_encoded, _ = to_encoded(srgb_to_linear_p3(aligned_model), source)
    mask = valid if valid.shape == (height, width) else resize_mask(valid, (width, height))
    lut = fit_lut(small_encoded, target_encoded, mask, rules.lut)
    cdl = fit_cdl(small_encoded, target_encoded, mask, rules.lut)
    return lut, cdl


def transfer_lut(
    original: Original,
    aligned_model: Float,
    valid: Mask,
    intensity: float,
    rules: EngineRules,
) -> LutTransfer:
    lut, cdl = fit_global(original, aligned_model, valid, rules)
    if intensity == 0.0:
        return LutTransfer(original.linear_p3.copy(), lut, cdl)
    source = original.source
    rows = rules.transfer.band_rows
    full_encoded, _ = to_encoded(original.linear_p3, source)
    graded = from_encoded(map_rows(full_encoded, lambda band: apply_lut(lut, band), rows), source)
    full_lab = map_rows(original.linear_p3, linear_p3_to_oklab, rows)
    graded_lab = map_rows(graded, linear_p3_to_oklab, rows)
    result = amplify(full_lab, graded_lab, gain(intensity, rules), rows)
    return LutTransfer(map_rows(result, oklab_to_linear_p3, rows), lut, cdl)
