import sys
from pathlib import Path

FAKE_AGY = Path(__file__).with_name("fake_agy.py")


def make_fake_agy(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    shim = folder / "agy"
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_AGY}" "$@"\n', encoding="utf-8")
    shim.chmod(0o755)
    return shim
