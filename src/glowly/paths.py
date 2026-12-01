import os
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
