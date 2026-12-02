from functools import cache
from pathlib import Path

import cv2
import numpy as np
import pytest

from glowly.catalog.rules import Rules, load_rules
from glowly.pipeline.qc import (
    ModelCheck,
    apply_affine,
    check_model_output,
    coarse_size,
    resize_to,
    srgb_to_oklab,
)
from glowly.pipeline.transfer import model_size_original, transfer_faithful, transfer_lut
from glowly.vision.bilateral_grid import IllConditioned, fit_grid
from glowly.vision.cdl import Cdl, apply_cdl
from glowly.vision.color import mean_delta_e
from glowly.vision.metrics import gradient_ssim
from glowly.vision.oklab import linear_p3_to_oklab, linear_p3_to_srgb, oklab_to_linear_p3
from glowly.vision.working import Original
from tests.pipeline.fakes import FakeSegmenter, original_from, scene_detector
from tests.vision.synthetic import (
    Scene,
    downsized,
    e9_like,
    local_grade,
    portrait_scene,
    with_disc,
    with_hue_shift,
)

DATA = Path(__file__).resolve().parents[2] / "data"
MODEL = (1200, 900)
FULL = (4032, 3024)
HALF = (2016, 1512)


@cache
def rules() -> Rules:
    loaded, _ = load_rules(DATA)
    assert loaded is not None
    return loaded


@cache
def scene(size: tuple[int, int]) -> Scene:
    return portrait_scene(*size)


@cache
def original(size: tuple[int, int]) -> Original:
    return original_from(scene(size).image)


@cache
def truth(size: tuple[int, int]) -> np.ndarray:
    return local_grade(scene(size).image)


def checked(size: tuple[int, int], model: np.ndarray) -> tuple[ModelCheck, np.ndarray]:
    small = linear_p3_to_srgb(model_size_original(original(size), MODEL))
    detector, segmenter = scene_detector(scene(size)), FakeSegmenter(scene(size))
    return check_model_output(small, model, detector, segmenter, rules().qc.model)


def view(linear: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    resized = cv2.resize(linear, size, interpolation=cv2.INTER_AREA)
    return linear_p3_to_srgb(np.asarray(resized, dtype=np.float32))


def coarse(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    model = rules().qc.model
    reduced = resize_to(image, coarse_size(width, height, model.coarse_long_side))
    return cv2.GaussianBlur(reduced, (0, 0), model.coarse_blur)


@cache
def faithful(size: tuple[int, int]) -> tuple[np.ndarray, ModelCheck, np.ndarray]:
    check, aligned = checked(size, e9_like(truth(size)))
    final = transfer_faithful(original(size), aligned, check, 0.7, rules().engine)
    return final, check, aligned


def test_faithful_reaches_the_model_and_keeps_the_original_detail() -> None:
    final, check, aligned = faithful(FULL)
    assert check.failures == ()
    valid = coarse(check.valid.astype(np.float32)) > 0.5
    assert mean_delta_e(coarse(view(final, MODEL)), coarse(aligned), valid) <= 4.0
    graded = np.asarray(cv2.resize(truth(FULL), HALF, interpolation=cv2.INTER_AREA), np.float32)
    assert mean_delta_e(view(final, HALF), graded) <= 2.0
    assert gradient_ssim(view(original(FULL).linear_p3, HALF), view(final, HALF)) >= 0.95


def test_intensity_zero_is_the_original_and_one_amplifies() -> None:
    final, check, aligned = faithful(HALF)
    source = original(HALF)
    still = transfer_faithful(source, aligned, check, 0.0, rules().engine)
    assert np.abs(still - source.linear_p3).max() <= 1e-6
    base = linear_p3_to_oklab(source.linear_p3[::8, ::8])
    moderate = linear_p3_to_oklab(final[::8, ::8]) - base
    full = transfer_faithful(source, aligned, check, 1.0, rules().engine)
    strong = linear_p3_to_oklab(full[::8, ::8]) - base
    assert np.abs(strong - moderate / 0.7).mean() < 0.002


def test_clothes_beyond_the_grade_get_the_global_grade() -> None:
    clothes = scene(HALF).clothes
    check, aligned = checked(HALF, e9_like(with_hue_shift(truth(HALF), clothes, 40.0)))
    assert check.guarded.any()
    source = original(HALF)
    final = transfer_faithful(source, aligned, check, 0.7, rules().engine)
    small = linear_p3_to_oklab(model_size_original(source, MODEL))
    grid = fit_grid(small, srgb_to_oklab(aligned), check.valid, rules().engine.transfer)
    expected = apply_affine(grid.global_affine, linear_p3_to_oklab(source.linear_p3))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (81, 81))
    inside = cv2.erode(clothes.astype(np.uint8), kernel).astype(bool)
    expected_view = linear_p3_to_srgb(oklab_to_linear_p3(expected))
    assert mean_delta_e(linear_p3_to_srgb(final), expected_view, inside) <= 1.0


def test_a_new_object_takes_the_grade_of_its_neighbours() -> None:
    model = e9_like(with_disc(truth(HALF), 0.02))
    check, aligned = checked(HALF, model)
    final = transfer_faithful(original(HALF), aligned, check, 0.7, rules().engine)
    width, height = HALF
    disc = np.zeros((height, width), dtype=np.uint8)
    radius = int(np.sqrt(0.02 * width * height / np.pi) * 0.8)
    cv2.circle(disc, (int(width * 0.18), int(height * 0.25)), radius, 1, -1)
    inside = disc.astype(bool)
    yellow = np.broadcast_to(np.array([0.9, 0.85, 0.1], np.float32), (height, width, 3))
    assert mean_delta_e(linear_p3_to_srgb(final), truth(HALF), inside) <= 6.0
    assert mean_delta_e(linear_p3_to_srgb(final), np.ascontiguousarray(yellow), inside) > 30.0


def test_a_single_pixel_mask_is_ill_conditioned() -> None:
    _, check, aligned = faithful(HALF)
    flat = np.zeros_like(check.valid)
    flat[0, 0] = True
    narrow = ModelCheck(
        check.alignment,
        True,
        check.composition_ssim,
        0,
        check.faces,
        check.regions,
        flat,
        np.zeros_like(flat),
        1e-6,
        (),
    )
    with pytest.raises(IllConditioned):
        transfer_faithful(original(HALF), aligned, narrow, 0.7, rules().engine)


def test_lut_recovers_a_known_cdl() -> None:
    known = Cdl((1.10, 0.95, 0.90), (0.02, 0.0, -0.01), (0.90, 1.0, 1.10), 0.8)
    image = scene(HALF).image
    model = apply_cdl(known, downsized(image, 1200))
    valid = np.ones(model.shape[:2], dtype=np.bool_)
    result = transfer_lut(original(HALF), model, valid, 0.7, rules().engine)
    for fitted, expected in (
        (result.cdl.slope, known.slope),
        (result.cdl.offset, known.offset),
        (result.cdl.power, known.power),
    ):
        assert np.abs(np.array(fitted) - np.array(expected)).max() <= 0.02
    assert abs(result.cdl.saturation - known.saturation) <= 0.02
    target = apply_cdl(known, image[::4, ::4])
    assert mean_delta_e(linear_p3_to_srgb(result.final[::4, ::4]), target) <= 1.0
