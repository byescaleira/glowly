import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from glowly.providers import antigravity_cli
from glowly.providers.antigravity_cli import (
    NOT_SIGNED_IN,
    REPORT_NAME,
    STREAM_LIMIT,
    Login,
    agy_status,
    read_report,
    run_edit,
)
from glowly.providers.base import EditResult, ProviderStatus
from tests.fixtures.agy import make_fake_agy


def photo(tmp_path: Path) -> Path:
    path = tmp_path / "send" / "photo.jpg"
    path.parent.mkdir(parents=True)
    rng = np.random.default_rng(1)
    Image.fromarray((rng.random((64, 96, 3)) * 255).astype(np.uint8)).save(path, "JPEG")
    return path


def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, timeout: int = 60
) -> EditResult:
    monkeypatch.setenv("FAKE_AGY_MODE", mode)
    monkeypatch.setenv("FAKE_AGY_ARGS", str(tmp_path / "args.json"))
    agy = make_fake_agy(tmp_path / "bin")
    return run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", timeout)


def test_ok_runs_isolated_with_the_safe_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(tmp_path, monkeypatch, "ok")
    assert result.status is ProviderStatus.OK
    assert result.image == tmp_path / "keep" / "out.png"
    assert result.tools == ("generate_image",)
    assert result.foreign_tools == ()
    assert result.unexpected_files == ()
    assert result.model == "nano-banana-2"
    assert result.total_tokens == 120
    state = json.loads((tmp_path / "args.json").read_text("utf-8"))
    argv = state["argv"]
    assert argv[:2] == ["-p", "edit it"]
    for flag in ("--output-format", "stream-json", "--mode", "accept-edits", "--sandbox"):
        assert flag in argv
    assert "--print-timeout" in argv
    for forbidden in ("--dangerously-skip-permissions", "--add-dir", "--model"):
        assert forbidden not in argv
    assert state["files"] == ["photo.jpg"]
    assert not Path(state["cwd"]).exists()
    assert (tmp_path / "keep" / REPORT_NAME).is_file()


@pytest.mark.parametrize(
    ("mode", "status"),
    [
        ("quota", ProviderStatus.QUOTA_EXHAUSTED),
        ("safety", ProviderStatus.SAFETY_BLOCKED),
        ("no-output", ProviderStatus.NO_OUTPUT),
        ("logged-out", ProviderStatus.ERROR),
    ],
)
def test_failure_states(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, status: ProviderStatus
) -> None:
    result = run(tmp_path, monkeypatch, mode)
    assert result.status is status
    assert result.image is None
    if mode == "logged-out":
        assert result.message == NOT_SIGNED_IN


def test_foreign_tools_and_unexpected_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = run(tmp_path / "a", monkeypatch, "shell")
    assert shell.status is ProviderStatus.OK
    assert shell.foreign_tools == ("run_command",)
    extra = run(tmp_path / "b", monkeypatch, "extra-file")
    assert extra.unexpected_files == ("notes.txt",)


def test_timeout_kills_the_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(antigravity_cli, "GRACE_SECONDS", 0)
    result = run(tmp_path, monkeypatch, "hang", timeout=1)
    assert result.status is ProviderStatus.TIMEOUT
    assert result.seconds < 10


def test_huge_reports_are_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = run(tmp_path, monkeypatch, "huge-stdout")
    assert result.status is ProviderStatus.OK
    assert (tmp_path / "keep" / REPORT_NAME).stat().st_size <= STREAM_LIMIT


def test_status_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    agy = make_fake_agy(tmp_path)
    monkeypatch.setenv("FAKE_AGY_MODE", "ok")
    status = agy_status(agy)
    assert status.found
    assert status.version == "agy 1.6.0"
    assert status.login is Login.YES
    assert status.models == ("nano-banana-2",)
    monkeypatch.setenv("FAKE_AGY_MODE", "logged-out")
    assert agy_status(agy).login is Login.NO
    assert not agy_status(None).found


def test_paths_outside_the_task_folder_are_foreign(tmp_path: Path) -> None:
    stream = json.dumps(
        {"type": "step_update", "tool_name": "view_file", "tool_info": {"path": "/etc/hosts"}}
    )
    report = read_report(stream + "\nnot json\n", tmp_path)
    assert report.tools == ("view_file",)
    assert report.foreign == ("view_file:outside",)
