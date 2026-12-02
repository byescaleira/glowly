import hashlib
import urllib.request
from collections.abc import Callable
from pathlib import Path

FACE_MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-FaceLandmarker/resolve/main/"
    "face_landmarker.task"
)
FACE_MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
FACE_MODEL_BYTES = 3_758_596
FACE_MODEL_FILE = "face_landmarker.task"
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
CHUNK = 64 * 1024
TIMEOUT_SECONDS = 60

Downloader = Callable[[str, Path], None]


class SetupError(Exception):
    pass


def face_model_path(cache: Path) -> Path:
    return cache / "models" / FACE_MODEL_FILE


def file_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def face_model_ready(cache: Path) -> bool:
    path = face_model_path(cache)
    return path.is_file() and file_sha256(path) == FACE_MODEL_SHA256


def download(url: str, target: Path) -> None:
    received = 0
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response, target.open("wb") as out:
        while block := response.read(CHUNK):
            received += len(block)
            if received > MAX_DOWNLOAD_BYTES:
                raise SetupError("face model download is larger than expected")
            out.write(block)


def install_face_model(cache: Path, fetch: Downloader = download) -> Path:
    target = face_model_path(cache)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    try:
        fetch(FACE_MODEL_URL, partial)
        if file_sha256(partial) != FACE_MODEL_SHA256:
            raise SetupError("face model checksum mismatch")
    except (OSError, SetupError) as error:
        partial.unlink(missing_ok=True)
        if isinstance(error, SetupError):
            raise
        raise SetupError(f"could not download the face model: {error}") from error
    partial.replace(target)
    return target
