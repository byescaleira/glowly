from dataclasses import replace
from functools import cache
from pathlib import Path

import numpy as np
import pytest

from glowly.catalog.loader import load_catalog
from glowly.catalog.rules import Rules, load_rules
from glowly.models.enums import Mode
from glowly.models.look import Look
from glowly.pipeline.edit import (
    VISION_MISSING,
    EditError,
    EditRequest,
    Services,
    edit_photo,
)
from glowly.pipeline.generate import AgyGenerator, Generator, StoredOutput
from glowly.prompts.compose import load_prompts
from glowly.prompts.models import Degree
from glowly.providers.base import ProviderStatus
from glowly.vision.image import save_png
from tests.fixtures.agy import make_fake_agy
from tests.pipeline.fakes import FakeGenerator, FakeSegmenter, scene_detector
from tests.vision.synthetic import (
    Scene,
    e9_like,
    local_grade,
    portrait_scene,
    shifted,
    with_hue_shift,
)

DATA = Path(__file__).resolve().parents[2] / "data"
REFRAME = "Do not crop, zoom, pad or reframe the photograph."


@cache
def rules() -> Rules:
    loaded, _ = load_rules(DATA)
    assert loaded is not None
    return loaded


@cache
def umbrella() -> Look:
    catalog, _ = load_catalog(DATA)
    assert catalog is not None
    found = catalog.by_codename("umbrella")
    assert found is not None
    return found


@cache
def scene() -> Scene:
    return portrait_scene(1600, 1200)


@cache
def good() -> np.ndarray:
    return e9_like(local_grade(scene().image))


def photo(tmp_path: Path) -> Path:
    path = tmp_path / "photo.png"
    save_png(scene().image, path)
    return path


def services(
    tmp_path: Path, generator: Generator | None, vision: bool = True, strict: bool = False
) -> Services:
    prompts, _ = load_prompts(DATA)
    assert prompts is not None
    chosen = rules()
    if strict:
        model = chosen.qc.model.model_copy(update={"min_valid_share": 0.85})
        chosen = replace(chosen, qc=chosen.qc.model_copy(update={"model": model}))
    return Services(
        rules=chosen,
        edit_prompt=prompts.edit,
        generator=generator,
        detector=scene_detector(scene()) if vision else None,
        segmenter=FakeSegmenter(scene()) if vision else None,
        workdir=tmp_path / "work",
    )


def request(tmp_path: Path, mode: Mode, attempts: int = 3) -> EditRequest:
    return EditRequest(photo(tmp_path), umbrella(), mode, 0.7, attempts)


def test_parametric_delivers_and_bakes_the_lut(tmp_path: Path) -> None:
    outcome = edit_photo(request(tmp_path, Mode.PARAMETRIC), services(tmp_path, None))
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.final is not None
    assert outcome.final.shape == (1200, 1600, 3)
    assert outcome.lut.size == 33
    assert outcome.model_output is None
    assert outcome.attempts == ()


def test_parametric_without_vision_models_warns(tmp_path: Path) -> None:
    outcome = edit_photo(request(tmp_path, Mode.PARAMETRIC), services(tmp_path, None, vision=False))
    assert outcome.delivered is Mode.PARAMETRIC
    assert "face and region checks skipped; run glowly lab setup" in outcome.warnings


def test_faithful_without_vision_models_stops(tmp_path: Path) -> None:
    generator = FakeGenerator(tmp_path, [good()])
    with pytest.raises(EditError, match=VISION_MISSING):
        edit_photo(request(tmp_path, Mode.FAITHFUL), services(tmp_path, generator, False))


def test_a_drifted_attempt_is_retried_with_the_reframe_phrase(tmp_path: Path) -> None:
    generator = FakeGenerator(tmp_path, [shifted(good(), 0.05), good()])
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), services(tmp_path, generator))
    assert len(outcome.attempts) == 2
    assert generator.requests[1].reframe is True
    assert outcome.delivered is Mode.FAITHFUL
    assert outcome.model_output == tmp_path / "out-2.png"
    assert {item.send_copy for item in generator.requests} == {
        tmp_path / "work" / "send" / "photo.jpg"
    }


