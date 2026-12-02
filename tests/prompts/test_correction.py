import json
import shutil
from pathlib import Path

from glowly.guard.names import normalize, term_hash
from glowly.models.enums import Region
from glowly.prompts.compose import check_prompt_names, compose_prompt, correction_text, load_prompts
from glowly.prompts.models import PromptFormat, PromptOptions
from tests.prompts.test_compose import DATA, real_prompts, umbrella

REFRAME = "Do not crop, zoom, pad or reframe the photograph."
OBJECTS = "Do not add or remove any object."


def test_correction_names_the_regions_in_a_fixed_order() -> None:
    edit = real_prompts().edit
    clothes = correction_text(edit, [Region.CLOTHES], objects=False)
    assert clothes == (
        "The previous attempt changed the clothes. Keep those regions exactly as in photo.jpg."
    )
    both = correction_text(edit, [Region.CLOTHES, Region.FACE], objects=False)
    assert both is not None
    assert both.startswith("The previous attempt changed the faces and the clothes.")
    three = correction_text(edit, [Region.BODY, Region.HAIR, Region.FACE], objects=True)
    assert three is not None
    assert "the faces, the hair and the body shape" in three
    assert three.endswith(OBJECTS)
    assert correction_text(edit, [], objects=True) == OBJECTS
    assert correction_text(edit, [], objects=False) is None


def test_reframe_follows_the_output_layer_and_the_correction_comes_last() -> None:
    prompts = real_prompts()
    correction = correction_text(prompts.edit, [Region.CLOTHES], objects=False)
    options = PromptOptions(correction=correction, reframe=True)
    text = compose_prompt(prompts, umbrella(), options)
    lines = text.splitlines()
    assert lines[lines.index(prompts.edit.output) + 1] == REFRAME
    assert lines[-1] == correction
    plain = compose_prompt(prompts, umbrella(), PromptOptions())
    assert REFRAME not in plain
    as_json = json.loads(
        compose_prompt(
            prompts,
            umbrella(),
            PromptOptions(format=PromptFormat.JSON, correction=correction, reframe=True),
        )
    )
    assert list(as_json) == ["task", "preservation", "look", "output", "reframe", "correction"]


def test_names_in_correction_phrases_are_reported(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(DATA / "prompts", data_dir / "prompts")
    shutil.copytree(DATA / "rules", data_dir / "rules")
    edit = data_dir / "prompts" / "edit.en.yaml"
    text = edit.read_text(encoding="utf-8").replace("the clothes", "the Zorblax Quentaro clothes")
    edit.write_text(text, encoding="utf-8")
    prompts, issues = load_prompts(data_dir)
    assert issues == []
    assert prompts is not None
    hashes = frozenset({term_hash(normalize("Zorblax Quentaro"))})
    found = check_prompt_names(prompts, data_dir, hashes)
    assert [issue.field for issue in found] == ["regions.clothes"]
    assert "Zorblax" not in found[0].message
