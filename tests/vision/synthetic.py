from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.vision.oklab import (
    linear_p3_to_oklab,
    linear_p3_to_srgb,
    oklab_to_linear_p3,
    srgb_to_linear_p3,
)

Float = NDArray[np.float32]


def texture(width: int = 1024, height: int = 768, seed: int = 7) -> Float:
    rng = np.random.default_rng(seed)
    noise = rng.random((height // 8, width // 8, 3)).astype(np.float32)
    base = cv2.resize(noise, (width, height), interpolation=cv2.INTER_CUBIC)
    for _ in range(40):
        x, y = int(rng.integers(0, width)), int(rng.integers(0, height))
        radius = int(rng.integers(10, 80))
        color = tuple(float(value) for value in rng.random(3))
        cv2.circle(base, (x, y), radius, color, -1)
    return np.clip(base, 0.0, 1.0).astype(np.float32)


@dataclass(frozen=True)
class Change:
    shift: float = 0.0
    scale: float = 1.0
    angle: float = 0.0
    gain: float = 1.0
    gamma: float = 1.0


def transformed(image: Float, change: Change) -> Float:
    shift, scale, angle, gain, gamma = (
        change.shift,
        change.scale,
        change.angle,
        change.gain,
        change.gamma,
    )
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, scale)
    matrix[0, 2] += shift
    moved = cv2.warpAffine(image, matrix, (width, height), borderMode=cv2.BORDER_REFLECT)
    return np.clip((moved * gain) ** gamma, 0.0, 1.0).astype(np.float32)


SKIN = (194 / 255, 150 / 255, 130 / 255)
HAIR = (0.18, 0.12, 0.09)
CLOTHES = (0.15, 0.30, 0.65)
LANDMARKS = 478
LEFT_EYE = 33
RIGHT_EYE = 263


@dataclass(frozen=True)
class Scene:
    image: Float
    background: NDArray[np.bool_]
    hair: NDArray[np.bool_]
    face_skin: NDArray[np.bool_]
    body_skin: NDArray[np.bool_]
    clothes: NDArray[np.bool_]
    landmarks: NDArray[np.float64]

    @property
    def size(self) -> tuple[int, int]:
        height, width = self.image.shape[:2]
        return width, height


def _ellipse(
    width: int, height: int, center: tuple[float, float], axes: tuple[float, float]
) -> NDArray[np.bool_]:
    xs = (np.arange(width, dtype=np.float32)[None, :] - center[0] * width) / (axes[0] * width)
    ys = (np.arange(height, dtype=np.float32)[:, None] - center[1] * height) / (axes[1] * height)
    return (xs * xs + ys * ys) <= 1.0


def _fill(
    image: Float, mask: NDArray[np.bool_], color: tuple[float, float, float], detail: Float
) -> None:
    image[mask] = np.clip(np.array(color, dtype=np.float32) + detail[mask], 0.0, 1.0)


def fine_texture(width: int, height: int, seed: int, amplitude: float = 0.08) -> Float:
    rng = np.random.default_rng(seed)
    base_width, base_height = 1200, round(1200 * height / width)
    noise = rng.normal(0.0, amplitude, (base_height, base_width)).astype(np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), 1.0)
    sized = cv2.resize(noise, (width, height), interpolation=cv2.INTER_CUBIC)
    return sized.reshape(height, width, 1).astype(np.float32)


