from enum import Enum

from mediapipe import Image
from mediapipe.tasks.python.core.base_options import BaseOptions

class RunningMode(Enum):
    IMAGE = "IMAGE"

class NormalizedLandmark:
    x: float | None
    y: float | None
    z: float | None

class Category:
    index: int | None
    score: float | None
    category_name: str | None

class FaceLandmarkerResult:
    face_landmarks: list[list[NormalizedLandmark]]
    face_blendshapes: list[list[Category]]

class FaceLandmarkerOptions:
    def __init__(
        self,
        base_options: BaseOptions,
        running_mode: RunningMode = ...,
        num_faces: int = 1,
        min_face_detection_confidence: float = 0.5,
        min_face_presence_confidence: float = 0.5,
        output_face_blendshapes: bool = False,
    ) -> None: ...

class FaceLandmarker:
    @classmethod
    def create_from_options(cls, options: FaceLandmarkerOptions) -> FaceLandmarker: ...
    def detect(self, image: Image) -> FaceLandmarkerResult: ...
    def close(self) -> None: ...

class ImageSegmenterResult:
    confidence_masks: list[Image] | None
    category_mask: Image | None

class ImageSegmenterOptions:
    def __init__(
        self,
        base_options: BaseOptions,
        *,
        running_mode: RunningMode = ...,
        output_confidence_masks: bool = True,
        output_category_mask: bool = False,
    ) -> None: ...

class ImageSegmenter:
    @classmethod
    def create_from_options(cls, options: ImageSegmenterOptions) -> ImageSegmenter: ...
    def segment(self, image: Image) -> ImageSegmenterResult: ...
    def close(self) -> None: ...
