from dataclasses import dataclass
from itertools import product

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.models.rules import TransferRules

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]
Index = NDArray[np.intp]

CHANNELS = 3
TERMS = 4
FIT_ROWS = 256
PLANE_CORNERS = tuple(product((0, 1), repeat=2))
PAIRS = tuple((row, column) for row in range(TERMS) for column in range(row, TERMS + CHANNELS))
PAIR_ROWS = np.array([row for row, _ in PAIRS])
PAIR_COLUMNS = np.array([column for _, column in PAIRS])
RANK_RTOL = float(np.sqrt(np.finfo(np.float32).eps))


class IllConditioned(Exception):
    pass


@dataclass(frozen=True)
class BilateralGrid:
    cells_x: int
    cells_y: int
    bins: int
    coefficients: Double
    global_affine: Double


def _lower(position: Double, count: int) -> tuple[Index, Double]:
    clipped = np.clip(position, 0.0, count - 1.0)
    lower = np.minimum(np.floor(clipped).astype(np.intp), count - 2)
    return lower, clipped - lower


def _spatial(start: int, stop: int, extent: int, count: int) -> tuple[Index, Double]:
    centers = np.arange(start, stop, dtype=np.float64) + 0.5
    return _lower(centers / extent * count - 0.5, count)


def _range(lightness: NDArray[np.floating], bins: int) -> tuple[Index, Double]:
    return _lower(np.clip(lightness.astype(np.float64), 0.0, 1.0) * (bins - 1), bins)


def _splat_matrix(extent: int, count: int) -> Double:
    lower, fraction = _spatial(0, extent, extent, count)
    positions = np.arange(extent)
    matrix = np.zeros((extent, count))
    matrix[positions, lower] = 1.0 - fraction
    matrix[positions, lower + 1] = fraction
    return matrix


def _smooth(
    source_lab: Float, target_lab: Float, weight: Float, rules: TransferRules
) -> tuple[Float, Float]:
    height, width = weight.shape
    sigma_x = rules.smoothing * width / rules.cells
    sigma_y = rules.smoothing * height / rules.cells
    stacked = np.concatenate([source_lab, target_lab], axis=-1).astype(np.float32)
    blurred = cv2.GaussianBlur(stacked * weight[..., None], (0, 0), sigma_x, sigmaY=sigma_y)
    norm = cv2.GaussianBlur(weight, (0, 0), sigma_x, sigmaY=sigma_y)
    scale = np.divide(weight, norm, out=np.zeros_like(weight), where=norm > 0)
    smoothed = (blurred * scale[..., None]).astype(np.float32)
    return smoothed[..., :CHANNELS], smoothed[..., CHANNELS:]


def _homogeneous(colors: NDArray[np.floating]) -> Double:
    values = colors.astype(np.float64)
    return np.concatenate([values, np.ones((*values.shape[:-1], 1))], axis=-1)


def _accumulate(source: Float, target: Float, weight: Float, rules: TransferRules) -> Double:
    height, width = weight.shape
    cells, bins = rules.cells, rules.bins
    split_y = _splat_matrix(height, cells).astype(np.float32)
    split_x = _splat_matrix(width, cells).astype(np.float32)
    sums = np.zeros((cells, cells, bins, len(PAIRS)))
    for top in range(0, height, FIT_ROWS):
        design = _homogeneous(source[top : top + FIT_ROWS]).astype(np.float32)
        columns = np.concatenate([design, target[top : top + FIT_ROWS]], axis=-1)
        products = design[..., PAIR_ROWS] * columns[..., PAIR_COLUMNS]
        products *= weight[top : top + FIT_ROWS, :, None]
        lower, fraction = _range(design[..., 0], bins)
        lower_share = (1.0 - fraction).astype(np.float32)
        upper_share = fraction.astype(np.float32)
        share = np.empty_like(lower_share)
        scaled = np.empty_like(products)
        split_rows = split_y[top : top + FIT_ROWS].T
        for level in range(bins):
            np.copyto(share, 0.0)
            np.copyto(share, lower_share, where=lower == level)
            np.copyto(share, upper_share, where=lower == level - 1)
            np.multiply(share[..., None], products, out=scaled)
            partial = split_rows @ scaled.reshape(share.shape[0], -1)
            spread = np.matmul(partial.reshape(cells, width, -1).transpose(0, 2, 1), split_x)
            sums[:, :, level] += spread.transpose(0, 2, 1)
    return sums.reshape(-1, len(PAIRS))


def _normal_equations(sums: Double) -> tuple[Double, Double]:
    full = np.zeros((sums.shape[0], TERMS, TERMS + CHANNELS))
    full[:, PAIR_ROWS, PAIR_COLUMNS] = sums
    upper = full[:, :, :TERMS]
    gram = upper + np.triu(upper, 1).transpose(0, 2, 1)
    return gram, full[:, :, TERMS:]


