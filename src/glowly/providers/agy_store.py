import re
import stat
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote

MAX_ARTIFACT_BYTES = 50 * 1024 * 1024
CONVERSATION_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
ARTIFACT_NAME = re.compile(r"^[\w-][\w.-]*\.(?:jpe?g|png|webp)$", re.IGNORECASE)
FILE_URI = re.compile(r"file://[^\s`'\"<>()\[\]]+")
FILE_PREFIX = "file://"


def brain_dir() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def conversation_ids(values: Iterable[str]) -> list[str]:
    return sorted({value for value in values if CONVERSATION_ID.match(value)})


def _candidate(uri: str, brain: Path, allowed: set[str], since: float) -> tuple[float, Path] | None:
    path = Path(unquote(uri[len(FILE_PREFIX) :]))
    if path.parent.parent != brain or path.parent.name not in allowed:
        return None
    if not ARTIFACT_NAME.match(path.name):
        return None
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
    allowed = set(conversation_ids(conversations))
    found = [
        candidate
        for uri in FILE_URI.findall(text)
        if (candidate := _candidate(uri, brain, allowed, since)) is not None
    ]
    return max(found)[1] if found else None
