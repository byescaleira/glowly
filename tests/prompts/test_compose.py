import json
import shutil
from pathlib import Path

import pytest

from glowly.catalog.loader import load_catalog
from glowly.guard.names import normalize, term_hash
from glowly.models.look import Look
from glowly.prompts.compose import (
    PromptError,
    Prompts,
    check_prompt_names,
    compose_prompt,
    load_prompts,
    look_text,
    render_task,
)
from glowly.prompts.models import Degree, Position, PromptFormat, PromptOptions, Vocabulary
from tests.factories import look_data

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def real_prompts() -> Prompts:
    prompts, issues = load_prompts(DATA)
    assert issues == []
    assert prompts is not None
    return prompts


def umbrella() -> Look:
    catalog, _ = load_catalog(DATA)
    assert catalog is not None
    look = catalog.by_codename("umbrella")
    assert look is not None
    return look


def test_layers_follow_the_default_order() -> None:
    prompts = real_prompts()
    look = umbrella()
    text = compose_prompt(prompts, look, PromptOptions())
    lines = text.split("\n")
    assert lines[0] == prompts.edit.task
    assert lines[1].startswith("Keep exactly as in photo.jpg: each person's face")
    assert lines[2].startswith("Target look: ")
    assert look.prompt_style is not None
    assert look.prompt_style in lines[2]
    assert lines[2].endswith("Apply it at a moderate strength.")
    assert lines[3] == prompts.edit.output
    assert text == compose_prompt(prompts, look, PromptOptions())


def test_positions_formats_and_roles() -> None:
    prompts = real_prompts()
    look = umbrella()
    end = compose_prompt(prompts, look, PromptOptions(position=Position.END)).split("\n")
    assert end[-1].startswith("Keep exactly as in photo.jpg")
    both = compose_prompt(prompts, look, PromptOptions(position=Position.BOTH)).split("\n")
    assert both[1].startswith("Keep exactly")
    assert both[-1] == prompts.edit.reminder
    with_roles = compose_prompt(prompts, look, PromptOptions(), style_images=2).split("\n")
    assert with_roles[1] == prompts.edit.roles
    as_json = json.loads(compose_prompt(prompts, look, PromptOptions(format=PromptFormat.JSON)))
    assert list(as_json) == ["task", "preservation", "look", "output"]
    strong = compose_prompt(prompts, look, PromptOptions(degree=Degree.STRONG))
    assert "Apply it at a strong strength." in strong


def test_numeric_vocabulary_uses_the_numbers() -> None:
    look = umbrella()
    text = look_text(look, Vocabulary.NUMERIC)
    assert text.startswith("Tone: black point ")
    assert f"contrast {look.look.tone.contrast:.2f}" in text
    assert look_text(look, Vocabulary.DESCRIPTIVE) == look.prompt_style


def test_forbidden_phrase_in_the_look_text_is_refused() -> None:
    look = Look.model_validate(look_data(prompt_style="warm light and change the hair color"))
    with pytest.raises(PromptError, match="forbidden phrase 'change the hair'"):
        compose_prompt(real_prompts(), look, PromptOptions())


def test_task_text_wraps_the_prompt() -> None:
    prompts = real_prompts()
    task = render_task(prompts.task, "PROMPT TEXT", aspect_hint=True)
    assert "<instructions>\nPROMPT TEXT\n</instructions>" in task
    assert "out.png" in task
    assert prompts.task.aspect in task
    without = render_task(prompts.task, "PROMPT TEXT", aspect_hint=False)
    assert prompts.task.aspect not in without
    assert "\n\n" not in without


def copy_data(tmp_path: Path) -> Path:
    target = tmp_path / "data"
    shutil.copytree(DATA, target)
    return target


def test_unknown_fields_and_missing_files(tmp_path: Path) -> None:
    data_dir = copy_data(tmp_path)
    edit = data_dir / "prompts" / "edit.en.yaml"
    edit.write_text(edit.read_text("utf-8") + "extra: x\n", "utf-8")
    (data_dir / "rules" / "preservation.yaml").unlink()
    prompts, issues = load_prompts(data_dir)
    assert prompts is None
    messages = [issue.message for issue in issues]
    assert "unknown field 'extra'" in messages
    assert "preservation.yaml is missing" in messages


def test_templates_must_use_their_fields(tmp_path: Path) -> None:
    data_dir = copy_data(tmp_path)
    task = data_dir / "prompts" / "agy-task.en.yaml"
    task.write_text("template: no fields here\naspect: keep it\n", "utf-8")
    _, issues = load_prompts(data_dir)
    assert any("template must use exactly $aspect, $prompt" in issue.message for issue in issues)


def test_names_in_prompt_texts_are_reported_without_the_name(tmp_path: Path) -> None:
    data_dir = copy_data(tmp_path)
    keep = data_dir / "rules" / "preservation.yaml"
    keep.write_text("keep:\n  - the light like Ada Example\n", "utf-8")
    prompts, issues = load_prompts(data_dir)
    assert issues == []
    assert prompts is not None
    found = check_prompt_names(prompts, data_dir, frozenset({term_hash(normalize("Ada Example"))}))
    assert [issue.message for issue in found] == ["possible artist name in keep.0"]
