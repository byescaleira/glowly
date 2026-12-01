from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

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
