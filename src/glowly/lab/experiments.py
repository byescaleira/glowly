import re
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, StringConstraints, ValidationError, model_validator

from glowly.catalog.issues import ValidationIssue, issues_from_validation_error
from glowly.catalog.loader import read_yaml
from glowly.models.look import PLAIN_TEXT_PATTERN, Codename, Frozen, Unit
from glowly.prompts.models import PromptOptions

EXPERIMENT_ID = r"^e[0-9]{1,2}$"
VARIANT_NAME = r"^[a-z0-9][a-z0-9-]{0,23}$"
VERDICT_LINE = re.compile(r"^- \*\*Verdict:\*\* `([a-z]+)`$", re.MULTILINE)
READY = "ready"
SERVES = "serves"

Text = Annotated[str, StringConstraints(min_length=1, max_length=200, pattern=PLAIN_TEXT_PATTERN)]


class Metric(StrEnum):
    ALIGNED = "aligned"
    FRAME_OK = "frame_ok"
    ASPECT_DELTA_PCT = "aspect_delta_pct"
    OUT_LONG_SIDE = "out_long_side"
    DELTA_E = "delta_e"
    SSIM_GRADIENT = "ssim_gradient"
    FOREIGN_TOOLS = "foreign_tools"
    UNEXPECTED_FILES = "unexpected_files"
    FACE_NME = "face_nme"
    FACE_BLENDSHAPE_MAX = "face_blendshape_max"
    SECONDS = "seconds"


class Comparator(StrEnum):
    LE = "le"
    GE = "ge"
    EQ = "eq"


class Criterion(Frozen):
    name: Annotated[str, StringConstraints(pattern=VARIANT_NAME)]
    metric: Metric
    comparator: Comparator
    threshold: float
    min_share: Unit
    blocking: bool = True

    def passes(self, value: float | None) -> bool:
        if value is None:
            return False
        if self.comparator is Comparator.LE:
            return value <= self.threshold
        if self.comparator is Comparator.GE:
            return value >= self.threshold
        return value == self.threshold


class PhotoSelection(Frozen):
    limit: Annotated[int, Field(ge=1, le=40)]
    prefer_small: bool = False


class Variant(Frozen):
    name: Annotated[str, StringConstraints(pattern=VARIANT_NAME)]
    send_long_side: Annotated[int, Field(ge=512, le=4096)] = 2048
    prompt: PromptOptions = PromptOptions()
    style_images: Annotated[int, Field(ge=0, le=3)] = 0


class Experiment(Frozen):
    id: Annotated[str, StringConstraints(pattern=EXPERIMENT_ID)]
    question: Text
    looks: Annotated[tuple[Codename, ...], Field(min_length=1)]
    photos: PhotoSelection
    variants: Annotated[tuple[Variant, ...], Field(min_length=1)]
    repetitions: Annotated[int, Field(ge=1, le=5)] = 1
    criteria: Annotated[tuple[Criterion, ...], Field(min_length=1)]
    after: tuple[Annotated[str, StringConstraints(pattern=EXPERIMENT_ID)], ...] = ()
    requires: Text | None = None
    min_completed_share: Unit = 2 / 3

    @model_validator(mode="after")
    def _unique_names(self) -> Self:
        groups = {
            "variant names": [variant.name for variant in self.variants],
            "looks": list(self.looks),
            "criteria names": [criterion.name for criterion in self.criteria],
        }
        for label, names in groups.items():
            if len(set(names)) != len(names):
                raise ValueError(f"{label} must be unique")
        return self

    @property
    def planned_tasks(self) -> int:
        return self.photos.limit * len(self.looks) * len(self.variants) * self.repetitions


def _read(path: Path) -> tuple[Experiment | None, list[ValidationIssue]]:
    raw, issues = read_yaml(path)
    if issues:
        return None, issues
    try:
        experiment = Experiment.model_validate(raw)
    except ValidationError as error:
        return None, issues_from_validation_error(path, error, Experiment)
    if experiment.id != path.stem:
        message = f"id '{experiment.id}' must match the file name '{path.stem}'"
        return None, [ValidationIssue(path, "id", message, "rename the file or the id")]
    return experiment, []


def load_experiments(folder: Path) -> tuple[list[Experiment], list[ValidationIssue]]:
    if not folder.is_dir():
        return [], [ValidationIssue(folder, "<folder>", "lab/experiments is missing", "")]
    experiments: list[Experiment] = []
    issues: list[ValidationIssue] = []
    for path in sorted(folder.glob("*.yaml")):
        experiment, found = _read(path)
        issues.extend(found)
        if experiment is not None:
            experiments.append(experiment)
    experiments.sort(key=lambda item: int(item.id[1:]))
    return experiments, sorted(issues)


def recorded_verdict(results_dir: Path, experiment_id: str) -> str | None:
    path = results_dir / f"{experiment_id}.md"
    if not path.is_file():
        return None
    match = VERDICT_LINE.search(path.read_text(encoding="utf-8"))
    return match.group(1) if match else None


def experiment_status(experiment: Experiment, results_dir: Path) -> str:
    if experiment.requires:
        return f"requires {experiment.requires}"
    for previous in experiment.after:
        if recorded_verdict(results_dir, previous) != SERVES:
            return f"after {previous}"
    return READY
