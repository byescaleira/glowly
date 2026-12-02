from dataclasses import dataclass
from pathlib import Path
from types import NoneType, UnionType
from typing import Union, get_args, get_origin

from annotated_types import Ge, Gt, Le, Lt
from pydantic import BaseModel, ValidationError

from glowly.models.look import MULTILINE_TEXT_PATTERN, PLAIN_TEXT_PATTERN

RANGE_ERRORS = frozenset(
    {"greater_than_equal", "less_than_equal", "greater_than", "less_than"},
)
SHOWN_LENGTH = 80
TEXT_PATTERNS = frozenset({PLAIN_TEXT_PATTERN, MULTILINE_TEXT_PATTERN})
CONTROL_CHARACTERS = {code: f"\\x{code:02x}" for code in (*range(0x20), *range(0x7F, 0xA0))}


@dataclass(frozen=True, order=True)
class ValidationIssue:
    path: Path
    field: str
    message: str
    hint: str = ""


def printable(text: str) -> str:
    return text.translate(CONTROL_CHARACTERS)


def shown_value(value: object) -> str:
    text = printable(str(value))
    if len(text) <= SHOWN_LENGTH:
        return text
    return f"{text[: SHOWN_LENGTH - 3]}..."


def _strip_optional(annotation: object) -> object:
    if get_origin(annotation) in (Union, UnionType):
        members = [arg for arg in get_args(annotation) if arg is not NoneType]
        if len(members) == 1:
            return members[0]
    return annotation


def _bounds(metadata: list[object]) -> tuple[float | None, float | None]:
    low: float | None = None
    high: float | None = None
    for item in metadata:
        if isinstance(item, Ge):
            low = float(str(item.ge))
        elif isinstance(item, Gt):
            low = float(str(item.gt))
        elif isinstance(item, Le):
            high = float(str(item.le))
        elif isinstance(item, Lt):
            high = float(str(item.lt))
    return low, high


def field_bounds(
    model: type[BaseModel], loc: tuple[int | str, ...]
) -> tuple[float | None, float | None]:
    current: object = model
    metadata: list[object] = []
    for part in loc:
        current = _strip_optional(current)
        if isinstance(current, type) and issubclass(current, BaseModel):
            info = current.model_fields.get(str(part))
            if info is None:
                return None, None
            current = info.annotation
            metadata = list(info.metadata)
            continue
        origin = get_origin(current)
        if origin is dict:
            current = get_args(current)[1]
        elif origin is tuple:
            current = get_args(current)[0]
        else:
            return None, None
        metadata = []
    return _bounds(metadata)


def format_range(low: float | None, high: float | None) -> str:
    left = "" if low is None else f"{low:g}"
    right = "" if high is None else f"{high:g}"
    return f"{left}..{right}"


def _message(
    model: type[BaseModel], kind: str, loc: tuple[int | str, ...], received: object, pattern: str
) -> tuple[str, str]:
    if kind == "extra_forbidden":
        name = shown_value(loc[-1]) if loc else "?"
        return (
            f"unknown field '{name}'",
            "remove it; the allowed fields are in data/schema/look.schema.json",
        )
    if kind in RANGE_ERRORS:
        allowed = format_range(*field_bounds(model, loc))
        return (
            f"value {shown_value(received)} is out of range {allowed}",
            f"use a value in {allowed}",
        )
    if kind == "string_pattern_mismatch" and pattern in TEXT_PATTERNS:
        return (
            "text has a control character",
            "remove tabs, line breaks and other control characters",
        )
    if kind == "string_pattern_mismatch":
        message = f"'{shown_value(received)}' must match {pattern}"
        return message, "use lowercase letters, digits and hyphens"
    if kind == "missing":
        return "required field is missing", "add it; see data/schema/look.schema.json"
    return "", ""


def issues_from_validation_error(
    path: Path, error: ValidationError, model: type[BaseModel]
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for detail in error.errors():
        loc = tuple(detail["loc"])
        field = shown_value(".".join(str(part) for part in loc)) or "<root>"
        context = detail.get("ctx") or {}
        pattern = str(context.get("pattern", ""))
        received: object = detail.get("input")
        message, hint = _message(model, detail["type"], loc, received, pattern)
        if not message:
            message = printable(detail["msg"])
        issues.append(ValidationIssue(path=path, field=field, message=message, hint=hint))
    return issues
