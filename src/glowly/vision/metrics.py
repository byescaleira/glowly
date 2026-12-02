from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.vision.align import LUMA, Alignment, align, features, frame_ok, warp
from glowly.vision.color import mean_delta_e
from glowly.vision.faces import FaceDetector, FaceMetrics, compare_faces

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]

SSIM_SIGMA = 1.5
SSIM_WINDOW = 11
SSIM_K1 = 0.01
SSIM_K2 = 0.03
ROBUST_PERCENTILE = 99


@dataclass(frozen=True)
class TaskMetrics:
    out_width: int
    out_height: int
    aspect_delta_pct: float
    alignment: Alignment
    frame_ok: bool
    delta_e: float | None
    ssim_gradient: float | None
    face: FaceMetrics | None

    @property
    def out_long_side(self) -> int:
        return max(self.out_width, self.out_height)


def _blur(image: Float) -> Float:
    window = (SSIM_WINDOW, SSIM_WINDOW)
    return cv2.GaussianBlur(image, window, SSIM_SIGMA).astype(np.float32)


def gradient_ssim_map(a: Float, b: Float) -> Float:
    first, second = features(a), features(b)
    scale = float(np.percentile(np.concatenate([first.ravel(), second.ravel()]), ROBUST_PERCENTILE))
    scale = scale or 1.0
    x = np.clip(first / scale, 0.0, 1.0).astype(np.float32)
    y = np.clip(second / scale, 0.0, 1.0).astype(np.float32)
    mu_x, mu_y = _blur(x), _blur(y)
    var_x = _blur(x * x) - mu_x * mu_x
    var_y = _blur(y * y) - mu_y * mu_y
    cov = _blur(x * y) - mu_x * mu_y
    c1, c2 = SSIM_K1**2, SSIM_K2**2
    ssim_map = ((2 * mu_x * mu_y + c1) * (2 * cov + c2)) / (
        (mu_x * mu_x + mu_y * mu_y + c1) * (var_x + var_y + c2)
    )
    return ssim_map.astype(np.float32)


def structure_map(a: Float, b: Float, floor: float) -> Float:
    x = (a @ LUMA).astype(np.float32)
    y = (b @ LUMA).astype(np.float32)
    mu_x, mu_y = _blur(x), _blur(y)
    var_x = np.maximum(_blur(x * x) - mu_x * mu_x, 0.0)
    var_y = np.maximum(_blur(y * y) - mu_y * mu_y, 0.0)
    cov = _blur(x * y) - mu_x * mu_y
    constant = floor * floor
    return ((2 * cov + constant) / (var_x + var_y + constant)).astype(np.float32)


def correlation_map(a: Float, b: Float, floor: float) -> Float:
    x = (a @ LUMA).astype(np.float32)
    y = (b @ LUMA).astype(np.float32)
    mu_x, mu_y = _blur(x), _blur(y)
    var_x = np.maximum(_blur(x * x) - mu_x * mu_x, 0.0)
    var_y = np.maximum(_blur(y * y) - mu_y * mu_y, 0.0)
    cov = _blur(x * y) - mu_x * mu_y
    constant = floor * floor
    return ((cov + constant) / (np.sqrt(var_x * var_y) + constant)).astype(np.float32)


def gradient_ssim(a: Float, b: Float, mask: Mask | None = None) -> float:
    ssim_map = gradient_ssim_map(a, b)
    selected = ssim_map if mask is None else ssim_map[mask]
    return float(selected.mean()) if selected.size else 0.0


def aspect_delta_pct(send_size: tuple[int, int], out_size: tuple[int, int]) -> float:
    send_ratio = send_size[0] / send_size[1]
    out_ratio = out_size[0] / out_size[1]
    return abs(out_ratio / send_ratio - 1.0) * 100


def measure(
    send: Float, out: Float, detector: FaceDetector | None
) -> tuple[TaskMetrics, Float, Mask]:
    height, width = send.shape[:2]
    out_height, out_width = out.shape[:2]
    alignment, matrix = align(send, out)
    aligned, valid = warp(out, matrix, (width, height))
    delta_e = mean_delta_e(send, aligned, valid) if alignment.converged else None
    ssim = gradient_ssim(send, aligned, valid) if alignment.converged else None
    face = None
    if detector is not None and alignment.converged:
        face = compare_faces(detector.detect(send), detector.detect(aligned))
    metrics = TaskMetrics(
        out_width=out_width,
        out_height=out_height,
        aspect_delta_pct=aspect_delta_pct((width, height), (out_width, out_height)),
        alignment=alignment,
        frame_ok=frame_ok(alignment),
        delta_e=delta_e,
        ssim_gradient=ssim,
        face=face,
    )
    return metrics, aligned, valid
