import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from glowly.catalog.issues import ValidationIssue, issues_from_validation_error
from glowly.models.look import Look
from glowly.paths import VERSION_FILE

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
LOOKS_FOLDER = "looks"
MAX_YAML_BYTES = 64 * 1024


@dataclass(frozen=True)
class Catalog:
    data_version: str
    looks: tuple[Look, ...]
    files: tuple[Path, ...]

    def by_codename(self, codename: str) -> Look | None:
        return next((look for look in self.looks if look.codename == codename), None)

    def file_for(self, codename: str) -> Path | None:
        for look, path in zip(self.looks, self.files, strict=True):
            if look.codename == codename:
                return path
        return None


def read_data_version(data_dir: Path) -> tuple[str, list[ValidationIssue]]:
    path = data_dir / VERSION_FILE
    if not path.is_file():
        return "", [ValidationIssue(path, "<file>", "data/VERSION is missing", "add a SemVer line")]
    version = path.read_text(encoding="utf-8").strip()
    if not SEMVER.match(version):
        message = f"'{version}' is not a SemVer version"
        return "", [ValidationIssue(path, "<file>", message, "use MAJOR.MINOR.PATCH")]
    return version, []


def read_yaml(path: Path) -> tuple[object, list[ValidationIssue]]:
    if path.stat().st_size > MAX_YAML_BYTES:
        hint = "keep each data file under 64 KiB"
        return None, [ValidationIssue(path, "<file>", "file is larger than 64 KiB", hint)]
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None, [ValidationIssue(path, "<file>", "file is not UTF-8", "save it as UTF-8")]
    try:
        return yaml.safe_load(text), []
    except (yaml.YAMLError, ValueError) as error:
        mark = getattr(error, "problem_mark", None)
        line = f" at line {mark.line + 1}" if isinstance(mark, yaml.Mark) else ""
        return None, [ValidationIssue(path, "<file>", f"invalid YAML{line}", "fix the syntax")]


def load_model[M: BaseModel](path: Path, model: type[M]) -> tuple[M | None, list[ValidationIssue]]:
    if not path.is_file():
        name = path.name
        return None, [ValidationIssue(path, "<file>", f"{name} is missing", "restore it from git")]
    raw, issues = read_yaml(path)
    if issues:
        return None, issues
    try:
        return model.model_validate(raw), []
    except ValidationError as error:
        return None, issues_from_validation_error(path, error, model)


def read_look(path: Path) -> tuple[Look | None, list[ValidationIssue]]:
    raw, issues = read_yaml(path)
    if issues:
        return None, issues
    if not isinstance(raw, dict):
        return None, [ValidationIssue(path, "<file>", "a look must be a mapping", "")]
    try:
        return Look.model_validate(raw), []
    except ValidationError as error:
        return None, issues_from_validation_error(path, error, Look)


def load_catalog(data_dir: Path) -> tuple[Catalog | None, list[ValidationIssue]]:
    version, issues = read_data_version(data_dir)
    folder = data_dir / LOOKS_FOLDER
    if not folder.is_dir():
        issues.append(ValidationIssue(folder, "<folder>", "data/looks is missing", ""))
        return None, sorted(issues)
    loaded: list[tuple[Look, Path]] = []
    for path in sorted(folder.glob("*.yaml")):
        look, look_issues = read_look(path)
        issues.extend(look_issues)
        if look is not None:
            loaded.append((look, path))
    if issues:
        return None, sorted(issues)
    loaded.sort(key=lambda item: (item[0].order, item[0].codename))
    catalog = Catalog(
        data_version=version,
        looks=tuple(look for look, _ in loaded),
        files=tuple(path for _, path in loaded),
    )
    return catalog, []
