from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from glowly.catalog.issues import ValidationIssue
from glowly.catalog.loader import read_yaml
from glowly.guard.names import normalize

FORBIDDEN_PHRASES_FILE = Path("rules") / "forbidden-phrases.yaml"


class ForbiddenPhrases(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    phrases: list[str]


def load_forbidden_phrases(data_dir: Path) -> tuple[list[list[str]], list[ValidationIssue]]:
    path = data_dir / FORBIDDEN_PHRASES_FILE
    if not path.is_file():
        return [], [ValidationIssue(path, "<file>", "forbidden phrases file is missing", "")]
    raw, issues = read_yaml(path)
    if issues:
        return [], issues
    try:
        rules = ForbiddenPhrases.model_validate(raw)
    except ValidationError:
        return [], [ValidationIssue(path, "phrases", "expected a 'phrases' list", "")]
    found = [normalize(item) for item in rules.phrases]
    return [words for words in found if words], []


def contains_phrase(text: str, phrase: list[str]) -> bool:
    words = normalize(text)
    size = len(phrase)
    return any(words[start : start + size] == phrase for start in range(len(words) - size + 1))


def first_forbidden_phrase(text: str, phrases: list[list[str]]) -> str | None:
    for phrase in phrases:
        if contains_phrase(text, phrase):
            return " ".join(phrase)
    return None
