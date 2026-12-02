import cv2
import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.vision.segmentation import (
    BACKGROUND,
    BODY_SKIN,
    CLASSES,
    CLOTHES,
    FACE_SKIN,
    HAIR,
    OTHERS,
    Regions,
    SegmentationError,
    lightness,
    refine,
)

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]


def confidences_from(labels: NDArray[np.int64], low: float = 0.02, high: float = 0.9) -> Float:
    planes = np.full((CLASSES, *labels.shape), low, dtype=np.float32)
    for index in range(CLASSES):
        planes[index][labels == index] = high
    return planes


def test_refine_recovers_two_blocks_at_the_guide_size() -> None:
    labels = np.full((10, 20), CLOTHES, dtype=np.int64)
    labels[:, :8] = HAIR
    guide = np.broadcast_to(np.where(np.arange(100) < 40, 0.3, 0.7), (50, 100))
    regions = refine(confidences_from(labels), guide.astype(np.float32))
    assert regions.hair.shape == (50, 100)
    assert regions.hair[:, :40].all()
    assert not regions.hair[:, 40:].any()
    assert regions.clothes[:, 40:].all()
    assert not regions.clothes[:, :40].any()
    for mask in (regions.face_skin, regions.body_skin, regions.background, regions.others):
        assert not mask.any()


def test_guided_filter_snaps_blurred_confidences_to_the_guide_edge() -> None:
    height, width, factor = 300, 400, 8
    rows, cols = np.mgrid[0:height, 0:width]
    truth: Mask = (rows - 150) ** 2 + (cols - 200) ** 2 < 90**2
    guide = np.where(truth, 0.25, 0.75).astype(np.float32)
    small = cv2.resize(
        truth.astype(np.float32),
        (width // factor, height // factor),
        interpolation=cv2.INTER_AREA,
    ).astype(np.float32)
    confidences = np.zeros((CLASSES, *small.shape), dtype=np.float32)
    confidences[HAIR] = small
    confidences[CLOTHES] = 1.0 - small
    upscaled = cv2.resize(
        np.moveaxis(confidences, 0, -1), (width, height), interpolation=cv2.INTER_LINEAR
    )
    plain = np.argmax(upscaled, axis=-1) == HAIR
    plain_errors = int(np.count_nonzero(plain != truth))
    regions = refine(confidences, guide)
    refined_errors = int(np.count_nonzero(regions.hair != truth))
    assert plain_errors > 100
    assert refined_errors <= 5
    assert np.array_equal(regions.clothes, ~regions.hair)


def test_skin_and_body_combine_the_masks() -> None:
    labels = np.array([[BACKGROUND, HAIR, FACE_SKIN, BODY_SKIN, CLOTHES, OTHERS]])
    masks = [labels == index for index in range(CLASSES)]
    regions = Regions(
        hair=masks[HAIR],
        face_skin=masks[FACE_SKIN],
        body_skin=masks[BODY_SKIN],
        clothes=masks[CLOTHES],
        background=masks[BACKGROUND],
        others=masks[OTHERS],
    )
    assert regions.skin.tolist() == [[False, False, True, True, False, False]]
    assert regions.body.tolist() == [[False, True, True, True, True, True]]


def test_refine_needs_six_classes() -> None:
    guide = np.zeros((4, 4), dtype=np.float32)
    with pytest.raises(SegmentationError, match="expected 6 confidence masks"):
        refine(np.zeros((5, 4, 4), dtype=np.float32), guide)


def test_lightness_is_the_oklab_l_of_the_encoded_image() -> None:
    image = np.zeros((2, 2, 3), dtype=np.float32)
    image[0] = 1.0
    values = lightness(image)
    assert values.shape == (2, 2)
    assert np.allclose(values[0], 1.0, atol=1e-5)
    assert np.allclose(values[1], 0.0, atol=1e-5)
