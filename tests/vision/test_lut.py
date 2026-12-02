from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.rules import load_rules
from glowly.models.rules import LutRules
from glowly.vision.cdl import Cdl, apply_cdl
from glowly.vision.color import mean_delta_e
from glowly.vision.lut import TABLE_AXES, Lut3D, apply_lut, fit_lut, read_cube, write_cube

Float = NDArray[np.float32]

DATA = Path(__file__).resolve().parents[2] / "data"
KNOWN = Cdl((1.10, 0.95, 0.90), (0.02, 0.0, -0.01), (0.90, 1.00, 1.10), 0.8)
STEP = "0.031250"
ZERO = "0.000000"


def lut_rules() -> LutRules:
    loaded, issues = load_rules(DATA)
    assert issues == []
    assert loaded is not None
    return loaded.engine.lut


def random_image(seed: int, scale: float = 1.0) -> Float:
    return (np.random.default_rng(seed).random((256, 256, 3)) * scale).astype(np.float32)


def everywhere(image: Float) -> NDArray[np.bool_]:
    return np.ones(image.shape[:2], dtype=bool)


def identity(size: int) -> Lut3D:
    levels = np.linspace(0.0, 1.0, size, dtype=np.float32)
    blue, green, red = np.meshgrid(levels, levels, levels, indexing="ij")
    return Lut3D(size, np.stack([red, green, blue], axis=-1))


def test_lut_fitted_on_a_known_cdl_stays_within_one_delta_e() -> None:
    rules = lut_rules()
    source = random_image(3)
    target = apply_cdl(KNOWN, source)
    lut = fit_lut(source, target, everywhere(source), rules)
    assert lut.size == rules.size
    assert lut.table.shape == (rules.size, rules.size, rules.size, 3)
    assert lut.table.dtype == np.float32
    result = apply_lut(lut, source)
    assert result.shape == source.shape
    assert result.dtype == np.float32
    assert mean_delta_e(result, target) <= 1.0


def test_identity_table_leaves_pixels_alone() -> None:
    assert TABLE_AXES == ("blue", "green", "red")
    image = random_image(5)
    assert float(np.abs(apply_lut(identity(33), image) - image).max()) < 1e-6


def test_empty_nodes_follow_the_global_affine() -> None:
    source = random_image(2, scale=0.5)
    matrix = np.array([[0.8, 0.1, 0.0], [0.0, 0.9, 0.05], [0.05, 0.0, 0.85]])
    target = (source @ matrix.T + 0.05).astype(np.float32)
    lut = fit_lut(source, target, everywhere(source), lut_rules())
    probe = np.array([[[0.9, 0.8, 0.95], [0.75, 0.75, 0.75]]], dtype=np.float32)
    expected = probe @ matrix.T + 0.05
    assert float(np.abs(apply_lut(lut, probe) - expected).max()) < 0.005


def test_no_samples_give_the_identity() -> None:
    image = random_image(4)
    mask = np.zeros(image.shape[:2], dtype=bool)
    lut = fit_lut(image, 1.0 - image, mask, lut_rules())
    assert float(np.abs(lut.table - identity(33).table).max()) < 1e-6


def test_cube_has_the_header_and_red_varies_fastest(tmp_path: Path) -> None:
    path = tmp_path / "look.cube"
    write_cube(identity(33), path, 'umbrella "warm"')
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[:4] == [
        'TITLE "umbrella warm"',
        "LUT_3D_SIZE 33",
        "DOMAIN_MIN 0 0 0",
        "DOMAIN_MAX 1 1 1",
    ]
    values = lines[4:]
    assert len(values) == 35_937
    assert values[0] == f"{ZERO} {ZERO} {ZERO}"
    assert values[1] == f"{STEP} {ZERO} {ZERO}"
    assert values[33] == f"{ZERO} {STEP} {ZERO}"
    assert values[33 * 33] == f"{ZERO} {ZERO} {STEP}"


def test_read_cube_returns_the_same_table(tmp_path: Path) -> None:
    source = random_image(3)
    lut = fit_lut(source, apply_cdl(KNOWN, source), everywhere(source), lut_rules())
    path = tmp_path / "look.cube"
    write_cube(lut, path, "look")
    back = read_cube(path)
    assert back.size == lut.size
    assert float(np.abs(back.table - lut.table).max()) < 1e-6


@pytest.mark.parametrize(
    ("header", "message"),
    [
        ("LUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 2 2 2", "DOMAIN_MAX"),
        ("LUT_3D_SIZE 3", "expected 27 rows"),
        ("LUT_1D_SIZE 2", "unsupported"),
    ],
)
def test_read_cube_rejects_what_it_cannot_honor(tmp_path: Path, header: str, message: str) -> None:
    path = tmp_path / "bad.cube"
    rows = "\n".join("0 0 0" for _ in range(8))
    path.write_text(f"# comment\n{header}\n{rows}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_cube(path)
