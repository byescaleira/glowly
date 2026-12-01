import json
from pathlib import Path

import pytest

from glowly.catalog.loader import load_catalog
from glowly.paths import DataDirError, find_data_dir, resolve_data_dir
from tests.factories import look_data, set_path


def write_data(root: Path, looks: list[dict[str, object]], version: str = "0.1.0") -> Path:
    data_dir = root / "data"
    (data_dir / "looks").mkdir(parents=True)
    (data_dir / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    for look in looks:
        path = data_dir / "looks" / f"{look['codename']}.yaml"
        path.write_text(json.dumps(look, indent=2), encoding="utf-8")
    return data_dir


def test_loads_looks_in_order(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [look_data("beta", order=2), look_data("alpha", order=1)])
    catalog, issues = load_catalog(data_dir)
    assert issues == []
    assert catalog is not None
    assert catalog.data_version == "0.1.0"
    assert [look.codename for look in catalog.looks] == ["alpha", "beta"]
    assert catalog.by_codename("beta") is catalog.looks[1]
    assert catalog.file_for("alpha") == data_dir / "looks" / "alpha.yaml"
    assert catalog.by_codename("nope") is None


def test_collects_every_problem_before_failing(tmp_path: Path) -> None:
    bad_range = look_data("alpha")
    set_path(bad_range, "look.tone.contrast", 1.4)
    data_dir = write_data(tmp_path, [bad_range, look_data("beta", inspired_by="x")])
    catalog, issues = load_catalog(data_dir)
    assert catalog is None
    assert [issue.field for issue in issues] == ["look.tone.contrast", "inspired_by"]


def test_invalid_yaml_reports_the_line(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [])
    (data_dir / "looks" / "broken.yaml").write_text("codename: [\n", encoding="utf-8")
    _, issues = load_catalog(data_dir)
    assert issues[0].message.startswith("invalid YAML at line")


def test_non_mapping_file_is_rejected(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [])
    (data_dir / "looks" / "list.yaml").write_text("- a\n", encoding="utf-8")
    _, issues = load_catalog(data_dir)
    assert issues[0].message == "a look must be a mapping"


def test_bad_version_is_reported(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [look_data()], version="one")
    _, issues = load_catalog(data_dir)
    assert issues[0].message == "'one' is not a SemVer version"


def test_missing_looks_folder(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    catalog, issues = load_catalog(tmp_path / "data")
    assert catalog is None
    assert issues[0].message == "data/looks is missing"


def test_resolve_data_dir_prefers_option_then_env_then_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = write_data(tmp_path, [])
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.delenv("GLOWLY_DATA_DIR", raising=False)
    assert resolve_data_dir(Path("/explicit")) == Path("/explicit")
    assert find_data_dir(nested) == data_dir
    assert resolve_data_dir(None, cwd=nested) == data_dir
    monkeypatch.setenv("GLOWLY_DATA_DIR", "/from-env")
    assert resolve_data_dir(None, cwd=nested) == Path("/from-env")


def test_resolve_data_dir_fails_with_a_clear_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GLOWLY_DATA_DIR", raising=False)
    with pytest.raises(DataDirError, match="pass --data-dir"):
        resolve_data_dir(None, cwd=tmp_path)


def test_large_file_is_refused_before_parsing(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [])
    (data_dir / "looks" / "big.yaml").write_text("a: [\n" + "x" * 64 * 1024, encoding="utf-8")
    _, issues = load_catalog(data_dir)
    assert [issue.message for issue in issues] == ["file is larger than 64 KiB"]


def test_unreadable_text_is_a_file_problem(tmp_path: Path) -> None:
    data_dir = write_data(tmp_path, [])
    (data_dir / "looks" / "latin.yaml").write_bytes(b"summary: caf\xe9\n")
    (data_dir / "looks" / "huge.yaml").write_text("order: " + "1" * 5000, encoding="utf-8")
    _, issues = load_catalog(data_dir)
    assert [issue.message for issue in issues] == ["invalid YAML", "file is not UTF-8"]
