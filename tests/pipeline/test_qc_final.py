import re
from functools import cache
from pathlib import Path

import cv2
import numpy as np
import pytest

from glowly.catalog.loader import Catalog, load_catalog
from glowly.catalog.rules import Rules, load_rules
from glowly.look.render import render_look
from glowly.look.texture import grain_sigma
from glowly.models.look import Look
from glowly.pipeline.qc import Checkers, FinalContext, ModelReference, check_final
from glowly.vision.oklab import linear_p3_to_srgb, srgb_to_linear_p3, vectorscope_angle
from glowly.vision.working import Original
from tests.pipeline.fakes import FakeSegmenter, original_from, scene_detector
from tests.vision.synthetic import Scene, portrait_scene, with_hue_shift

DATA = Path(__file__).resolve().parents[2] / "data"
SIZE = (1200, 900)


@cache
def rules() -> Rules:
    loaded, _ = load_rules(DATA)
    assert loaded is not None
    return loaded


@cache
def catalog() -> Catalog:
    loaded, _ = load_catalog(DATA)
    assert loaded is not None
    return loaded


@cache
def scene() -> Scene:
    return portrait_scene(*SIZE)


@cache
def original() -> Original:
    return original_from(scene().image)


def context(
    look: Look | None = None, reference: ModelReference | None = None, long_side: int = SIZE[0]
) -> FinalContext:
    sigma = 0.0
    if look is not None:
        sigma = grain_sigma(look.look.texture, long_side, rules().engine.texture)
    return FinalContext(
        rules().qc.final,
        rules().engine.color.skin_line_deg,
        sigma,
        Checkers(scene_detector(scene()), FakeSegmenter(scene())),
        reference,
    )


def look(codename: str) -> Look:
    found = catalog().by_codename(codename)
    assert found is not None
    return found


def skin_angle(linear: np.ndarray) -> float:
    skin = scene().face_skin | scene().body_skin
    return float(np.median(vectorscope_angle(linear_p3_to_srgb(linear)[skin])))


def test_every_look_keeps_the_structure() -> None:
    failed: list[str] = []
    small = original_from(portrait_scene(600, 450).image)
    for item in catalog().looks:
        rendered = render_look(small.linear_p3, item, 1.0, rules().engine)
        check, _ = check_final(small.linear_p3, rendered.final, context(item, long_side=600))
        if not check.structure_ok:
            failed.append(item.codename)
    assert failed == []


def test_grain_passes_and_a_moved_block_fails() -> None:
    umbrella = look("umbrella")
    rendered = render_look(original().linear_p3, umbrella, 1.0, rules().engine)
    check, _ = check_final(original().linear_p3, rendered.final, context(umbrella))
    assert check.structure_ok
    moved = rendered.final.copy()
    height, width = moved.shape[:2]
    side = int(np.sqrt(0.05 * width * height))
    top, left = height // 3, width // 6
    moved[top : top + side, left + 20 : left + side + 20] = rendered.final[
        top : top + side, left : left + side
    ]
    broken, _ = check_final(original().linear_p3, moved, context(umbrella))
    assert not broken.structure_ok


def test_skin_outside_the_line_is_turned_back() -> None:
    skin = scene().face_skin | scene().body_skin
    shifted = srgb_to_linear_p3(with_hue_shift(scene().image, skin, 22.0))
    assert skin_angle(shifted) > 138.0
    check, corrected = check_final(original().linear_p3, shifted, context())
    assert check.skin_corrected
    assert "skin corrected" in check.warnings
    assert skin_angle(corrected) <= 133.5
    near = srgb_to_linear_p3(with_hue_shift(scene().image, skin, 2.0))
    still, unchanged = check_final(original().linear_p3, near, context())
    assert not still.skin_corrected
    assert np.array_equal(unchanged, near)


def test_new_clipped_highlights_are_rolled_off() -> None:
    bright = original().linear_p3.copy()
    height, width = bright.shape[:2]
    side = int(np.sqrt(0.03 * width * height))
    bright[50 : 50 + side, 50 : 50 + side] = 1.2
    check, corrected = check_final(original().linear_p3, bright, context())
    assert check.highlights_corrected
    before = (linear_p3_to_srgb(original().linear_p3) >= 0.996).any(axis=-1)
    after = (linear_p3_to_srgb(corrected) >= 0.996).any(axis=-1) & ~before
    assert float(after.mean()) <= 0.01


def test_a_look_far_from_the_model_only_warns() -> None:
    final = original().linear_p3
    model = linear_p3_to_srgb(final).copy()
    model[..., 0] = np.clip(model[..., 0] + 0.08, 0.0, 1.0)
    valid = np.ones(model.shape[:2], dtype=np.bool_)
    model_rules = rules().qc.model
    reference = ModelReference(model, valid, model_rules.coarse_long_side, model_rules.coarse_blur)
    check, _ = check_final(original().linear_p3, final, context(reference=reference))
    assert check.structure_ok
    assert check.look_delta_e is not None
    assert check.look_delta_e > 4.0
    pattern = r"look is \d+\.\d ΔE from the model output \(limit 4\)"
    assert any(re.fullmatch(pattern, warning) for warning in check.warnings)


def test_missing_checkers_are_listed() -> None:
    bare = FinalContext(rules().qc.final, 123.0, 0.0, Checkers(None, None))
    check, _ = check_final(original().linear_p3, original().linear_p3, bare)
    assert check.structure_ok
    assert check.skipped == ("faces", "regions")


@pytest.mark.parametrize("size", [(64, 48)])
def test_tiny_images_still_check(size: tuple[int, int]) -> None:
    image = cv2.resize(scene().image, size, interpolation=cv2.INTER_AREA)
    tiny = srgb_to_linear_p3(np.asarray(image, dtype=np.float32))
    bare = FinalContext(rules().qc.final, 123.0, 0.0, Checkers(None, None))
    check, _ = check_final(tiny, tiny, bare)
    assert check.structure_ok
