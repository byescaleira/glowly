from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.rules import load_rules
from glowly.models.rules import TransferRules
from glowly.vision.bilateral_grid import IllConditioned, apply_grid, fit_grid
from glowly.vision.oklab import linear_srgb_to_oklab, srgb_decode
from tests.vision.synthetic import texture

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]

DATA = Path(__file__).resolve().parents[2] / "data"
MODEL_WIDTH = 1200
STEP_WIDTH = 4032
STEP_HEIGHT = 256
EDGE_REACH = 8
LEFT_GRADE = np.array([[1.2, 0.0, 0.0, -0.07], [0.0, 1.0, 0.0, 0.03], [0.0, 0.0, 1.0, 0.0]])
RIGHT_GRADE = np.array([[0.8, 0.0, 0.0, 0.14], [0.0, 1.0, 0.0, -0.03], [0.0, 0.0, 1.0, 0.02]])


def transfer_rules() -> TransferRules:
    loaded, issues = load_rules(DATA)
    assert issues == []
    assert loaded is not None
    return loaded.engine.transfer


def photo_like(width: int, height: int, seed: int) -> Float:
    coarse = texture(width // 4, height // 4, seed)
    base = cv2.resize(coarse, (width, height), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    grain = np.random.default_rng(seed).normal(0.0, 0.01, base.shape)
    return linear_srgb_to_oklab(srgb_decode(np.clip(base + grain, 0.0, 1.0)))


def centers(count: int) -> NDArray[np.float64]:
    return np.linspace(0.5 / count, 1.0 - 0.5 / count, count)


def local_grade(lab: Float) -> Float:
    height, width = lab.shape[:2]
    u, v = np.meshgrid(centers(width), centers(height))
    lightness, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    graded = np.stack(
        [
            lightness * (1.0 + 0.2 * (u - 0.5))
            + 0.03 * (v - 0.5)
            - 0.04 * (lightness - 0.5) ** 2
            + 0.01,
            a * (1.0 + 0.2 * (0.5 - v)) + 0.02 * (u - 0.5) + 0.01 * (lightness - 0.5),
            b * (1.0 + 0.2 * (u - 0.5)) - 0.02 * (v - 0.5) + 0.02 * (lightness - 0.5),
        ],
        axis=-1,
    )
    return graded.astype(np.float32)


def affine(matrix: NDArray[np.float64], lab: Float) -> Float:
    return (lab @ matrix[:, :3].T + matrix[:, 3]).astype(np.float32)


def shrink(image: Float, width: int) -> Float:
    height = round(image.shape[0] * width / image.shape[1])
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA).astype(np.float32)


def distance(first: Float, second: Float) -> Float:
    return np.linalg.norm(first - second, axis=-1).astype(np.float32)


def busy(width: int, height: int, seed: int) -> Float:
    return linear_srgb_to_oklab(srgb_decode(texture(width, height, seed)))


def everywhere(image: Float) -> Mask:
    return np.ones(image.shape[:2], dtype=bool)


def step_scene(seed: int) -> tuple[Float, Mask]:
    rng = np.random.default_rng(seed)
    coarse = rng.standard_normal((2, STEP_WIDTH // 128, 3)).astype(np.float32)
    noise = cv2.resize(coarse, (STEP_WIDTH, STEP_HEIGHT), interpolation=cv2.INTER_CUBIC)
    columns = np.arange(STEP_WIDTH)[None, :] < STEP_WIDTH // 2
    left = np.broadcast_to(columns, (STEP_HEIGHT, STEP_WIDTH))
    lightness = np.where(left, 0.35, 0.70) + 0.04 * noise[..., 0]
    lab = np.stack([lightness, 0.03 * noise[..., 1], 0.03 * noise[..., 2]], axis=-1)
    return lab.astype(np.float32), left


def test_grid_recovers_a_smooth_local_grade_at_twice_the_size() -> None:
    rules = transfer_rules()
    full = photo_like(2400, 1800, 11)
    truth = local_grade(full)
    small = shrink(full, MODEL_WIDTH)
    grid = fit_grid(small, shrink(truth, MODEL_WIDTH), everywhere(small), rules)
    assert grid.coefficients.shape == (rules.cells, rules.cells, rules.bins, 3, 4)
    assert grid.global_affine.shape == (3, 4)
    result = apply_grid(grid, full, rules.band_rows)
    assert result.shape == full.shape
    assert result.dtype == np.float32
    error = float(distance(result, truth).mean())
    assert error <= 0.015
    assert error < 0.5 * float(distance(affine(grid.global_affine, full), truth).mean())


def test_grid_recovers_the_grade_from_the_valid_half() -> None:
    rules = transfer_rules()
    full = photo_like(2400, 1800, 12)
    truth = local_grade(full)
    small = shrink(full, MODEL_WIDTH)
    target = shrink(truth, MODEL_WIDTH)
    mask = everywhere(small)
    mask[:, MODEL_WIDTH // 2 :] = False
    garbage = np.random.default_rng(3).random(target[:, MODEL_WIDTH // 2 :].shape)
    target[:, MODEL_WIDTH // 2 :] = garbage
    result = apply_grid(fit_grid(small, target, mask, rules), full, rules.band_rows)
    half = full.shape[1] // 2
    assert float(distance(result[:, :half], truth[:, :half]).mean()) <= 0.015


def test_step_edge_keeps_each_grade_without_a_halo() -> None:
    rules = transfer_rules()
    full, left = step_scene(5)
    truth = np.where(left[..., None], affine(LEFT_GRADE, full), affine(RIGHT_GRADE, full))
    small, small_truth = shrink(full, MODEL_WIDTH), shrink(truth, MODEL_WIDTH)
    result = apply_grid(fit_grid(small, small_truth, everywhere(small), rules), full)
    edge = slice(STEP_WIDTH // 2 - EDGE_REACH, STEP_WIDTH // 2 + EDGE_REACH)
    assert float(np.abs(result[:, edge, 0] - truth[:, edge, 0]).max()) < 0.02
    naive = cv2.resize(small_truth, (STEP_WIDTH, STEP_HEIGHT), interpolation=cv2.INTER_LINEAR)
    assert float(np.abs(naive[:, edge, 0] - truth[:, edge, 0]).max()) > 0.02
    far = np.r_[0 : STEP_WIDTH // 2 - 400, STEP_WIDTH // 2 + 400 : STEP_WIDTH]
    assert float(distance(result[:, far], truth[:, far]).mean()) < 0.01


def test_identity_survives_and_bands_do_not_change_the_result() -> None:
    rules = transfer_rules()
    image = busy(320, 240, 9)
    grid = fit_grid(image, image, everywhere(image), rules)
    whole = apply_grid(grid, image, 240)
    banded = apply_grid(grid, image, 17)
    assert float(np.abs(whole - banded).max()) <= 1e-6
    assert float(distance(whole, image).max()) < 1e-3


def flat_patch() -> tuple[Float, Mask]:
    image = busy(320, 240, 6)
    image[60:180, 80:240] = (0.62, 0.03, -0.02)
    mask = np.zeros(image.shape[:2], dtype=bool)
    mask[60:180, 80:240] = True
    return image, mask


def gray_ramp() -> tuple[Float, Mask]:
    image = np.zeros((240, 320, 3), dtype=np.float32)
    image[..., 0] = np.linspace(0.1, 0.9, 320, dtype=np.float32)[None, :]
    return image, everywhere(image)


def no_pixels() -> tuple[Float, Mask]:
    image = busy(320, 240, 7)
    return image, np.zeros(image.shape[:2], dtype=bool)


@pytest.mark.parametrize("scene", [flat_patch, gray_ramp, no_pixels])
def test_rank_deficient_samples_raise_ill_conditioned(
    scene: Callable[[], tuple[Float, Mask]],
) -> None:
    image, mask = scene()
    with pytest.raises(IllConditioned):
        fit_grid(image, local_grade(image), mask, transfer_rules())
