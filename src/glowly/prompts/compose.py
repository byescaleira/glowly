import json
from dataclasses import dataclass
from pathlib import Path
from string import Template

from glowly.catalog.issues import ValidationIssue
from glowly.catalog.loader import load_model
from glowly.catalog.rules import first_forbidden_phrase, load_forbidden_phrases
from glowly.guard.names import scan_text
from glowly.models.enums import Region
from glowly.models.look import Look, LookSpec
from glowly.prompts.models import (
    AgyTask,
    EditPrompt,
    Position,
    Preservation,
    PromptFormat,
    PromptOptions,
    Vocabulary,
)

EDIT_FILE = Path("prompts") / "edit.en.yaml"
TASK_FILE = Path("prompts") / "agy-task.en.yaml"
PRESERVATION_FILE = Path("rules") / "preservation.yaml"


class PromptError(Exception):
    pass


@dataclass(frozen=True)
class Prompts:
    edit: EditPrompt
    preservation: Preservation
    task: AgyTask
    phrases: list[list[str]]


def load_prompts(data_dir: Path) -> tuple[Prompts | None, list[ValidationIssue]]:
    edit, edit_issues = load_model(data_dir / EDIT_FILE, EditPrompt)
    keep, keep_issues = load_model(data_dir / PRESERVATION_FILE, Preservation)
    task, task_issues = load_model(data_dir / TASK_FILE, AgyTask)
    phrases, phrase_issues = load_forbidden_phrases(data_dir)
    issues = sorted(edit_issues + keep_issues + task_issues + phrase_issues)
    if edit is None or keep is None or task is None or issues:
        return None, issues
    return Prompts(edit=edit, preservation=keep, task=task, phrases=phrases), []


def prompt_texts(prompts: Prompts, data_dir: Path) -> list[tuple[Path, str, str]]:
    edit = prompts.edit
    texts = [
        (data_dir / EDIT_FILE, "task", edit.task),
        (data_dir / EDIT_FILE, "roles", edit.roles),
        (data_dir / EDIT_FILE, "look", edit.look),
        (data_dir / EDIT_FILE, "output", edit.output),
        (data_dir / EDIT_FILE, "reminder", edit.reminder),
        (data_dir / TASK_FILE, "template", prompts.task.template),
        (data_dir / TASK_FILE, "aspect", prompts.task.aspect),
    ]
    texts.extend(
        (data_dir / EDIT_FILE, f"degrees.{degree}", text) for degree, text in edit.degrees.items()
    )
    optional = (
        ("correction", edit.correction),
        ("reframe", edit.reframe),
        ("objects", edit.objects),
    )
    texts.extend((data_dir / EDIT_FILE, field, text) for field, text in optional if text)
    texts.extend(
        (data_dir / EDIT_FILE, f"regions.{region}", text) for region, text in edit.regions.items()
    )
    texts.extend(
        (data_dir / PRESERVATION_FILE, f"keep.{index}", text)
        for index, text in enumerate(prompts.preservation.keep)
    )
    return texts


def check_prompt_names(
    prompts: Prompts, data_dir: Path, hashes: frozenset[str]
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for path, field, text in prompt_texts(prompts, data_dir):
        if scan_text(text, hashes):
            message = f"possible artist name in {field}"
            hint = "describe the light and color instead"
            issues.append(ValidationIssue(path, field, message, hint))
    return issues


def _sentence(text: str) -> str:
    stripped = text.strip()
    return stripped if stripped.endswith(".") else f"{stripped}."


def _numeric(spec: LookSpec) -> str:
    tone, balance, color, texture = spec.tone, spec.balance, spec.color, spec.texture
    bands = [
        f"{name} toward hue {shift.hue:.0f} degrees at strength {shift.strength:.2f}"
        for name, shift in (
            ("shadows", balance.shadows),
            ("midtones", balance.midtones),
            ("highlights", balance.highlights),
        )
    ]
    parts = [
        f"Tone: black point {tone.black_point:.2f}, white point {tone.white_point:.2f}, "
        f"contrast {tone.contrast:.2f}, midtone slope {tone.midtone_slope:.2f}, "
        f"{tone.highlight_rolloff.value.replace('_', ' ')} highlight rolloff",
        f"Color: saturation {color.saturation:.2f}; " + "; ".join(bands),
        f"Texture: grain amount {texture.grain.amount:.2f}, grain size {texture.grain.size:.2f}, "
        f"vignette {texture.vignette:.2f}, halation {texture.halation:.2f}",
    ]
    if texture.monochrome:
        parts.append("Black and white")
    return ". ".join(parts)


def look_text(look: Look, vocabulary: Vocabulary) -> str:
    if vocabulary is Vocabulary.NUMERIC:
        return _numeric(look.look)
    return look.prompt_style or look.summary


def compose_prompt(
    prompts: Prompts,
    look: Look,
    options: PromptOptions,
    style_images: int = 0,
) -> str:
    text = look_text(look, options.vocabulary)
    phrase = first_forbidden_phrase(text, prompts.phrases)
    if phrase is not None:
        raise PromptError(f"forbidden phrase '{phrase}' in look {look.codename}")
    edit = prompts.edit
    layer_look = Template(edit.look).substitute(
        look=_sentence(text), degree=edit.degrees[options.degree]
    )
    preservation = "Keep exactly as in photo.jpg: " + "; ".join(prompts.preservation.keep) + "."
    layers: list[tuple[str, str]] = [("task", edit.task)]
    if style_images > 0:
        layers.append(("roles", edit.roles))
    if options.position is not Position.END:
        layers.append(("preservation", preservation))
    layers.extend([("look", layer_look), ("output", edit.output)])
    if options.reframe and edit.reframe:
        layers.append(("reframe", edit.reframe))
    if options.position is Position.END:
        layers.append(("preservation", preservation))
    if options.position is Position.BOTH:
        layers.append(("reminder", edit.reminder))
    if options.correction:
        layers.append(("correction", options.correction))
    if options.format is PromptFormat.JSON:
        return json.dumps(dict(layers), ensure_ascii=False)
    return "\n".join(text for _, text in layers)


def render_task(task: AgyTask, prompt: str, aspect_hint: bool) -> str:
    text = Template(task.template).substitute(
        prompt=prompt, aspect=task.aspect if aspect_hint else ""
    )
    return "\n".join(line for line in text.splitlines() if line.strip())


def _listed(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def correction_text(edit: EditPrompt, regions: list[Region], objects: bool) -> str | None:
    parts: list[str] = []
    named = [
        edit.regions[region] for region in Region if region in regions and region in edit.regions
    ]
    if named and edit.correction:
        parts.append(Template(edit.correction).substitute(failures=_listed(named)))
    if objects and edit.objects:
        parts.append(edit.objects)
    return " ".join(parts) or None
