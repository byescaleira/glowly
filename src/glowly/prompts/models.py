from enum import StrEnum
from string import Template
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from glowly.models.enums import Region
from glowly.models.look import MULTILINE_TEXT_PATTERN, PLAIN_TEXT_PATTERN, Frozen

Line = Annotated[str, StringConstraints(min_length=1, max_length=600, pattern=PLAIN_TEXT_PATTERN)]
Block = Annotated[
    str, StringConstraints(min_length=1, max_length=4000, pattern=MULTILINE_TEXT_PATTERN)
]


class Position(StrEnum):
    START = "start"
    END = "end"
    BOTH = "both"


class PromptFormat(StrEnum):
    PROSE = "prose"
    JSON = "json"


class Vocabulary(StrEnum):
    DESCRIPTIVE = "descriptive"
    NUMERIC = "numeric"


class Degree(StrEnum):
    SUBTLE = "subtle"
    MODERATE = "moderate"
    STRONG = "strong"


def _require_fields(text: str, expected: set[str], name: str) -> None:
    template = Template(text)
    if not template.is_valid() or set(template.get_identifiers()) != expected:
        fields = ", ".join(f"${field}" for field in sorted(expected))
        raise ValueError(f"{name} must use exactly {fields}")


class EditPrompt(Frozen):
    task: Line
    roles: Line
    look: Line
    output: Line
    reminder: Line
    degrees: dict[Degree, Line]
    correction: Line | None = None
    reframe: Line | None = None
    objects: Line | None = None
    regions: dict[Region, Line] = Field(default_factory=dict[Region, Line])

    @model_validator(mode="after")
    def _check(self) -> Self:
        _require_fields(self.look, {"look", "degree"}, "look")
        if set(self.degrees) != set(Degree):
            raise ValueError("degrees must define subtle, moderate and strong")
        if self.correction is not None:
            _require_fields(self.correction, {"failures"}, "correction")
            if set(self.regions) != set(Region):
                raise ValueError("regions must define face, hair, clothes and body")
        return self


class Preservation(Frozen):
    keep: Annotated[tuple[Line, ...], Field(min_length=1)]


class AgyTask(Frozen):
    template: Block
    aspect: Line

    @model_validator(mode="after")
    def _check(self) -> Self:
        _require_fields(self.template, {"prompt", "aspect"}, "template")
        return self


class PromptOptions(Frozen):
    position: Position = Position.START
    format: PromptFormat = PromptFormat.PROSE
    vocabulary: Vocabulary = Vocabulary.DESCRIPTIVE
    degree: Degree = Degree.MODERATE
    aspect_hint: bool = True
    reframe: bool = False
    correction: Line | None = None
