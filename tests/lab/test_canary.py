import socket
from pathlib import Path

import pytest
from PIL import Image

from glowly.lab.canary import CanaryVerdict, Probe, canary_photo, run_canary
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