def portrait_scene(width: int = 1600, height: int = 1200, seed: int = 11) -> Scene:
    rng = np.random.default_rng(seed)
    base = texture(1600, 1200, seed) * np.float32(0.8) + np.float32(0.1)
    image = cv2.resize(base, (width, height), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    detail = fine_texture(width, height, seed) * np.ones(3, np.float32)
    face = _ellipse(width, height, (0.5, 0.36), (0.11, 0.17))
    hair = _ellipse(width, height, (0.5, 0.27), (0.14, 0.14)) & ~face
    neck = _ellipse(width, height, (0.5, 0.56), (0.05, 0.08)) & ~face & ~hair
    clothes = _ellipse(width, height, (0.5, 0.95), (0.30, 0.35)) & ~neck & ~face & ~hair
    _fill(image, clothes, CLOTHES, detail)
    _fill(image, neck, SKIN, detail)
    _fill(image, face, SKIN, detail)
    _fill(image, hair, HAIR, detail)
    background = ~(face | hair | neck | clothes)
    image[background] = np.clip(image[background] + detail[background], 0.0, 1.0)
    angles = rng.uniform(0.0, 2 * np.pi, LANDMARKS)
    radii = np.sqrt(rng.uniform(0.0, 0.8, LANDMARKS))
    points = np.stack(
        [
            (0.5 + 0.11 * radii * np.cos(angles)) * width,
            (0.36 + 0.17 * radii * np.sin(angles)) * height,
        ],
        axis=-1,
    )
    points[LEFT_EYE] = (0.45 * width, 0.33 * height)
    points[RIGHT_EYE] = (0.55 * width, 0.33 * height)
    return Scene(image.astype(np.float32), background, hair, face, neck, clothes, points)


def local_grade(image: Float) -> Float:

    height, width = image.shape[:2]
    lab = linear_p3_to_oklab(srgb_to_linear_p3(image)).astype(np.float64)
    xs = np.linspace(0.0, 1.0, width)[None, :]
    ys = np.linspace(0.0, 1.0, height)[:, None]
    lightness = lab[..., 0]
    lab[..., 0] = 0.88 * lightness + 0.04 + 0.06 * xs
    lab[..., 1] = lab[..., 1] * (0.9 + 0.2 * ys) + 0.015 * (1.0 - ys)
    lab[..., 2] = lab[..., 2] * 0.95 + 0.03 * xs + 0.01 * lightness
    return linear_p3_to_srgb(oklab_to_linear_p3(lab.astype(np.float32)))


def e9_like(graded: Float, long_side: int = 1200, seed: int = 5, blur: float = 2.5) -> Float:
    height, width = graded.shape[:2]
    factor = long_side / max(width, height)
    size = (round(width * factor), round(height * factor))
    small = cv2.resize(graded, size, interpolation=cv2.INTER_AREA)
    low = cv2.GaussianBlur(small, (0, 0), blur)
    redrawn = fine_texture(size[0], size[1], seed + 1000)
    return np.clip(low + redrawn, 0.0, 1.0).astype(np.float32)


def downsized(image: Float, long_side: int) -> Float:
    height, width = image.shape[:2]
    factor = long_side / max(width, height)
    size = (round(width * factor), round(height * factor))
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def with_disc(
    image: Float, share: float, color: tuple[float, float, float] = (0.9, 0.85, 0.1)
) -> Float:
    height, width = image.shape[:2]
    radius = np.sqrt(share * width * height / np.pi)
    out = image.copy()
    cv2.circle(out, (int(width * 0.18), int(height * 0.25)), int(radius), color, -1)
    return out


def with_hue_shift(image: Float, mask: NDArray[np.bool_], degrees: float) -> Float:

    lab = linear_p3_to_oklab(srgb_to_linear_p3(image)).astype(np.float64)
    radians = np.radians(degrees)
    a, b = lab[..., 1].copy(), lab[..., 2].copy()
    rotated_a = a * np.cos(radians) - b * np.sin(radians)
    rotated_b = a * np.sin(radians) + b * np.cos(radians)
    lab[..., 1] = np.where(mask, rotated_a, a)
    lab[..., 2] = np.where(mask, rotated_b, b)
    return linear_p3_to_srgb(oklab_to_linear_p3(lab.astype(np.float32)))


def shifted(image: Float, share: float) -> Float:
    height, width = image.shape[:2]
    matrix = np.array([[1.0, 0.0, share * width], [0.0, 1.0, 0.0]], dtype=np.float64)
    moved = cv2.warpAffine(image, matrix, (width, height), borderMode=cv2.BORDER_REFLECT)
    return moved.astype(np.float32)


def step_edge(width: int, height: int) -> Float:
    image = np.full((height, width, 3), 0.25, dtype=np.float32)
    image[:, width // 2 :] = 0.75
    return image
