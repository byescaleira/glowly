import numpy as np
from numpy.typing import NDArray

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]

SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ]
)
WHITE_D65 = np.array([0.95047, 1.0, 1.08883])
EPSILON = 216 / 24389
KAPPA = 24389 / 27
POW7_25 = 25.0**7
LINEAR_LIMIT = 0.04045
HALF_TURN = 180.0
FULL_TURN = 360.0


def srgb_to_lab(image: Float) -> Double:
    values = image.astype(np.float64)
    linear = np.where(values <= LINEAR_LIMIT, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)
    xyz = (linear @ SRGB_TO_XYZ.T) / WHITE_D65
    f = np.where(xyz > EPSILON, np.cbrt(xyz), (KAPPA * xyz + 16) / 116)
    lightness = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([lightness, a, b], axis=-1)


def delta_e2000(lab_a: Double, lab_b: Double) -> Double:
    l1, a1, b1 = lab_a[..., 0], lab_a[..., 1], lab_a[..., 2]
    l2, a2, b2 = lab_b[..., 0], lab_b[..., 1], lab_b[..., 2]
    c_bar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(c_bar**7 / (c_bar**7 + POW7_25)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    chroma_product = c1p * c2p
    zero = chroma_product == 0
    dh = h2p - h1p
    dh = np.where(dh > HALF_TURN, dh - FULL_TURN, np.where(dh < -HALF_TURN, dh + FULL_TURN, dh))
    dh = np.where(zero, 0.0, dh)
    d_l = l2 - l1
    d_c = c2p - c1p
    d_h = 2 * np.sqrt(chroma_product) * np.sin(np.radians(dh) / 2)
    l_bar = (l1 + l2) / 2
    c_bar_p = (c1p + c2p) / 2
    h_sum = h1p + h2p
    h_bar = np.where(
        np.abs(h1p - h2p) <= HALF_TURN,
        h_sum / 2,
        np.where(h_sum < FULL_TURN, (h_sum + FULL_TURN) / 2, (h_sum - FULL_TURN) / 2),
    )
    h_bar = np.where(zero, h_sum, h_bar)
    t = (
        1
        - 0.17 * np.cos(np.radians(h_bar - 30))
        + 0.24 * np.cos(np.radians(2 * h_bar))
        + 0.32 * np.cos(np.radians(3 * h_bar + 6))
        - 0.20 * np.cos(np.radians(4 * h_bar - 63))
    )
    d_theta = 30 * np.exp(-(((h_bar - 275) / 25) ** 2))
    r_c = 2 * np.sqrt(c_bar_p**7 / (c_bar_p**7 + POW7_25))
    s_l = 1 + 0.015 * (l_bar - 50) ** 2 / np.sqrt(20 + (l_bar - 50) ** 2)
    s_c = 1 + 0.045 * c_bar_p
    s_h = 1 + 0.015 * c_bar_p * t
    r_t = -np.sin(np.radians(2 * d_theta)) * r_c
    terms = (d_l / s_l) ** 2 + (d_c / s_c) ** 2 + (d_h / s_h) ** 2
    return np.sqrt(terms + r_t * (d_c / s_c) * (d_h / s_h))


def mean_delta_e(a: Float, b: Float, mask: Mask | None = None) -> float:
    distances = delta_e2000(srgb_to_lab(a), srgb_to_lab(b))
    selected = distances if mask is None else distances[mask]
    return float(selected.mean()) if selected.size else 0.0
