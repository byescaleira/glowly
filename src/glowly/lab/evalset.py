import re
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

from pydantic import ValidationError

from glowly.catalog.issues import ValidationIssue, issues_from_validation_error
from glowly.catalog.loader import read_yaml
from glowly.models.labels import Labels

PHOTO_ID = re.compile(r"^\d{2}-([a-z_]+)-([a-z_]+)$")
PHOTO_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".webp"})
LABELS_FILE = "labels.yaml"
ID_HINT = "rename it like 07-medium-street_night (see docs/eval-set.md)"


@dataclass(frozen=True)
class EvalPhoto:
    id: str
    path: Path
    labels: Labels


def _photo_files(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.stem == "photo" and path.suffix.lower() in PHOTO_SUFFIXES
    )


def _read_labels(path: Path) -> tuple[Labels | None, list[ValidationIssue]]:
    if not path.is_file():
        return None, [ValidationIssue(path, "<file>", "labels.yaml is missing", ID_HINT)]
    raw, issues = read_yaml(path)
    if issues:
        return None, issues
    if not isinstance(raw, dict):
        return None, [ValidationIssue(path, "<file>", "labels must be a mapping", "")]
    try:
        return Labels.model_validate(raw), []
    except ValidationError as error:
        return None, issues_from_validation_error(path, error, Labels)


def _read_photo(folder: Path) -> tuple[EvalPhoto | None, list[ValidationIssue]]:
    match = PHOTO_ID.match(folder.name)
    if match is None:
        message = "folder name must match NN-<framing>-<scene>"
        return None, [ValidationIssue(folder, "<folder>", message, ID_HINT)]
    photos = _photo_files(folder)
    if len(photos) != 1:
        message = "expected exactly one photo (photo.jpg, photo.heic, photo.png, photo.tiff)"
        return None, [ValidationIssue(folder, "<folder>", message, "keep one photo file")]
    labels, issues = _read_labels(folder / LABELS_FILE)
    if labels is None:
        return None, issues
    framing, scene = match.groups()
    if (framing, scene) != (labels.framing.value, labels.scene_type.value):
        labelled = f"{labels.framing}/{labels.scene_type}"
        message = f"folder name says {framing}/{scene} but labels say {labelled}"
        return None, [ValidationIssue(folder / LABELS_FILE, "framing", message, ID_HINT)]
    return EvalPhoto(id=folder.name, path=photos[0], labels=labels), []


def load_eval_set(folder: Path) -> tuple[list[EvalPhoto], list[ValidationIssue]]:
    if not folder.is_dir():
        hint = "create it and add photos as described in docs/eval-set.md"
        return [], [ValidationIssue(folder, "<folder>", "evaluation folder is missing", hint)]
    photos: list[EvalPhoto] = []
    issues: list[ValidationIssue] = []
    for entry in sorted(folder.iterdir()):
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        photo, photo_issues = _read_photo(entry)
        issues.extend(photo_issues)
        if photo is not None:
            photos.append(photo)
    return photos, sorted(issues)


def select_photos(
    photos: list[EvalPhoto], limit: int, small_ids: frozenset[str]
) -> list[EvalPhoto]:
    groups: dict[str, list[EvalPhoto]] = {}
    for photo in sorted(photos, key=lambda item: item.id):
        groups.setdefault(photo.labels.framing.value, []).append(photo)
    ordered = [group for _, group in sorted(groups.items())]
    rotation = [photo for row in zip_longest(*ordered) for photo in row if photo is not None]
    chosen = rotation[:limit]
    small = [photo for photo in rotation if photo.id in small_ids]
    if small and chosen and not any(photo.id in small_ids for photo in chosen):
        chosen[-1] = small[0]
    return sorted(chosen, key=lambda item: item.id)
