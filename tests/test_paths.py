import os
import stat
from pathlib import Path

import pytest

from glowly import paths


def test_folders_follow_environment_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GLOWLY_EVAL_DIR", str(tmp_path / "eval"))
    monkeypatch.setenv("GLOWLY_LAB_DIR", str(tmp_path / "lab"))
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GLOWLY_STATE_DIR", str(tmp_path / "state"))
    assert paths.eval_dir() == tmp_path / "eval"
    assert paths.lab_dir() == tmp_path / "lab"
    assert paths.cache_dir() == tmp_path / "cache"
    assert paths.state_dir() == tmp_path / "state"


def test_default_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GLOWLY_EVAL_DIR", "GLOWLY_LAB_DIR", "GLOWLY_CACHE_DIR", "GLOWLY_STATE_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert paths.eval_dir() == tmp_path / "Pictures" / "Glowly Eval"
    assert paths.lab_dir() == tmp_path / "Pictures" / "Glowly Lab"
    assert paths.cache_dir("darwin") == tmp_path / "Library" / "Caches" / "Glowly"
    assert paths.cache_dir("linux") == tmp_path / ".cache" / "glowly"
    assert paths.state_dir("darwin") == tmp_path / "Library" / "Application Support" / "Glowly"
    assert paths.state_dir("linux") == tmp_path / "xdg-state" / "glowly"


def test_agy_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "agy"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("GLOWLY_AGY", str(binary))
    assert paths.agy_path() == binary
    monkeypatch.setenv("GLOWLY_AGY", str(tmp_path / "missing"))
    assert paths.agy_path() is None
    monkeypatch.delenv("GLOWLY_AGY")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + "/usr/bin")
    assert paths.agy_path() == binary
    monkeypatch.setenv("PATH", "/usr/bin")
    assert paths.agy_path() is None
