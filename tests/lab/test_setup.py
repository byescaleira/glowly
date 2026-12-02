from collections.abc import Callable
from pathlib import Path
from typing import Protocol, Self

import pytest

from glowly.lab import setup
from glowly.lab.setup import (
    SetupError,
    face_model_path,
    face_model_ready,
    install_face_model,
    install_segmenter_model,
    segmenter_model_path,
    segmenter_model_ready,
)

PathOf = Callable[[Path], Path]


class Installer(Protocol):
    def __call__(self, cache: Path, fetch: setup.Downloader = ...) -> Path: ...


MODELS = [
    pytest.param(install_face_model, face_model_path, "face", id="face"),
    pytest.param(install_segmenter_model, segmenter_model_path, "segmenter", id="segmenter"),
]


def constant(name: str, field: str) -> str:
    return f"{name.upper()}_MODEL_{field}"


class FakeResponse:
    def __init__(self, size: int) -> None:
        self.left = size

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *details: object) -> None:
        return None

    def read(self, amount: int) -> bytes:
        block = min(amount, self.left)
        self.left -= block
        return b"x" * block


def test_install_checks_the_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(url: str, target: Path) -> None:
        assert url == setup.FACE_MODEL_URL
        target.write_bytes(b"model")

    monkeypatch.setattr(setup, "FACE_MODEL_SHA256", setup.file_sha256_bytes(b"model"))
    path = install_face_model(tmp_path, fake)
    assert path == face_model_path(tmp_path)
    assert face_model_ready(tmp_path)


def test_wrong_hash_is_deleted(tmp_path: Path) -> None:
    def fake(url: str, target: Path) -> None:
        target.write_bytes(b"tampered")

    with pytest.raises(SetupError, match="face model checksum mismatch"):
        install_face_model(tmp_path, fake)
    assert not face_model_path(tmp_path).exists()
    assert not face_model_path(tmp_path).with_suffix(".part").exists()
    assert not face_model_ready(tmp_path)


def test_network_errors_become_setup_errors(tmp_path: Path) -> None:
    def broken(url: str, target: Path) -> None:
        raise OSError("offline")

    with pytest.raises(SetupError, match="could not download the face model"):
        install_face_model(tmp_path, broken)


def test_segmenter_install_checks_the_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(url: str, target: Path) -> None:
        assert url == setup.SEGMENTER_MODEL_URL
        target.write_bytes(b"segmenter")

    monkeypatch.setattr(setup, "SEGMENTER_MODEL_SHA256", setup.file_sha256_bytes(b"segmenter"))
    path = install_segmenter_model(tmp_path, fake)
    assert path == segmenter_model_path(tmp_path)
    assert path.name == "selfie_multiclass_256x256.tflite"
    assert segmenter_model_ready(tmp_path)
    assert not face_model_ready(tmp_path)


def test_segmenter_wrong_hash_is_deleted(tmp_path: Path) -> None:
    def fake(url: str, target: Path) -> None:
        target.write_bytes(b"tampered")

    with pytest.raises(SetupError, match="segmenter model checksum mismatch"):
        install_segmenter_model(tmp_path, fake)
    assert not segmenter_model_path(tmp_path).exists()
    assert not segmenter_model_path(tmp_path).with_suffix(".part").exists()
    assert not segmenter_model_ready(tmp_path)


def test_segmenter_network_errors_name_the_model(tmp_path: Path) -> None:
    def broken(url: str, target: Path) -> None:
        raise OSError("offline")

    with pytest.raises(SetupError, match="could not download the segmenter model: offline"):
        install_segmenter_model(tmp_path, broken)


@pytest.mark.parametrize(("install", "path_of", "name"), MODELS)
def test_files_larger_than_expected_are_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    install: Installer,
    path_of: PathOf,
    name: str,
) -> None:
    def fake(url: str, target: Path) -> None:
        target.write_bytes(b"12345")

    monkeypatch.setattr(setup, constant(name, "BYTES"), 4)
    monkeypatch.setattr(setup, constant(name, "SHA256"), setup.file_sha256_bytes(b"12345"))
    monkeypatch.setattr(setup, "DOWNLOAD_SLACK_BYTES", 0)
    with pytest.raises(SetupError, match=f"{name} model download is larger than expected"):
        install(tmp_path, fake)
    assert not path_of(tmp_path).exists()
    assert not path_of(tmp_path).with_suffix(".part").exists()


@pytest.mark.parametrize(("install", "path_of", "name"), MODELS)
def test_download_stops_past_the_expected_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    install: Installer,
    path_of: PathOf,
    name: str,
) -> None:
    def respond(url: str, timeout: int) -> FakeResponse:
        return FakeResponse(1000)

    monkeypatch.setattr(setup, constant(name, "BYTES"), 100)
    monkeypatch.setattr(setup, "DOWNLOAD_SLACK_BYTES", 10)
    monkeypatch.setattr(setup.urllib.request, "urlopen", respond)
    with pytest.raises(SetupError, match=f"{name} model download is larger than expected"):
        install(tmp_path)
    assert not path_of(tmp_path).with_suffix(".part").exists()


def test_download_refuses_unknown_urls(tmp_path: Path) -> None:
    with pytest.raises(SetupError, match="unknown URL"):
        setup.download("https://example.invalid/model.bin", tmp_path / "model.bin")
    assert not (tmp_path / "model.bin").exists()
