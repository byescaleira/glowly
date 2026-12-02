import shlex
import sys
from pathlib import Path

FAKE_AGY = Path(__file__).with_name("fake_agy.py")


def make_fake_agy(folder: Path, mode: str = "ok", **settings: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    shim = folder / "agy"
    exports = {"FAKE_AGY_MODE": mode, **settings}
    lines = ["#!/bin/sh"]
    lines.extend(f"export {name}={shlex.quote(value)}" for name, value in exports.items())
    lines.append(f'exec "{sys.executable}" "{FAKE_AGY}" "$@"')
    shim.write_text("\n".join(lines) + "\n", encoding="utf-8")
    shim.chmod(0o755)
    return shim
