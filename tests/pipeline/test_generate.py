from pathlib import Path

import numpy as np
from PIL import Image

from glowly.models.enums import Region
from glowly.pipeline.generate import AgyGenerator, GenerationRequest, StoredOutput
from glowly.prompts.compose import correction_text
from glowly.prompts.models import Degree
from glowly.providers.base import ProviderStatus
from tests.fixtures.agy import make_fake_agy
from tests.prompts.test_compose import real_prompts, umbrella


def send_copy(tmp_path: Path) -> Path:
    path = tmp_path / "send" / "photo.jpg"
    path.parent.mkdir(parents=True)
    rng = np.random.default_rng(2)
    Image.fromarray((rng.random((48, 64, 3)) * 255).astype(np.uint8)).save(path, "JPEG")
    return path


def request(tmp_path: Path, correction: str | None = None) -> GenerationRequest:
    return GenerationRequest(send_copy(tmp_path), Degree.SUBTLE, correction, True, 2)


def test_stored_output_is_used_once(tmp_path: Path) -> None:
    stored = StoredOutput(tmp_path / "out.jpg")
    first = stored.generate(request(tmp_path))
    assert first.status is ProviderStatus.OK
    assert first.image == tmp_path / "out.jpg"
    assert stored.generate(request(tmp_path / "again")).status is ProviderStatus.NO_OUTPUT


def test_agy_generator_sends_the_correction_and_returns_the_image(tmp_path: Path) -> None:
    prompts = real_prompts()
    correction = correction_text(prompts.edit, [Region.CLOTHES], objects=False)
    agy = make_fake_agy(tmp_path / "bin", "ok")
    generator = AgyGenerator(agy, prompts, umbrella(), tmp_path / "work", 60)
    result = generator.generate(request(tmp_path, correction))
    assert result.status is ProviderStatus.OK
    assert result.image is not None
    assert result.image.is_file()
    task = (tmp_path / "work" / "attempt-2" / "task.txt").read_text(encoding="utf-8")
    assert "The previous attempt changed the clothes." in task
    assert "Do not crop, zoom, pad or reframe the photograph." in task
    assert prompts.edit.degrees[Degree.SUBTLE] in task


def test_agy_generator_reports_the_quota(tmp_path: Path) -> None:
    agy = make_fake_agy(tmp_path / "bin", "quota")
    generator = AgyGenerator(agy, real_prompts(), umbrella(), tmp_path / "work", 60)
    assert generator.generate(request(tmp_path)).status is ProviderStatus.QUOTA_EXHAUSTED
