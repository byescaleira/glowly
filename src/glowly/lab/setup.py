import hashlib
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

FACE_MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-FaceLandmarker/resolve/main/"
    "face_landmarker.task"
)
FACE_MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
FACE_MODEL_BYTES = 3_758_596
FACE_MODEL_FILE = "face_landmarker.task"
SEGMENTER_MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-ImageSegmenter-Selfie-Multiclass/"
    "resolve/main/selfie_multiclass_256x256.tflite"
)
SEGMENTER_MODEL_SHA256 = "c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0"
SEGMENTER_MODEL_BYTES = 16_371_837
SEGMENTER_MODEL_FILE = "selfie_multiclass_256x256.tflite"
DOWNLOAD_SLACK_BYTES = 1024 * 1024
CHUNK = 64 * 1024
TIMEOUT_SECONDS = 60

Downloader = Callable[[str, Path], None]


class SetupError(Exception):
    pass


@dataclass(frozen=True)
class ModelFile:
    name: str
    url: str
    sha256: str
    size: int
    file: str

    @property
    def limit(self) -> int:
        return self.size + DOWNLOAD_SLACK_BYTES

    def path(self, cache: Path) -> Path:
        return cache / "models" / self.file


def _face() -> ModelFile:
    return ModelFile("face", FACE_MODEL_URL, FACE_MODEL_SHA256, FACE_MODEL_BYTES, FACE_MODEL_FILE)


def _segmenter() -> ModelFile:
    return ModelFile(
        "segmenter",
        SEGMENTER_MODEL_URL,
        SEGMENTER_MODEL_SHA256,
        SEGMENTER_MODEL_BYTES,
        SEGMENTER_MODEL_FILE,
    )


def _known(url: str) -> ModelFile:
    for model in (_face(), _segmenter()):
        if model.url == url:
            return model
    raise SetupError("refusing to download from an unknown URL")


def file_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _ready(model: ModelFile, cache: Path) -> bool:
    path = model.path(cache)
    return path.is_file() and file_sha256(path) == model.sha256


def face_model_path(cache: Path) -> Path:
    return _face().path(cache)


def face_model_ready(cache: Path) -> bool:
    return _ready(_face(), cache)


def segmenter_model_path(cache: Path) -> Path:
    return _segmenter().path(cache)


def segmenter_model_ready(cache: Path) -> bool:
    return _ready(_segmenter(), cache)


def _too_large(model: ModelFile) -> SetupError:
    return SetupError(f"{model.name} model download is larger than expected")


def download(url: str, target: Path) -> None:
    model = _known(url)
    received = 0
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response, target.open("wb") as out:
        while block := response.read(CHUNK):
            received += len(block)
            if received > model.limit:
                raise _too_large(model)
            out.write(block)


def _install(model: ModelFile, cache: Path, fetch: Downloader) -> Path:
    target = model.path(cache)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    try:
        fetch(model.url, partial)
        if partial.stat().st_size > model.limit:
            raise _too_large(model)
        if file_sha256(partial) != model.sha256:
            raise SetupError(f"{model.name} model checksum mismatch")
    except (OSError, SetupError) as error:
        partial.unlink(missing_ok=True)
        if isinstance(error, SetupError):
            raise
        raise SetupError(f"could not download the {model.name} model: {error}") from error
    partial.replace(target)
    return target


def install_face_model(cache: Path, fetch: Downloader = download) -> Path:
    return _install(_face(), cache, fetch)


def install_segmenter_model(cache: Path, fetch: Downloader = download) -> Path:
    return _install(_segmenter(), cache, fetch)
