import os
import shutil
import sys
from pathlib import Path

DATA_DIR_ENV = "GLOWLY_DATA_DIR"
VERSION_FILE = "VERSION"


class DataDirError(Exception):
    pass


def find_data_dir(start: Path) -> Path | None:
    for folder in (start, *start.parents):
        candidate = folder / "data"
        if (candidate / VERSION_FILE).is_file():
            return candidate
    return None


def resolve_data_dir(option: Path | None, cwd: Path | None = None) -> Path:
    if option is not None:
        return option
    from_env = os.environ.get(DATA_DIR_ENV)
    if from_env:
        return Path(from_env)
    found = find_data_dir((cwd or Path.cwd()).resolve())
    if found is None:
        raise DataDirError(
            f"could not find the Glowly data directory; pass --data-dir or set {DATA_DIR_ENV}"
        )
    return found


EVAL_DIR_ENV = "GLOWLY_EVAL_DIR"
LAB_DIR_ENV = "GLOWLY_LAB_DIR"
CACHE_DIR_ENV = "GLOWLY_CACHE_DIR"
STATE_DIR_ENV = "GLOWLY_STATE_DIR"
AGY_ENV = "GLOWLY_AGY"
OUTPUT_DIR_ENV = "GLOWLY_OUTPUT_DIR"
APP_FOLDER = "Glowly"
XDG_FOLDER = "glowly"


def _from_env(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else None


def eval_dir() -> Path:
    return _from_env(EVAL_DIR_ENV) or Path.home() / "Pictures" / "Glowly Eval"


def lab_dir() -> Path:
    return _from_env(LAB_DIR_ENV) or Path.home() / "Pictures" / "Glowly Lab"


def output_dir() -> Path:
    return _from_env(OUTPUT_DIR_ENV) or Path.home() / "Pictures" / "Glowly"


def cache_dir(platform: str = sys.platform) -> Path:
    found = _from_env(CACHE_DIR_ENV)
    if found is not None:
        return found
    if platform == "darwin":
        return Path.home() / "Library" / "Caches" / APP_FOLDER
    return (_from_env("XDG_CACHE_HOME") or Path.home() / ".cache") / XDG_FOLDER


def state_dir(platform: str = sys.platform) -> Path:
    found = _from_env(STATE_DIR_ENV)
    if found is not None:
        return found
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_FOLDER
    return (_from_env("XDG_STATE_HOME") or Path.home() / ".local" / "state") / XDG_FOLDER


def agy_path() -> Path | None:
    configured = _from_env(AGY_ENV)
    if configured is not None:
        return configured if configured.is_file() else None
    found = shutil.which("agy")
    if found:
        return Path(found)
    local = Path.home() / ".local" / "bin" / "agy"
    return local if local.is_file() else None
