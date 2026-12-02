import json
import shutil
from pathlib import Path

import yaml

from glowly.catalog.rules import load_rules
from glowly.models.enums import Mode

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def copy_rules(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    shutil.copytree(DATA / "rules", data_dir / "rules")
    return data_dir


def rewrite(path: Path, change: dict[str, object]) -> None:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw.update(change)
    path.write_text(json.dumps(raw), encoding="utf-8")


def test_the_real_rules_load() -> None:
    rules, issues = load_rules(DATA)
    assert issues == []
    assert rules is not None
    assert rules.retry.max_attempts == 3
    assert rules.retry.fallback == (Mode.LUT, Mode.PARAMETRIC)
    assert rules.engine.transfer.cells == 16
    assert rules.engine.transfer.bins == 8
    assert rules.engine.lut.size == 33
    assert rules.qc.model.coarse_long_side == 256
    assert rules.qc.model.min_valid_share == 0.60
    assert rules.qc.final.look_delta_e == 4.0


def test_unknown_field_names_the_file(tmp_path: Path) -> None:
    data_dir = copy_rules(tmp_path)
    rewrite(data_dir / "rules" / "qc.yaml", {"surprise": 1})
    rules, issues = load_rules(data_dir)
    assert rules is None
    assert any(
        issue.path.name == "qc.yaml" and "unknown field" in issue.message for issue in issues
    )


def test_max_attempts_is_limited_to_three(tmp_path: Path) -> None:
    data_dir = copy_rules(tmp_path)
    rewrite(data_dir / "rules" / "retry.yaml", {"max_attempts": 4})
    rules, issues = load_rules(data_dir)
    assert rules is None
    assert [issue.field for issue in issues] == ["max_attempts"]
    assert issues[0].path.name == "retry.yaml"


def test_fallback_must_end_with_parametric(tmp_path: Path) -> None:
    data_dir = copy_rules(tmp_path)
    rewrite(data_dir / "rules" / "retry.yaml", {"fallback": ["lut"]})
    rules, issues = load_rules(data_dir)
    assert rules is None
    assert issues


def test_missing_file_is_reported(tmp_path: Path) -> None:
    data_dir = copy_rules(tmp_path)
    (data_dir / "rules" / "engine.yaml").unlink()
    rules, issues = load_rules(data_dir)
    assert rules is None
    assert any("engine.yaml is missing" in issue.message for issue in issues)
