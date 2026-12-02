import math

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.models.look import Texture
from glowly.models.rules import TextureRules
from glowly.vision.scopes import smoothstep

Float = NDArray[np.float32]

DIRECT_BLUR_LIMIT = 8.0
BAND_PIXELS = 1 << 20
TINY = 1e-6
CHANNELS = 3
IMAGE_AXES = 3
MIN_SIDE = 2


def check_intensity(intensity: float) -> None:
    if not 0.0 <= intensity <= 1.0:
        raise ValueError("intensity must be between 0 and 1")


def check_image(values: NDArray[np.floating]) -> None:
    if values.ndim != IMAGE_AXES or values.shape[2] != CHANNELS:
        raise ValueError("expected a height x width x 3 image")


def band_rows(width: int) -> int:
    return max(1, BAND_PIXELS // max(width, 1))


def gaussian_blur(plane: NDArray[np.floating], sigma: float) -> Float:
    source = np.ascontiguousarray(plane, dtype=np.float32)
    if sigma <= 0.0:
        return source.copy()
    height, width = source.shape
    factor = int(sigma // (DIRECT_BLUR_LIMIT / 2))
    if sigma <= DIRECT_BLUR_LIMIT or min(height, width) // factor < MIN_SIDE:
        return cv2.GaussianBlur(source, (0, 0), sigma).astype(np.float32)
    size = (width // factor, height // factor)
    small = cv2.resize(source, size, interpolation=cv2.INTER_AREA)
    blurred = cv2.GaussianBlur(small, (0, 0), sigma / factor)
    return cv2.resize(blurred, (width, height), interpolation=cv2.INTER_LINEAR).astype(np.float32)


def grain_sigma(texture: Texture, long_side: int, rules: TextureRules) -> float:
    blur = rules.grain_blur_base + rules.grain_blur_size * texture.grain.size
    return blur * long_side / rules.grain_reference


def _vignette(lightness: Float, depth: float, start: float) -> None:
    height, width = lightness.shape
    columns = np.arange(width, dtype=np.float32) - (width - 1) / 2
    corner = max(math.hypot((height - 1) / 2, (width - 1) / 2), TINY)
    rows = band_rows(width)
    for top in range(0, height, rows):
        offsets = np.arange(top, min(top + rows, height), dtype=np.float32) - (height - 1) / 2
        radius = np.hypot(offsets[:, None], columns[None, :]) / corner
        lightness[top : top + rows] *= (1.0 - depth * smoothstep(start, 1.0, radius)).astype(
            np.float32
        )


def _grain(height: int, width: int, sigma: float, seed: int) -> Float:
    noise = np.random.default_rng(seed).standard_normal((height, width), dtype=np.float32)
    blurred = gaussian_blur(noise, sigma)
    deviation = float(blurred.std())
    if deviation > 0.0:
        blurred /= deviation
    return blurred


def apply_texture(
    lab: NDArray[np.floating],
    texture: Texture,
    intensity: float,
    seed: int,
    rules: TextureRules,
) -> Float:
    check_intensity(intensity)
    check_image(lab)
    result = np.array(lab, dtype=np.float32, copy=True)
    if intensity == 0.0:
        return result
    lightness = result[..., 0]
    height, width = lightness.shape
    long_side = max(height, width)
    if texture.vignette > 0.0:
        depth = intensity * texture.vignette * rules.vignette_depth
        _vignette(lightness, depth, rules.vignette_start)
    if texture.halation > 0.0:
        span = max(1.0 - rules.halation_threshold, TINY)
        bright = np.clip((lightness - rules.halation_threshold) / span, 0.0, 1.0)
        glow = gaussian_blur(bright, rules.halation_radius * long_side)
        amount = intensity * texture.halation * rules.halation_chroma
        angle = math.radians(rules.halation_hue)
        result[..., 1] += amount * math.cos(angle) * glow
        result[..., 2] += amount * math.sin(angle) * glow
    if texture.grain.amount > 0.0:
        grain = _grain(height, width, grain_sigma(texture, long_side, rules), seed)
        grain *= intensity * rules.grain_sigma * texture.grain.amount
        grain[lightness < rules.grain_shadow_level] *= rules.grain_shadow_factor
        lightness += grain
    return result
