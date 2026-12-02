import os
import re
import shutil
import stat
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote

MAX_ARTIFACT_BYTES = 50 * 1024 * 1024
CONVERSATION_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ARTIFACT_NAME = re.compile(r"[\w-][\w.-]*\.(?:jpe?g|png|webp)", re.IGNORECASE)
FILE_URI = re.compile(r"file://[^\s`'\"<>()\[\]]+")
FILE_PREFIX = "file://"
SUBAGENT_RECORDS = (".system_generated", "subagents")
COPY_CHUNK = 1024 * 1024


class CopyError(ValueError):
    pass


def brain_dir() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def conversation_ids(values: Iterable[str]) -> list[str]:
    return sorted({value for value in values if CONVERSATION_ID.fullmatch(value)})


def existing_conversations() -> set[str]:
    brain = brain_dir()
    if not brain.is_dir():
        return set()
    return {entry.name for entry in brain.iterdir() if CONVERSATION_ID.fullmatch(entry.name)}


def subagents_of(conversation: str) -> list[str]:
    if not CONVERSATION_ID.fullmatch(conversation):
        return []
    records = brain_dir() / conversation
    for part in SUBAGENT_RECORDS:
        records = records / part
    if records.is_symlink() or not records.is_dir():
        return []
    return conversation_ids(entry.stem for entry in records.iterdir() if entry.suffix == ".json")


def _cited_names(text: str, brain: Path) -> set[str]:
    cited = (Path(unquote(uri[len(FILE_PREFIX) :])) for uri in FILE_URI.findall(text))
    return {
        path.name
        for path in cited
        if path.parent.parent == brain and ARTIFACT_NAME.fullmatch(path.name)
    }


def _candidate(path: Path, brain: Path, since: float) -> tuple[float, Path] | None:
    try:
        info = path.lstat()
        parent = path.parent.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if parent != brain.resolve() / path.parent.name or not stat.S_ISREG(info.st_mode):
        return None
    if not 0 < info.st_size <= MAX_ARTIFACT_BYTES or info.st_mtime < since:
        return None
    return info.st_mtime, path


def find_artifact(text: str, conversations: Iterable[str], since: float) -> Path | None:
    brain = brain_dir()
    names = _cited_names(text, brain)
    found = [
        candidate
        for conversation in conversation_ids(conversations)
        for name in names
        if (candidate := _candidate(brain / conversation / name, brain, since)) is not None
    ]
    return max(found)[1] if found else None


def copy_regular(source: Path, target: Path, limit: int) -> None:
    try:
        handle = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise CopyError(f"{source.name} must be a regular file") from error
    with os.fdopen(handle, "rb") as reader:
        info = os.fstat(reader.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise CopyError(f"{source.name} must be a regular file")
        with target.open("wb") as writer:
            shutil.copyfileobj(reader, writer, COPY_CHUNK)


def remove_conversation_folders(conversations: Iterable[str]) -> list[str]:
    brain = brain_dir()
    removed: list[str] = []
    for conversation in conversation_ids(conversations):
        folder = brain / conversation
        if folder.is_symlink() or not folder.is_dir():
            continue
        if folder.parent.resolve() != brain.resolve():
            continue
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            removed.append(conversation)
    return removed
