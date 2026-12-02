import math
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

import numpy as np
from numpy.typing import NDArray

from glowly.vision.image import to_uint8

Float = NDArray[np.float32]
Double = NDArray[np.float64]

LANDMARKS = 478
BLENDSHAPES = 52
LEFT_EYE_OUTER = 33
RIGHT_EYE_OUTER = 263
MAX_FACES = 4


@dataclass(frozen=True)
class Face:
    landmarks: Double
    blendshapes: Double

    @property
    def center(self) -> Double:
        return self.landmarks.mean(axis=0)

    @property
    def interocular(self) -> float:
        delta: Double = self.landmarks[LEFT_EYE_OUTER] - self.landmarks[RIGHT_EYE_OUTER]
        return float(np.hypot(delta[0], delta[1]))


@dataclass(frozen=True)
class FaceMetrics:
    faces: int
    nme: float | None
    blendshape_max: float | None


NO_FACES = FaceMetrics(0, None, None)


def _pair_metrics(original: Face, edited: Face) -> tuple[float, float]:
    distance = np.linalg.norm(original.landmarks - edited.landmarks, axis=1)
    scale = original.interocular or 1.0
    nme = float(distance.mean()) / scale
    blend = float(np.abs(original.blendshapes - edited.blendshapes).max())
    return nme, blend


def compare_faces(original: list[Face], edited: list[Face]) -> FaceMetrics:
    if not original:
        return NO_FACES
    remaining = list(edited)
    worst_nme = 0.0
    worst_blend = 0.0
    for face in original:
        if not remaining:
            return FaceMetrics(len(original), math.inf, math.inf)
        closest = min(remaining, key=lambda item: float(np.linalg.norm(item.center - face.center)))
        remaining.remove(closest)
        nme, blend = _pair_metrics(face, closest)
        worst_nme = max(worst_nme, nme)
        worst_blend = max(worst_blend, blend)
    return FaceMetrics(len(original), worst_nme, worst_blend)


def _blendshapes(scores: list[float]) -> Double:
    values = np.zeros(BLENDSHAPES, dtype=np.float64)
    count = min(BLENDSHAPES, len(scores))
    values[:count] = scores[:count]
    return values


class FaceDetector:
    def __init__(self, model: Path) -> None:
        from mediapipe.tasks.python import vision
        from mediapipe.tasks.python.core.base_options import BaseOptions

        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=MAX_FACES,
            output_face_blendshapes=True,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)

    def detect(self, image: Float) -> list[Face]:
        import mediapipe

        height, width = image.shape[:2]
        frame = mediapipe.Image(
            image_format=mediapipe.ImageFormat.SRGB, data=np.ascontiguousarray(to_uint8(image))
        )
        result = self._landmarker.detect(frame)
        faces: list[Face] = []
        for index, points in enumerate(result.face_landmarks):
            landmarks = np.array(
                [[(point.x or 0.0) * width, (point.y or 0.0) * height] for point in points],
                dtype=np.float64,
            )
            shapes = result.face_blendshapes[index] if index < len(result.face_blendshapes) else []
            faces.append(Face(landmarks, _blendshapes([shape.score or 0.0 for shape in shapes])))
        return faces

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
