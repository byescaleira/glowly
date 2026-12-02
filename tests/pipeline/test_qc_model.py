from functools import cache
from pathlib import Path

import cv2
import numpy as np
import pytest

from glowly.catalog.rules import load_rules
from glowly.models.enums import Region
from glowly.models.rules import ModelThresholds
from glowly.pipeline.qc import Failure, check_model_output
from glowly.vision.metrics import gradient_ssim
from tests.pipeline.fakes import FakeSegmenter, scene_detector
from tests.vision.synthetic import (
    Scene,
    downsized,
    e9_like,
    local_grade,
    portrait_scene,
    shifted,
    with_disc,
    with_hue_shift,
)

DATA = Path(__file__).resolve().parents[2] / "data"


def rules() -> ModelThresholds:
    loaded, _ = load_rules(DATA)
    assert loaded is not None
    return loaded.qc.model


@cache
def scene() -> Scene:
    return portrait_scene(4032, 3024)


@cache
def original() -> np.ndarray:
    return downsized(scene().image, 1200)


@cache
def graded() -> np.ndarray:
    return local_grade(original())


def small_mask(mask: np.ndarray) -> np.ndarray:
    height, width = original().shape[:2]
    resized = cv2.resize(mask.astype(np.float32), (width, height), interpolation=cv2.INTER_AREA)
    return np.asarray(resized > 0.5)


def test_the_e9_like_output_has_the_e9_texture_and_passes() -> None:
    output = e9_like(graded())
    assert 0.14 <= gradient_ssim(original(), output) <= 0.33
    check, aligned = check_model_output(
        original(), output, scene_detector(scene()), FakeSegmenter(scene()), rules()
    )
    assert check.frame_ok
    assert check.failures == ()
    assert check.valid_share > 0.9
    assert aligned.shape == original().shape


def test_a_shifted_output_is_a_frame_failure() -> None:
    output = shifted(e9_like(graded()), 0.05)
    check, _ = check_model_output(
        original(), output, scene_detector(scene()), FakeSegmenter(scene()), rules()
    )
    assert check.failures == (Failure.FRAME,)
    assert check.global_failure
    assert check.valid_share == 0.0


def test_a_new_object_leaves_the_mask() -> None:
    output = e9_like(with_disc(graded(), 0.02))
    check, _ = check_model_output(
        original(), output, scene_detector(scene()), FakeSegmenter(scene()), rules()
    )
    assert Failure.OBJECTS in check.failures
    assert check.blobs == 1
    height, width = check.valid.shape
    assert not check.valid[int(height * 0.25), int(width * 0.18)]
    assert not check.global_failure


def test_clothes_beyond_the_grade_are_guarded() -> None:
    output = e9_like(with_hue_shift(graded(), small_mask(scene().clothes), 40.0))
    check, _ = check_model_output(
        original(), output, scene_detector(scene()), FakeSegmenter(scene()), rules()
    )
    assert Failure.CLOTHES in check.failures
    clothes = next(result for result in check.regions if result.region is Region.CLOTHES)
    assert clothes.delta_e_extra is not None
    assert clothes.delta_e_extra > 8.0
    assert clothes.guarded
    assert check.guarded.any()


@pytest.mark.parametrize(("shift", "fails"), [(0.05, True), (0.01, False)])
def test_a_moved_face_leaves_the_mask(shift: float, fails: bool) -> None:
    output = e9_like(graded())
    check, _ = check_model_output(
        original(), output, scene_detector(scene(), shift), FakeSegmenter(scene()), rules()
    )
    assert (Failure.FACE in check.failures) is fails


def test_half_a_changed_photo_is_low_valid() -> None:
    output = e9_like(graded()).copy()
    width = output.shape[1]
    output[:, width // 2 :] = 1.0 - output[:, width // 2 :]
    check, _ = check_model_output(
        original(), output, scene_detector(scene()), FakeSegmenter(scene()), rules()
    )
    assert Failure.LOW_VALID in check.failures
    assert check.valid_share < 0.6
    assert check.frame_ok
