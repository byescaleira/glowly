import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from glowly import cli
from glowly.cli import app
from glowly.pipeline.edit import EditOutcome, EditRequest, Services
from glowly.vision.image import save_png
from tests.pipeline.fakes import FakeDetector, FakeSegmenter, scene_detector
from tests.vision.synthetic import e9_like, local_grade, portrait_scene, shifted

WIDE = {"COLUMNS": "240", "NO_COLOR": "1"}
runner = CliRunner()
SCENE = portrait_scene(480, 360)
DATA = Path(__file__).resolve().parents[1] / "data"


def invoke(*args: str) -> Result:
    return runner.invoke(app, list(args), env=WIDE)


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("GLOWLY_DATA_DIR", str(DATA))
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GLOWLY_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("GLOWLY_STATE_DIR", str(tmp_path / "state"))
    photo = tmp_path / "foto.png"
    save_png(SCENE.image, photo)
    return photo


def test_usage_errors(folders: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    missing = invoke("edit", "nada.jpg", "--look", "umbrella")
    assert missing.exit_code == 2
    assert "nada.jpg does not exist" in missing.output
    unknown = invoke("edit", str(folders), "--look", "foo")
    assert unknown.exit_code == 1
    assert "unknown look 'foo'" in unknown.output
    faithful = invoke("edit", str(folders), "--look", "umbrella", "--mode", "faithful")
    assert faithful.exit_code == 2
    assert "faithful and lut need --from-model <file> in this version" in faithful.output
    strong = invoke("edit", str(folders), "--look", "umbrella", "--intensity", "1.5")
    assert strong.exit_code == 2


def test_parametric_without_vision_models(folders: Path, tmp_path: Path) -> None:
    result = invoke("edit", str(folders), "--look", "umbrella")
    assert result.exit_code == 0, result.output
    assert "face and region checks skipped; run glowly lab setup" in result.output
    day = next((tmp_path / "out").iterdir())
    assert (day / "foto-glowly-umbrella.jpg").is_file()
    report = json.loads((day / "foto-glowly-umbrella.report.json").read_text())
    assert report["final_check"]["skipped"] == ["faces", "regions"]


def test_faithful_needs_the_vision_models(folders: Path, tmp_path: Path) -> None:
    model = tmp_path / "model.png"
    save_png(e9_like(local_grade(SCENE.image), long_side=360), model)
    result = invoke(
        "edit", str(folders), "--look", "umbrella", "--mode", "faithful", "--from-model", str(model)
    )
    assert result.exit_code == 1
    assert "vision models missing; run glowly lab setup" in result.output


def test_a_shifted_stored_output_falls_back_once(
    folders: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def detector(_: Path) -> FakeDetector:
        return scene_detector(SCENE)

    def segmenter(_: Path) -> FakeSegmenter:
        return FakeSegmenter(SCENE)

    def ready(_: Path) -> bool:
        return True

    monkeypatch.setattr(cli, "face_model_ready", ready)
    monkeypatch.setattr(cli, "segmenter_model_ready", ready)
    monkeypatch.setattr(cli, "FaceDetector", detector)
    monkeypatch.setattr(cli, "Segmenter", segmenter)
    model = tmp_path / "model.png"
    save_png(shifted(e9_like(local_grade(SCENE.image), long_side=360), 0.05), model)
    result = invoke(
        "edit", str(folders), "--look", "umbrella", "--mode", "faithful", "--from-model", str(model)
    )
    assert result.exit_code == 0, result.output
    assert "faithful -> parametric" in result.output
    assert "the attempt changed the framing" in result.output
    day = next((tmp_path / "out").iterdir())
    report = json.loads((day / "foto-glowly-umbrella.report.json").read_text())
    assert len(report["attempts"]) == 1
    assert report["fallback"] == "the attempt changed the framing"


def test_setup_lists_both_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    result = runner.invoke(app, ["lab", "setup"], input="n\n", env=WIDE)
    assert result.exit_code == 0
    assert "face model: https://huggingface.co/" in result.output
    assert "(3,758,596 bytes)" in result.output
    assert "segmenter model: https://huggingface.co/" in result.output
    assert "(16,371,837 bytes)" in result.output
    assert "cancelled" in result.output


def test_a_failed_identity_check_writes_nothing_but_the_report(
    folders: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = cli.edit_photo

    def broken(request: EditRequest, services: Services) -> EditOutcome:
        return replace(real(request, services), final=None, delivered=None)

    monkeypatch.setattr(cli, "edit_photo", broken)
    result = invoke("edit", str(folders), "--look", "umbrella")
    assert result.exit_code == 1
    message = (
        "the edit failed the identity check; nothing was written and the original is untouched"
    )
    assert message in " ".join(result.output.split())
    day = next((tmp_path / "out").iterdir())
    assert [path.name for path in day.iterdir()] == ["foto-glowly-umbrella.report.json"]
