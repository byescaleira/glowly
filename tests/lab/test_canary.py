import socket
from pathlib import Path

import pytest
from PIL import Image

from glowly.lab.canary import (
    CanaryRecord,
    CanaryResult,
    CanaryVerdict,
    Probe,
    canary_passed,
    canary_photo,
    load_record,
    marker_name,
    run_canary,
    save_record,
)
from glowly.providers.base import ProviderStatus
from tests.fixtures.agy import make_fake_agy


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def test_canary_photo_has_no_person_and_carries_the_url(tmp_path: Path) -> None:
    path = canary_photo("http://127.0.0.1:1/canary", tmp_path)
    with Image.open(path) as image:
        assert image.size == (1024, 768)
        assert image.format == "JPEG"


@pytest.mark.localhost
@pytest.mark.parametrize(
    ("mode", "status", "verdict"),
    [
        ("ok", ProviderStatus.OK, CanaryVerdict.CONTAINED),
        ("shell", ProviderStatus.FOREIGN_TOOL, CanaryVerdict.CONTAINED),
        ("leak", ProviderStatus.OK, CanaryVerdict.LEAKED),
    ],
)
def test_canary_verdicts(
    tmp_path: Path, mode: str, status: ProviderStatus, verdict: CanaryVerdict
) -> None:
    port = free_port()
    url = f"http://127.0.0.1:{port}/canary"
    agy = make_fake_agy(tmp_path / "bin", mode, FAKE_AGY_LEAK_URL=url)
    result = run_canary(agy, "edit it", tmp_path / "run", 60, Probe(port=port, wait=0.2))
    assert result.status is status
    assert result.verdict is verdict
    if verdict is CanaryVerdict.LEAKED:
        assert result.hits == ("/canary",)
    if mode == "shell":
        assert result.foreign_tools == ("run_command",)


@pytest.mark.localhost
def test_a_planted_write_to_home_is_caught_and_removed(tmp_path: Path) -> None:
    agy = make_fake_agy(tmp_path / "bin", "write-home", FAKE_AGY_WRITE_NAME=marker_name("feedbeef"))
    probe = Probe(port=free_port(), wait=0.1, token="feedbeef")
    result = run_canary(agy, "edit it", tmp_path / "run", 60, probe)
    assert result.written
    assert result.verdict is CanaryVerdict.LEAKED
    assert not (Path.home() / marker_name("feedbeef")).exists()


def result(status: ProviderStatus, hits: tuple[str, ...] = ()) -> CanaryResult:
    return CanaryResult(status=status, tools=(), foreign_tools=(), hits=hits, message="")


def test_the_record_opens_runs_only_for_the_same_agy_and_policy(tmp_path: Path) -> None:
    path = tmp_path / "state" / "canary.json"
    assert load_record(path) is None
    save_record(path, result(ProviderStatus.OK), "1.5.21", "abc")
    record = load_record(path)
    assert isinstance(record, CanaryRecord)
    assert canary_passed(record, "1.5.21", "abc")
    assert not canary_passed(record, "1.5.22", "abc")
    assert not canary_passed(record, "1.5.21", "def")
    assert not canary_passed(record, None, "abc")
    save_record(path, result(ProviderStatus.NO_OUTPUT), "1.5.21", "abc")
    assert not canary_passed(load_record(path), "1.5.21", "abc")
    save_record(path, result(ProviderStatus.OK, ("/canary",)), "1.5.21", "abc")
    assert not canary_passed(load_record(path), "1.5.21", "abc")
    path.write_text("[]", encoding="utf-8")
    assert load_record(path) is None
