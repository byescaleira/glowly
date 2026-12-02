from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Protocol, Self

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.vision.image import to_uint8
from glowly.vision.oklab import linear_srgb_to_oklab, srgb_decode

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]

BACKGROUND = 0
HAIR = 1
BODY_SKIN = 2
FACE_SKIN = 3
CLOTHES = 4
OTHERS = 5
CLASSES = 6
STACK_DIMENSIONS = 3
RADIUS_SHARE = 0.01
EPSILON = 1e-3


class SegmentationError(Exception):
    pass


@dataclass(frozen=True)
class Regions:
    hair: Mask
    face_skin: Mask
    body_skin: Mask
    clothes: Mask
    background: Mask
    others: Mask

    @property
    def skin(self) -> Mask:
        return np.logical_or(self.face_skin, self.body_skin)

    @property
    def body(self) -> Mask:
        return np.logical_not(self.background)


class RegionSegmenter(Protocol):
    def segment(self, image_srgb: Float) -> Regions: ...


def lightness(image_srgb: Float) -> Float:
    lab = linear_srgb_to_oklab(srgb_decode(image_srgb))
    return np.clip(lab[..., 0], 0.0, 1.0).astype(np.float32)


def _box(values: Float, radius: int) -> Float:
    size = (2 * radius + 1, 2 * radius + 1)
    return cv2.boxFilter(values, -1, size, borderType=cv2.BORDER_REFLECT).astype(np.float32)


def _guided(confidences: Float, guide: Float, radius: int) -> Float:
    mean_guide = _box(guide, radius)
    variance = _box(guide * guide, radius) - mean_guide * mean_guide
    mean_conf = _box(confidences, radius)
    covariance = _box(confidences * guide[..., None], radius) - mean_conf * mean_guide[..., None]
    slope = (covariance / (variance[..., None] + EPSILON)).astype(np.float32)
    offset = (mean_conf - slope * mean_guide[..., None]).astype(np.float32)
    return _box(slope, radius) * guide[..., None] + _box(offset, radius)


def refine(confidences: Float, guide: Float) -> Regions:
    if confidences.ndim != STACK_DIMENSIONS or confidences.shape[0] != CLASSES:
        raise SegmentationError(f"expected {CLASSES} confidence masks, got {confidences.shape}")
    height, width = guide.shape[:2]
    planes = np.ascontiguousarray(np.moveaxis(confidences.astype(np.float32), 0, -1))
    resized = cv2.resize(planes, (width, height), interpolation=cv2.INTER_LINEAR)
    radius = max(1, round(RADIUS_SHARE * max(height, width)))
    refined = _guided(resized.astype(np.float32), guide.astype(np.float32), radius)
    labels = np.argmax(refined, axis=-1)
    return Regions(
        hair=np.equal(labels, HAIR),
        face_skin=np.equal(labels, FACE_SKIN),
        body_skin=np.equal(labels, BODY_SKIN),
        clothes=np.equal(labels, CLOTHES),
        background=np.equal(labels, BACKGROUND),
        others=np.equal(labels, OTHERS),
    )


def _plane(view: NDArray[np.float32] | NDArray[np.uint8]) -> Float:
    values = np.asarray(view, dtype=np.float32)
    return values.reshape(values.shape[0], values.shape[1])


class Segmenter:
    def __init__(self, model: Path) -> None:
        from mediapipe.tasks.python import vision
        from mediapipe.tasks.python.core.base_options import BaseOptions

        options = vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.IMAGE,
            output_confidence_masks=True,
            output_category_mask=False,
        )
        self._segmenter = vision.ImageSegmenter.create_from_options(options)

    def segment(self, image_srgb: Float) -> Regions:
        import mediapipe

        frame = mediapipe.Image(
            image_format=mediapipe.ImageFormat.SRGB,
            data=np.ascontiguousarray(to_uint8(image_srgb)),
        )
        masks = self._segmenter.segment(frame).confidence_masks or []
        if len(masks) != CLASSES:
            raise SegmentationError(f"expected {CLASSES} confidence masks, got {len(masks)}")
        confidences = np.stack([_plane(mask.numpy_view()) for mask in masks])
        return refine(confidences, lightness(image_srgb))

    def close(self) -> None:
        self._segmenter.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
