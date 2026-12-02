from dataclasses import dataclass, field

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.pipeline.qc import Failure, ModelCheck
from glowly.vision.align import Alignment
from glowly.vision.faces import NO_FACES, Face
from glowly.vision.segmentation import Regions
from tests.vision.synthetic import Scene

GOOD_ALIGNMENT = Alignment(True, 0.95, 0.0, 0.0, 1.0, 0.0, 0.0)
FAILED_ALIGNMENT = Alignment(True, 0.95, 60.0, 0.0, 1.0, 0.0, 5.0)


def model_check(failures: tuple[Failure, ...] = (), valid_share: float = 0.9) -> ModelCheck:
    frame_ok = Failure.FRAME not in failures
    valid = np.zeros((4, 4), dtype=np.bool_)
    valid.flat[: round(valid_share * 16)] = True
    return ModelCheck(
        alignment=GOOD_ALIGNMENT if frame_ok else FAILED_ALIGNMENT,
        frame_ok=frame_ok,
        composition_ssim=0.9 if frame_ok else None,
        blobs=0,
        faces=NO_FACES,
        regions=(),
        valid=valid if frame_ok else np.zeros((4, 4), dtype=np.bool_),
        guarded=np.zeros((4, 4), dtype=np.bool_),
        valid_share=valid_share if frame_ok else 0.0,
        failures=failures,
    )


@dataclass
class FakeDetector:
    landmarks: NDArray[np.float64]
    size: tuple[int, int]
    shift: float = 0.0
    calls: int = field(default=0)

    def detect(self, image: NDArray[np.float32]) -> list[Face]:
        height, width = image.shape[:2]
        scale = np.array([width / self.size[0], height / self.size[1]], dtype=np.float64)
        points: NDArray[np.float64] = self.landmarks * scale
        if self.calls % 2 == 1 and self.shift:
            delta: NDArray[np.float64] = points[33] - points[263]
            interocular = float(np.hypot(delta[0], delta[1]))
            points = points + np.array([self.shift * interocular, 0.0], dtype=np.float64)
        self.calls += 1
        return [Face(points, np.zeros(52, dtype=np.float64))]


@dataclass
class FakeSegmenter:
    scene: Scene
    edited: Scene | None = None
    calls: int = field(default=0)

    def segment(self, image_srgb: NDArray[np.float32]) -> Regions:
        source = self.edited if self.edited is not None and self.calls % 2 == 1 else self.scene
        self.calls += 1
        height, width = image_srgb.shape[:2]

        def fit(mask: NDArray[np.bool_]) -> NDArray[np.bool_]:
            resized = cv2.resize(
                mask.astype(np.float32), (width, height), interpolation=cv2.INTER_AREA
            )
            return np.asarray(resized > 0.5)

        empty = np.zeros((height, width), dtype=np.bool_)
        return Regions(
            hair=fit(source.hair),
            face_skin=fit(source.face_skin),
            body_skin=fit(source.body_skin),
            clothes=fit(source.clothes),
            background=fit(source.background),
            others=empty,
        )


def scene_detector(scene: Scene, shift: float = 0.0) -> FakeDetector:
    return FakeDetector(scene.landmarks, scene.size, shift)
