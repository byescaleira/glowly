from pathlib import Path

import pytest

from glowly.lab import setup
from glowly.lab.setup import SetupError, face_model_path, face_model_ready, install_face_model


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