def _gaussian(count: int, sigma: float) -> Double:
    if sigma <= 0:
        return np.eye(count)
    offsets = np.arange(count, dtype=np.float64)
    kernel = np.exp(-0.5 * ((offsets[:, None] - offsets[None, :]) / sigma) ** 2)
    return kernel / kernel.sum(axis=1, keepdims=True)


def _standardize(design: Double) -> Double:
    mean = design[:, :CHANNELS].mean(axis=0)
    spread = design[:, :CHANNELS].std(axis=0)
    scale = np.eye(TERMS)
    scale[:CHANNELS, :CHANNELS] = np.diag(1.0 / spread)
    scale[:CHANNELS, CHANNELS] = -mean / spread
    return scale


def fit_grid(
    source_lab: Float, target_lab: Float, mask: Mask, rules: TransferRules
) -> BilateralGrid:
    weight = mask.astype(np.float32)
    source, target = _smooth(source_lab, target_lab, weight, rules)
    design = _homogeneous(source[mask])
    if design.shape[0] < TERMS or np.linalg.matrix_rank(design, rtol=RANK_RTOL) < TERMS:
        raise IllConditioned("the valid pixels do not span light and color")
    global_affine = np.linalg.lstsq(design, target[mask].astype(np.float64), rcond=None)[0].T
    gram, cross = _normal_equations(_accumulate(source, target, weight, rules))
    mass = gram[:, TERMS - 1, TERMS - 1]
    ridge = rules.regularization * mass.sum() / mass.size
    scale = _standardize(design)
    solved = scale.T @ np.linalg.solve(
        scale @ gram @ scale.T + ridge * np.eye(TERMS),
        scale @ cross + ridge * np.linalg.inv(scale).T @ global_affine.T,
    )
    nodes = np.where((mass > 0)[:, None, None], solved.transpose(0, 2, 1), global_affine)
    shape = (rules.cells, rules.cells, rules.bins, CHANNELS, TERMS)
    blur = _gaussian(rules.cells, rules.coefficient_blur)
    coefficients: Double = np.einsum("yi,xj,ij...->yx...", blur, blur, nodes.reshape(shape))
    return BilateralGrid(rules.cells, rules.cells, rules.bins, coefficients, global_affine)


def _band_nodes(band: Float, columns: Index, cells_x: int, bins: int) -> tuple[Index, Float]:
    position = np.clip(band[..., 0], 0.0, 1.0) * np.float32(bins - 1)
    lower = np.minimum(position.astype(np.intp), bins - 2)
    fraction = position - lower.astype(np.float32)
    rows = np.arange(band.shape[0], dtype=np.intp)[:, None] * cells_x
    return (rows + columns[None, :]) * bins + lower, fraction


def _slice_band(
    planes: Float, band: Float, nodes: tuple[Index, Float, Float], bins: int, out: Float
) -> None:
    base, weight_x, weight_z = nodes
    index = np.empty_like(base)
    gathered = np.empty((*base.shape, TERMS), dtype=np.float32)
    weight = np.empty_like(weight_z)
    value = np.empty_like(weight_z)
    scratch = np.empty_like(weight_z)
    for dx, dz in PLANE_CORNERS:
        np.multiply(weight_x if dx else 1 - weight_x, weight_z if dz else 1 - weight_z, out=weight)
        np.add(base, dx * bins + dz, out=index)
        for channel in range(CHANNELS):
            np.take(planes[channel], index, axis=0, out=gathered, mode="clip")
            np.multiply(gathered[..., 0], band[..., 0], out=value)
            value += gathered[..., CHANNELS]
            for term in (1, 2):
                np.multiply(gathered[..., term], band[..., term], out=scratch)
                value += scratch
            value *= weight
            out[..., channel] += value


def apply_grid(grid: BilateralGrid, guide_lab: Float, rows: int = 512) -> Float:
    height, width = guide_lab.shape[:2]
    result = np.zeros((height, width, CHANNELS), dtype=np.float32)
    columns, fx = _spatial(0, width, width, grid.cells_x)
    weight_x = fx.astype(np.float32)[None, :]
    table = grid.coefficients.astype(np.float32)
    for top in range(0, height, rows):
        band = guide_lab[top : top + rows].astype(np.float32, copy=False)
        count = band.shape[0]
        y0, fy = _spatial(top, top + count, height, grid.cells_y)
        weight_y = fy.astype(np.float32)[:, None, None, None, None]
        slab = (1 - weight_y) * table[y0] + weight_y * table[y0 + 1]
        planes = np.ascontiguousarray(slab.transpose(3, 0, 1, 2, 4), dtype=np.float32)
        planes = planes.reshape(CHANNELS, -1, TERMS)
        base, weight_z = _band_nodes(band, columns, grid.cells_x, grid.bins)
        _slice_band(planes, band, (base, weight_x, weight_z), grid.bins, result[top : top + count])
    return result
