from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pytest
from numpy.typing import NDArray

from glowly.catalog.rules import load_rules
from glowly.models.rules import LutRules
from glowly.vision.cdl import NAMESPACE, Cdl, apply_cdl, fit_cdl, write_cdl

Float = NDArray[np.float32]

DATA = Path(__file__).resolve().parents[2] / "data"
KNOWN = Cdl((1.10, 0.95, 0.90), (0.02, 0.0, -0.01), (0.90, 1.00, 1.10), 0.8)
NAMES = {"cdl": NAMESPACE}


def lut_rules() -> LutRules:
    loaded, issues = load_rules(DATA)
    assert issues == []
    assert loaded is not None
    return loaded.engine.lut


def random_image(seed: int) -> Float:
    return np.random.default_rng(seed).random((256, 256, 3)).astype(np.float32)


def parameters(cdl: Cdl) -> tuple[float, ...]:
    return (*cdl.slope, *cdl.offset, *cdl.power, cdl.saturation)


def test_apply_cdl_follows_the_asc_formula() -> None:
    cdl = Cdl((1.2, 1.0, 0.8), (0.05, 0.0, -0.1), (1.0, 2.0, 0.5), 0.5)
    pixel = np.array([[[0.5, 0.25, 0.75]]], dtype=np.float32)
    graded = np.array([0.65, 0.0625, 0.5**0.5])
    luma = float(graded @ np.array([0.2126, 0.7152, 0.0722]))
    expected = luma + 0.5 * (graded - luma)
    assert apply_cdl(cdl, pixel)[0, 0] == pytest.approx(expected, abs=1e-6)
    clipped = apply_cdl(Cdl((2.0, 2.0, 2.0), (-1.5, 0.0, 0.0), (1.0, 1.0, 1.0), 1.0), pixel)
    assert clipped[0, 0] == pytest.approx([0.0, 0.5, 1.0], abs=1e-6)


def test_identity_cdl_leaves_pixels_alone() -> None:
    image = random_image(1)
    identity = Cdl((1.0, 1.0, 1.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 1.0)
    assert float(np.abs(apply_cdl(identity, image) - image).max()) < 1e-6


def test_fit_cdl_recovers_each_known_parameter() -> None:
    source = random_image(3)
    fitted = fit_cdl(source, apply_cdl(KNOWN, source), np.ones((256, 256), dtype=bool), lut_rules())
    assert parameters(fitted) == pytest.approx(parameters(KNOWN), abs=0.02)


def test_fit_cdl_reads_only_the_valid_pixels() -> None:
    source = random_image(6)
    target = apply_cdl(KNOWN, source)
    target[:, 128:] = random_image(7)[:, 128:]
    mask = np.zeros((256, 256), dtype=bool)
    mask[:, :128] = True
    fitted = fit_cdl(source, target, mask, lut_rules())
    assert parameters(fitted) == pytest.approx(parameters(KNOWN), abs=0.02)


def test_fit_cdl_without_samples_is_the_identity() -> None:
    image = random_image(2)
    fitted = fit_cdl(image, image, np.zeros((256, 256), dtype=bool), lut_rules())
    assert parameters(fitted) == (1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0)


def test_cdl_file_is_asc_xml(tmp_path: Path) -> None:
    path = tmp_path / "look.cdl"
    write_cdl(KNOWN, path, "umbrella")
    root = ElementTree.parse(path).getroot()
    assert root.tag == f"{{{NAMESPACE}}}ColorDecisionList"
    correction = root.find("cdl:ColorDecision/cdl:ColorCorrection", NAMES)
    assert correction is not None
    assert correction.get("id") == "umbrella"
    sop = correction.find("cdl:SOPNode", NAMES)
    assert sop is not None
    assert sop.findtext("cdl:Slope", namespaces=NAMES) == "1.100000 0.950000 0.900000"
    assert sop.findtext("cdl:Offset", namespaces=NAMES) == "0.020000 0.000000 -0.010000"
    assert sop.findtext("cdl:Power", namespaces=NAMES) == "0.900000 1.000000 1.100000"
    saturation = correction.findtext("cdl:SatNode/cdl:Saturation", namespaces=NAMES)
    assert saturation == "0.800000"
