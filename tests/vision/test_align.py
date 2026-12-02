from glowly.vision.align import Alignment, align, frame_ok, warp
from tests.vision.synthetic import Change, texture, transformed


def test_recovers_a_known_transform_under_another_grade() -> None:
    reference = texture()
    moving = transformed(reference, Change(shift=8.0, scale=1.01, angle=0.5, gain=1.1, gamma=0.9))
    alignment, matrix = align(reference, moving)
    assert alignment.converged
    assert abs(alignment.tx - 8.0) <= 0.2
    assert abs(alignment.ty) <= 0.2
    assert abs(alignment.scale - 1.01) <= 0.002
    assert abs(abs(alignment.rotation_deg) - 0.5) <= 0.05
    assert frame_ok(alignment)
    aligned, valid = warp(moving, matrix, (1024, 768))
    assert aligned.shape == (768, 1024, 3)
    assert 0.9 < float(valid.mean()) < 1.0


def test_unrelated_images_do_not_pass_the_frame_check() -> None:
    alignment, _ = align(texture(seed=1), texture(seed=2))
    assert not frame_ok(alignment)


def test_frame_limits() -> None:
    base = Alignment(True, 0.9, 0.0, 0.0, 1.0, 0.0, 0.0)
    assert frame_ok(base)
    assert not frame_ok(Alignment(True, 0.9, 20.0, 0.0, 1.0, 0.0, 1.5))
    assert not frame_ok(Alignment(True, 0.9, 0.0, 0.0, 1.03, 0.0, 0.0))
    assert not frame_ok(Alignment(True, 0.9, 0.0, 0.0, 1.0, 1.5, 0.0))
    assert not frame_ok(Alignment(False, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0))
