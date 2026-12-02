from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from glowly.models.rules import LutRules

Float = NDArray[np.float32]
Double = NDArray[np.float64]
Mask = NDArray[np.bool_]
Index = NDArray[np.intp]

TABLE_AXES = ("blue", "green", "red")
CHANNELS = 3
CORNERS = tuple(product((0, 1), repeat=CHANNELS))
BLOCK = 1 << 18
MIN_SIZE = 2
DOMAIN = {"DOMAIN_MIN": (0.0, 0.0, 0.0), "DOMAIN_MAX": (1.0, 1.0, 1.0)}
NUMBER_START = "+-.0123456789"


@dataclass(frozen=True)
class Lut3D:
    size: int
    table: Float


def _lattice(size: int) -> Double:
    levels = np.linspace(0.0, 1.0, size)
    blue, green, red = np.meshgrid(levels, levels, levels, indexing="ij")
    return np.stack([red, green, blue], axis=-1)


def _corners(encoded: Double, size: int) -> tuple[Index, Double]:
    position = np.clip(encoded, 0.0, 1.0) * (size - 1)
    lower = np.minimum(np.floor(position).astype(np.intp), size - 2)
    return lower, position - lower


def _node(lower: Index, corner: tuple[int, ...], size: int) -> Index:
    red, green, blue = (lower[:, channel] + corner[channel] for channel in range(CHANNELS))
    return (blue * size + green) * size + red


def _weight(fraction: Double, corner: tuple[int, ...]) -> Double:
    return np.prod(np.where(np.array(corner, dtype=bool), fraction, 1.0 - fraction), axis=1)


def _smooth(table: Double, sampled: Mask, rules: LutRules) -> Double:
    anchor = table
    current = table
    pad = ((1, 1), (1, 1), (1, 1), (0, 0))
    for _ in range(rules.laplacian_iterations):
        padded = np.pad(current, pad, mode="edge")
        neighbors = (
            padded[2:, 1:-1, 1:-1]
            + padded[:-2, 1:-1, 1:-1]
            + padded[1:-1, 2:, 1:-1]
            + padded[1:-1, :-2, 1:-1]
            + padded[1:-1, 1:-1, 2:]
            + padded[1:-1, 1:-1, :-2]
        ) / 6.0
        start = np.where(sampled[..., None], anchor, current)
        current = start + rules.laplacian_weight * (neighbors - start)
    return current


def fit_lut(source: Float, target: Float, mask: Mask, rules: LutRules) -> Lut3D:
    size = rules.size
    lattice = _lattice(size).reshape(-1, CHANNELS)
    inputs = np.clip(source[mask].astype(np.float64), 0.0, 1.0)
    outputs = target[mask].astype(np.float64)
    if inputs.shape[0] == 0:
        return Lut3D(size, lattice.reshape(size, size, size, CHANNELS).astype(np.float32))
    count = size**3
    lower, fraction = _corners(inputs, size)
    mass = np.zeros(count)
    sums = np.zeros((count, CHANNELS))
    for corner in CORNERS:
        node = _node(lower, corner, size)
        weight = _weight(fraction, corner)
        mass += np.bincount(node, weights=weight, minlength=count)
        sums += np.stack(
            [
                np.bincount(node, weights=weight * outputs[:, channel], minlength=count)
                for channel in range(CHANNELS)
            ],
            axis=1,
        )
    design = np.column_stack([inputs, np.ones(inputs.shape[0])])
    affine = np.linalg.lstsq(design, outputs, rcond=None)[0]
    filled = np.column_stack([lattice, np.ones(count)]) @ affine
    sampled = mass > 0
    means = sums / np.where(sampled, mass, 1.0)[:, None]
    table = np.where(sampled[:, None], means, filled).reshape(size, size, size, CHANNELS)
    smoothed = _smooth(table, sampled.reshape(size, size, size), rules)
    return Lut3D(size, np.clip(smoothed, 0.0, 1.0).astype(np.float32))


def apply_lut(lut: Lut3D, encoded: Float) -> Float:
    pixels = encoded.reshape(-1, CHANNELS)
    flat = lut.table.reshape(-1, CHANNELS).astype(np.float64)
    result = np.empty(pixels.shape, dtype=np.float32)
    for start in range(0, pixels.shape[0], BLOCK):
        lower, fraction = _corners(pixels[start : start + BLOCK].astype(np.float64), lut.size)
        mixed = np.zeros((lower.shape[0], CHANNELS))
        for corner in CORNERS:
            mixed += _weight(fraction, corner)[:, None] * flat[_node(lower, corner, lut.size)]
        result[start : start + BLOCK] = mixed
    return result.reshape(encoded.shape)


def write_cube(lut: Lut3D, path: Path, title: str) -> None:
    clean = "".join(
        character for character in title if character.isprintable() and character != '"'
    )
    lines = [
        f'TITLE "{clean}"',
        f"LUT_3D_SIZE {lut.size}",
        "DOMAIN_MIN 0 0 0",
        "DOMAIN_MAX 1 1 1",
    ]
    rows = lut.table.reshape(-1, CHANNELS).astype(np.float64)
    lines.extend(f"{red:.6f} {green:.6f} {blue:.6f}" for red, green, blue in rows.tolist())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _domain(keyword: str, fields: list[str]) -> None:
    if tuple(float(field) for field in fields) != DOMAIN[keyword]:
        raise ValueError(f"{keyword} must be {' '.join(str(int(v)) for v in DOMAIN[keyword])}")


def read_cube(path: Path) -> Lut3D:
    size = 0
    values: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("TITLE"):
            continue
        keyword, *fields = line.split()
        if keyword == "LUT_3D_SIZE":
            size = int(fields[0])
        elif keyword in DOMAIN:
            _domain(keyword, fields)
        elif keyword[0] in NUMBER_START:
            values.extend(line.split())
        else:
            raise ValueError(f"unsupported .cube keyword {keyword}")
    if size < MIN_SIZE or len(values) != CHANNELS * size**3:
        raise ValueError(f"expected {size**3} rows for LUT_3D_SIZE {size}")
    table = np.array(values, dtype=np.float64).reshape(size, size, size, CHANNELS)
    return Lut3D(size, table.astype(np.float32))
