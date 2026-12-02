import math
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

Float = NDArray[np.float32]
Matrix = NDArray[np.float32]
Mask = NDArray[np.bool_]

MAX_ALIGN_SIDE = 1024
PYRAMID_LEVELS = 3
ITERATIONS = 200
EPSILON = 1e-6
MIN_CORRELATION = 0.5
MAX_TRANSLATION_PCT = 1.0
MIN_SCALE = 0.98
MAX_SCALE = 1.02
MAX_ROTATION_DEG = 1.0
FULL_COVERAGE = 0.999
LUMA = np.array([0.299, 0.587, 0.114], dtype=np.float32)


@dataclass(frozen=True)
class Alignment:
    converged: bool
    correlation: float
    tx: float
    ty: float
    scale: float
    rotation_deg: float
    translation_pct: float


FAILED = Alignment(False, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def features(image: Float) -> Float:
    gray = (image @ LUMA).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    magnitude = cv2.magnitude(gx, gy)
    local = cv2.GaussianBlur(magnitude, (0, 0), 8.0)
    return (magnitude / (local + 0.01)).astype(np.float32)


def _resize(image: Float, size: tuple[int, int]) -> Float:
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def _describe(matrix: Matrix, width: int, height: int, correlation: float) -> Alignment:
    linear = matrix[:, :2].astype(np.float64)
    scale = float((np.linalg.norm(linear[:, 0]) + np.linalg.norm(linear[:, 1])) / 2)
    rotation = math.degrees(math.atan2(float(linear[1, 0]), float(linear[0, 0])))
    center = np.array([width / 2, height / 2])
    moved = linear @ center + matrix[:, 2].astype(np.float64)
    dx, dy = (float(value) for value in moved - center)
    translation = max(abs(dx) / width, abs(dy) / height) * 100
    return Alignment(True, correlation, dx, dy, scale, rotation, translation)


def align(reference: Float, moving: Float) -> tuple[Alignment, Matrix]:
    height, width = reference.shape[:2]
    identity = np.eye(2, 3, dtype=np.float32)
    factor = min(1.0, MAX_ALIGN_SIDE / max(width, height))
    small = (max(1, round(width * factor)), max(1, round(height * factor)))
    template = features(_resize(reference, small))
    target = features(_resize(_resize(moving, (width, height)), small))
    matrix = identity.copy()
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, ITERATIONS, EPSILON)
    correlation = 0.0
    for level in reversed(range(PYRAMID_LEVELS)):
        scale = 2**level
        size = (max(8, small[0] // scale), max(8, small[1] // scale))
        if level < PYRAMID_LEVELS - 1:
            matrix[:, 2] *= 2
        try:
            correlation, found = cv2.findTransformECC(
                _resize(template, size),
                _resize(target, size),
                matrix,
                cv2.MOTION_AFFINE,
                criteria,
                None,
            )
        except cv2.error:
            return FAILED, identity
        matrix = np.asarray(found, dtype=np.float32)
    full = matrix.copy()
    full[:, 2] /= factor
    if not math.isfinite(correlation) or correlation < MIN_CORRELATION:
        return FAILED, identity
    return _describe(full, width, height, float(correlation)), full


def warp(moving: Float, matrix: Matrix, size: tuple[int, int]) -> tuple[Float, Mask]:
    resized = _resize(moving, size)
    flags = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    aligned = cv2.warpAffine(resized, matrix, size, flags=flags, borderValue=(0, 0, 0))
    ones = np.ones((size[1], size[0]), dtype=np.float32)
    coverage = cv2.warpAffine(ones, matrix, size, flags=flags, borderValue=0)
    return aligned.astype(np.float32), coverage > FULL_COVERAGE


def frame_ok(alignment: Alignment) -> bool:
    return (
        alignment.converged
        and alignment.translation_pct <= MAX_TRANSLATION_PCT
        and MIN_SCALE <= alignment.scale <= MAX_SCALE
        and abs(alignment.rotation_deg) <= MAX_ROTATION_DEG
    )