def test_always_drifting_falls_back_to_parametric(tmp_path: Path) -> None:
    generator = FakeGenerator(tmp_path, [shifted(good(), 0.05)])
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), services(tmp_path, generator))
    assert len(outcome.attempts) == 3
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.fallback_reason == "all 3 attempts changed the framing"


def test_quota_stops_at_once(tmp_path: Path) -> None:
    generator = FakeGenerator(tmp_path, [ProviderStatus.QUOTA_EXHAUSTED])
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), services(tmp_path, generator))
    assert len(generator.requests) == 1
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.fallback_reason == "the image quota is exhausted"


def test_an_error_is_repeated_once_without_counting(tmp_path: Path) -> None:
    generator = FakeGenerator(tmp_path, [ProviderStatus.ERROR, good()])
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), services(tmp_path, generator))
    assert len(outcome.attempts) == 1
    assert outcome.attempts[0].calls == 2
    assert outcome.delivered is Mode.FAITHFUL


def test_low_valid_attempts_step_the_degree_down_and_use_the_lut(tmp_path: Path) -> None:
    clothes = with_hue_shift(local_grade(scene().image), scene().clothes, 40.0)
    generator = FakeGenerator(tmp_path, [e9_like(clothes)])
    edit = request(tmp_path, Mode.FAITHFUL)
    outcome = edit_photo(edit, services(tmp_path, generator, strict=True))
    assert [item.degree for item in generator.requests] == [
        Degree.MODERATE,
        Degree.SUBTLE,
        Degree.SUBTLE,
    ]
    assert generator.requests[1].correction is not None
    assert "the clothes" in generator.requests[1].correction
    assert outcome.delivered is Mode.LUT
    assert outcome.fallback_reason is not None
    assert "used the global LUT on attempt" in outcome.fallback_reason


def test_a_stored_output_is_used_once(tmp_path: Path) -> None:
    stored = tmp_path / "model.png"
    save_png(shifted(good(), 0.05), stored)
    outcome = edit_photo(
        request(tmp_path, Mode.FAITHFUL, attempts=1), services(tmp_path, StoredOutput(stored))
    )
    assert len(outcome.attempts) == 1
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.fallback_reason == "the attempt changed the framing"
    assert outcome.model_output is None


def agy_services(tmp_path: Path, mode: str) -> Services:
    prompts, _ = load_prompts(DATA)
    assert prompts is not None
    agy = make_fake_agy(tmp_path / "bin", mode)
    generator = AgyGenerator(agy, prompts, umbrella(), tmp_path / "agy-work", 60)
    return services(tmp_path, generator)


def test_the_agy_generator_drifting_is_retried_then_falls_back(tmp_path: Path) -> None:
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), agy_services(tmp_path, "drift"))
    assert len(outcome.attempts) == 3
    assert [item.reframe for item in outcome.attempts] == [False, True, True]
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.fallback_reason == "all 3 attempts changed the framing"
    task = (tmp_path / "agy-work" / "attempt-2" / "task.txt").read_text(encoding="utf-8")
    assert REFRAME in task


def test_the_agy_generator_out_of_quota_falls_back_at_once(tmp_path: Path) -> None:
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), agy_services(tmp_path, "quota"))
    assert len(outcome.attempts) == 1
    assert outcome.delivered is Mode.PARAMETRIC
    assert outcome.fallback_reason == "the image quota is exhausted"


def test_the_agy_generator_ok_is_transferred(tmp_path: Path) -> None:
    outcome = edit_photo(request(tmp_path, Mode.FAITHFUL), agy_services(tmp_path, "ok"))
    assert len(outcome.attempts) == 1
    assert outcome.delivered is Mode.FAITHFUL
    assert outcome.model_output is not None
