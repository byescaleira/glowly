from collections import defaultdict
from pathlib import Path

from glowly.catalog.issues import ValidationIssue
from glowly.catalog.loader import Catalog
from glowly.catalog.rules import first_forbidden_phrase
from glowly.guard.names import GuardHit, scan_text, tokenize
from glowly.models.look import CODENAME_PATTERN, Look

PHRASE_FIELDS = ("summary", "prompt_style")
FLAGGED = "<flagged codename>"


def _text_fields(look: Look) -> list[tuple[str, str]]:
    values = {"codename": look.codename, "summary": look.summary}
    if look.prompt_style:
        values["prompt_style"] = look.prompt_style
    if look.variant_of:
        values["variant_of"] = look.variant_of
    return list(values.items())


def _shown(text: str, hashes: frozenset[str]) -> str:
    return FLAGGED if scan_text(text, hashes) else text


def _unique(catalog: Catalog, hashes: frozenset[str]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    by_codename: dict[str, list[Path]] = defaultdict(list)
    by_order: dict[int, list[Path]] = defaultdict(list)
    for look, path in zip(catalog.looks, catalog.files, strict=True):
        by_codename[look.codename].append(path)
        by_order[look.order].append(path)
    for codename, paths in by_codename.items():
        if len(paths) > 1:
            listed = ", ".join(str(path) for path in paths)
            message = f"duplicate codename '{_shown(codename, hashes)}' in {listed}"
            issues.append(ValidationIssue(paths[-1], "codename", message, "rename one of them"))
    for order, paths in by_order.items():
        if len(paths) > 1:
            listed = ", ".join(str(path) for path in paths)
            message = f"duplicate order {order} in {listed}"
            issues.append(ValidationIssue(paths[-1], "order", message, "use a free position"))
    return issues


def _file_name(look: Look, path: Path, hashes: frozenset[str]) -> list[ValidationIssue]:
    if path.stem == look.codename:
        return []
    expected = _shown(look.codename, hashes)
    message = f"file name '{_shown(path.name, hashes)}' must be '{expected}.yaml'"
    hint = f"rename the file to the codename; codenames match {CODENAME_PATTERN}"
    return [ValidationIssue(path, "codename", message, hint)]


def _variant(
    look: Look, path: Path, catalog: Catalog, hashes: frozenset[str]
) -> list[ValidationIssue]:
    if look.variant_of is None:
        return []
    origin = catalog.by_codename(look.variant_of)
    shown = _shown(look.variant_of, hashes)
    if origin is None:
        message = f"variant_of points to unknown look '{shown}'"
        return [ValidationIssue(path, "variant_of", message, "use an existing codename")]
    if origin.variant_of is not None:
        message = f"'{shown}' is itself a variant"
        return [ValidationIssue(path, "variant_of", message, "point to the original look")]
    return []


def _phrases(look: Look, path: Path, phrases: list[list[str]]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for field, text in _text_fields(look):
        if field not in PHRASE_FIELDS:
            continue
        phrase = first_forbidden_phrase(text, phrases)
        if phrase is not None:
            message = f"forbidden phrase '{phrase}'"
            hint = "a look changes light and color only"
            issues.append(ValidationIssue(path, field, message, hint))
    return issues


def _word_position(text: str, hit: GuardHit) -> int:
    tokens = tokenize(text)
    found = (
        index
        for index, token in enumerate(tokens, start=1)
        if (token.line, token.column) == (hit.line, hit.column)
    )
    return next(found, 0)


def _names(look: Look, path: Path, hashes: frozenset[str]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for field, text in _text_fields(look):
        for hit in scan_text(text, hashes, path):
            first = _word_position(text, hit)
            words = f"words {first}-{first + hit.words - 1}" if hit.words > 1 else f"word {first}"
            message = f"possible artist name in look.{field} ({words})"
            hint = "describe the light and color instead"
            issues.append(ValidationIssue(path, field, message, hint))
    return issues


def validate_catalog(
    catalog: Catalog, phrases: list[list[str]], hashes: frozenset[str]
) -> list[ValidationIssue]:
    issues = _unique(catalog, hashes)
    for look, path in zip(catalog.looks, catalog.files, strict=True):
        issues.extend(_file_name(look, path, hashes))
        issues.extend(_variant(look, path, catalog, hashes))
        issues.extend(_phrases(look, path, phrases))
        issues.extend(_names(look, path, hashes))
    return sorted(issues)
