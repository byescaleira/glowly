import math

import numpy as np

from glowly.vision.faces import BLENDSHAPES, LANDMARKS, Face, compare_faces


def face(offset: float = 0.0, interocular: float = 100.0, smile: float = 0.0) -> Face:
    rng = np.random.default_rng(3)
    landmarks = rng.random((LANDMARKS, 2)) * 200 + 100
    landmarks[33] = (100.0, 150.0)
    landmarks[263] = (100.0 + interocular, 150.0)
    blendshapes = np.zeros(BLENDSHAPES)
    blendshapes[10] = smile
    return Face(landmarks + np.array([offset, 0.0]), blendshapes)


def test_identical_faces_have_zero_error() -> None:
    metrics = compare_faces([face()], [face()])
    assert metrics.faces == 1
    assert metrics.nme == 0.0
    assert metrics.blendshape_max == 0.0


def test_shift_of_one_percent_of_the_interocular_distance() -> None:
    metrics = compare_faces([face()], [face(offset=1.0)])
    assert metrics.nme is not None
    assert abs(metrics.nme - 0.01) < 1e-9


def test_expression_change_and_missing_faces() -> None:
    metrics = compare_faces([face()], [face(smile=0.4)])
    assert metrics.blendshape_max is not None
    assert abs(metrics.blendshape_max - 0.4) < 1e-9
    assert compare_faces([], [face()]).nme is None
    missing = compare_faces([face(), face(offset=500.0)], [face()])
    assert missing.faces == 2
    assert missing.nme == math.inf
