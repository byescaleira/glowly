from pathlib import Path

import pytest
from pydantic import ValidationError

from glowly.catalog.issues import (
    ValidationIssue,
    field_bounds,
    format_range,
    issues_from_validation_error,
)
from glowly.models.look import Look
from tests.factories import look_data


def _issues(data: dict[str, object]) -> list[ValidationIssue]:
    with pytest.raises(ValidationError) as caught:
        Look.model_validate(data)
    return issues_from_validation_error(Path("data/looks/alpha.yaml"), caught.value, Look)


def test_range_error_names_the_field_and_the_range() -> None:
    data = look_data()
    data["look"]["tone"]["contrast"] = 1.4
    [issue] = _issues(data)
    assert issue.path == Path("data/looks/alpha.yaml")
    assert issue.field == "look.tone.contrast"
    assert "0..1" in issue.message
    assert issue.hint == "use a value in 0..1"


def test_unknown_field_message() -> None:
    [issue] = _issues(look_data(inspired_by="someone"))
    assert issue.message == "unknown field 'inspired_by'"


def test_pattern_message_quotes_the_pattern() -> None:
    [issue] = _issues(look_data(codename="Neon_Night"))
    assert issue.field == "codename"
    assert "^[a-z][a-z0-9-]{2,23}$" in issue.message


def test_missing_field_message() -> None:
    data = look_data()
    del data["summary"]
    [issue] = _issues(data)
    assert issue.field == "summary"
    assert issue.message == "required field is missing"


def test_bounds_walk_dicts_and_tuples() -> None:
    assert field_bounds(Look, ("look", "color", "bands", "green", "sat")) == (0.0, 2.0)
    assert field_bounds(Look, ("look", "tone", "white_point")) == (0.75, 1.0)
    assert field_bounds(Look, ("look", "color", "palette", 0, "a")) == (-0.5, 0.5)
    assert field_bounds(Look, ("nope",)) == (None, None)


def test_format_range() -> None:
    assert format_range(0.0, 1.0) == "0..1"
    assert format_range(0.75, None) == "0.75.."
