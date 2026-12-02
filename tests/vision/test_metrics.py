import numpy as np

from glowly.vision.metrics import aspect_delta_pct, gradient_ssim, measure
from tests.vision.synthetic import Change, texture, transformed


def test_gradient_ssim_ignores_the_grade() -> None:
    reference = texture()
    graded = transformed(reference, Change(gain=1.1, gamma=0.9))
    assert gradient_ssim(reference, reference) > 0.999
    assert gradient_ssim(reference, graded) >= 0.95
    assert gradient_ssim(reference, texture(seed=2)) < 0.5
    assert gradient_ssim(reference, graded, np.zeros(reference.shape[:2], dtype=bool)) == 0.0


def test_aspect_delta() -> None:
    assert aspect_delta_pct((2048, 1536), (1024, 768)) == 0.0
    assert abs(aspect_delta_pct((2048, 1536), (1024, 1024)) - 25.0) < 1e-9


def test_measure_a_regraded_and_slightly_moved_output() -> None:
    send = texture()
    out = transformed(send, Change(shift=4.0, gain=1.15, gamma=0.85))
    metrics, aligned, valid = measure(send, out, None)
    assert metrics.frame_ok
    assert metrics.out_long_side == 1024
    assert metrics.delta_e is not None and metrics.delta_e > 2.0
    assert metrics.ssim_gradient is not None and metrics.ssim_gradient > 0.9
    assert metrics.face is None
    assert aligned.shape == send.shape
    assert valid.dtype == np.bool_


def test_measure_an_unrelated_output() -> None:
    metrics, _, _ = measure(texture(seed=1), texture(seed=5), None)
    assert not metrics.frame_ok
