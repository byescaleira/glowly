import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from glowly import cli
from glowly.cli import app
from glowly.guard.names import normalize, term_hash
from tests.factories import look_data, set_path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WIDE = {"COLUMNS": "240", "NO_COLOR": "1"}
runner = CliRunner()


def invoke(*args: str) -> Result:
    return runner.invoke(app, list(args), env=WIDE)


def make_data(root: Path, looks: list[dict[str, object]], hashes: list[str] | None = None) -> Path:
    data_dir = root / "data"
    (data_dir / "looks").mkdir(parents=True)
    (data_dir / "rules").mkdir()
    (data_dir / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    shutil.copy(DATA / "rules" / "forbidden-phrases.yaml", data_dir / "rules")
    shutil.copy(DATA / "rules" / "preservation.yaml", data_dir / "rules")
    for name in ("engine.yaml", "qc.yaml", "retry.yaml"):
        shutil.copy(DATA / "rules" / name, data_dir / "rules")
    shutil.copytree(DATA / "prompts", data_dir / "prompts")
    for index, look in enumerate(looks):
        name = str(look.pop("_file", f"{look['codename']}.yaml"))
        look.setdefault("order", index + 1)
        (data_dir / "looks" / name).write_text(json.dumps(look), encoding="utf-8")
    if hashes is not None:
        (data_dir / "guards").mkdir()
        (data_dir / "guards" / "names.sha256").write_text(
            "".join(f"{value}\n" for value in hashes), encoding="utf-8"
        )
    return data_dir


def test_version() -> None:
    result = invoke("--version")
    assert result.exit_code == 0
    assert result.output == "glowly 0.3.0\n"


def test_validate_real_catalog() -> None:
    result = invoke("--data-dir", str(DATA), "data", "validate")
    assert result.exit_code == 0
    assert result.output.strip().endswith("32 looks valid, data 0.3.0")


def test_validate_reports_the_range(tmp_path: Path) -> None:
    bad = look_data("alpha")
    set_path(bad, "look.tone.contrast", 1.4)
    data_dir = make_data(tmp_path, [bad])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 1
    assert "alpha.yaml" in result.output
    assert "look.tone.contrast" in result.output
    assert "0..1" in result.output


def test_validate_reports_duplicates_and_file_names(tmp_path: Path) -> None:
    data_dir = make_data(
        tmp_path,
        [
            look_data("neon"),
            look_data("neon", _file="x.yaml"),
            look_data("alpha", _file="A B.yaml"),
        ],
    )
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 1
    assert "duplicate codename 'neon'" in result.output
    assert "file name 'A B.yaml' must be 'alpha.yaml'" in result.output


def test_validate_prints_the_codename_pattern_verbatim(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("Neon_Night", _file="x.yaml")])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 1
    assert "^[a-z][a-z0-9-]{2,23}$" in result.output


def test_validate_reports_unknown_field_and_variant(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha", inspired_by="x")])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 1
    assert "unknown field 'inspired_by'" in result.output
    data_dir = make_data(tmp_path / "second", [look_data("alpha", variant_of="missing-look")])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert "variant_of points to unknown look 'missing-look'" in result.output


def test_validate_reports_forbidden_phrase(tmp_path: Path) -> None:
    look = look_data("alpha", prompt_style="warm light and change the hair color")
    result = invoke("--data-dir", str(make_data(tmp_path, [look])), "data", "validate")
    assert result.exit_code == 1
    assert "forbidden phrase 'change the hair'" in result.output


def test_validate_reports_artist_name_without_it(tmp_path: Path) -> None:
    look = look_data("alpha", summary="Soft light like Ada Example at dusk.")
    data_dir = make_data(tmp_path, [look], [term_hash(normalize("Ada Example"))])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 1
    assert "possible artist name in look.summary (words 4-5)" in result.output
    assert "Ada" not in result.output


def test_looks_filters() -> None:
    result = invoke("--data-dir", str(DATA), "looks", "--status", "core")
    assert result.exit_code == 0
    assert "12 looks" in result.output
    result = invoke("--data-dir", str(DATA), "looks", "--scene", "beach")
    assert result.exit_code == 0
    assert "riviera" in result.output
    assert "neon " not in result.output


def test_look_shows_one_look() -> None:
    result = invoke("--data-dir", str(DATA), "look", "umbrella")
    assert result.exit_code == 0
    assert "umbrella" in result.output
    assert "overcast_soft" in result.output


def test_unknown_look_suggests_close_codenames() -> None:
    result = invoke("--data-dir", str(DATA), "look", "nope")
    assert result.exit_code == 1
    assert "unknown look 'nope'" in result.output
    result = invoke("--data-dir", str(DATA), "look", "umbrela")
    assert "did you mean umbrella" in result.output


def test_docs_and_schema_checks(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha")])
    templates = tmp_path / "docs" / "templates"
    templates.mkdir(parents=True)
    (templates / "looks-intro.md").write_text("# Looks\n", encoding="utf-8")
    stale = invoke("--data-dir", str(data_dir), "data", "docs", "--check")
    assert stale.exit_code == 1
    assert "docs/looks.md is out of date" in stale.output
    assert invoke("--data-dir", str(data_dir), "data", "docs").exit_code == 0
    assert invoke("--data-dir", str(data_dir), "data", "docs", "--check").exit_code == 0
    assert invoke("--data-dir", str(data_dir), "data", "schema", "--check").exit_code == 1
    assert invoke("--data-dir", str(data_dir), "data", "schema").exit_code == 0
    fresh = invoke("--data-dir", str(data_dir), "data", "schema", "--check")
    assert fresh.exit_code == 0
    assert "data/schema is up to date" in fresh.output
    (data_dir / "schema" / "agy-task.schema.json").write_text("{}\n", encoding="utf-8")
    stale = invoke("--data-dir", str(data_dir), "data", "schema", "--check")
    assert stale.exit_code == 1
    assert "data/schema/agy-task.schema.json out of date" in stale.output


def test_docs_without_template_is_a_usage_error(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha")])
    result = invoke("--data-dir", str(data_dir), "data", "docs")
    assert result.exit_code == 2


def test_guard_hash_refuses_a_list_inside_the_repository(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path / "repo", [look_data("alpha")])
    plain = tmp_path / "repo" / "names.txt"
    plain.write_text("Ada Example\n", encoding="utf-8")
    result = invoke(
        "--data-dir", str(data_dir), "guard", "hash", str(plain), "--out", str(tmp_path / "h")
    )
    assert result.exit_code == 2
    assert "the plain list must live outside the repository" in result.output


def test_guard_hash_writes_sorted_hashes(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path / "repo", [look_data("alpha")])
    plain = tmp_path / "names.txt"
    plain.write_text("Bo Sample\nAda Example\nada example\n", encoding="utf-8")
    out = tmp_path / "repo" / "data" / "guards" / "names.sha256"
    result = invoke("--data-dir", str(data_dir), "guard", "hash", str(plain), "--out", str(out))
    assert result.exit_code == 0
    assert "wrote 2 hashes" in result.output
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines == sorted(lines)
    assert len(lines) == 2


def test_guard_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    data_dir = make_data(repo, [look_data("alpha")], [term_hash(normalize("Ada Example"))])
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "notes.md").write_text("clean text\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    clean = invoke("--data-dir", str(data_dir), "guard", "scan")
    assert clean.exit_code == 0
    assert clean.output.startswith("0 hits in ")
    (repo / "notes.md").write_text("one\nlike Ada Example\n", encoding="utf-8")
    dirty = invoke("--data-dir", str(data_dir), "guard", "scan")
    assert dirty.exit_code == 1
    assert "notes.md" in dirty.output
    assert "Ada" not in dirty.output
    monkeypatch.chdir(repo)
    only = invoke("--data-dir", str(data_dir), "guard", "scan", "notes.md")
    assert only.exit_code == 1


def test_guard_scan_needs_the_hash_file(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha")])
    result = invoke("--data-dir", str(data_dir), "guard", "scan")
    assert result.exit_code == 2
    assert "run glowly guard hash" in result.output


def test_missing_data_dir_is_a_usage_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GLOWLY_DATA_DIR", raising=False)
    result = invoke("looks")
    assert result.exit_code == 2
    assert "could not find the Glowly data directory" in result.output


def test_run_hides_traces_unless_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "app", boom)
    monkeypatch.setattr(sys, "argv", ["glowly"])
    with pytest.raises(SystemExit) as caught:
        cli.run()
    assert caught.value.code == 1
    monkeypatch.setattr(sys, "argv", ["glowly", "--debug"])
    with pytest.raises(RuntimeError, match="boom"):
        cli.run()


def test_validate_warns_without_the_hash_file(tmp_path: Path) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha")])
    result = invoke("--data-dir", str(data_dir), "data", "validate")
    assert result.exit_code == 0
    assert "name guard skipped: data/guards/names.sha256 is missing" in result.output
    assert result.output.strip().endswith("1 looks valid, data 0.1.0")


def test_control_characters_never_reach_the_terminal(tmp_path: Path) -> None:
    look = look_data("alpha", summary="Warm light \x1b[2J and soft shadows.")
    result = invoke("--data-dir", str(make_data(tmp_path, [look])), "data", "validate")
    assert result.exit_code == 1
    assert "text has a control character" in result.output
    assert "\x1b" not in result.output


def test_guard_scan_reads_paths_from_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = make_data(tmp_path, [look_data("alpha")], [term_hash(normalize("Ada Example"))])
    work = tmp_path / "work"
    work.mkdir()
    (work / "notes.md").write_text("like Ada\nExample\n", encoding="utf-8")
    monkeypatch.chdir(work)
    found = invoke("--data-dir", str(data_dir), "guard", "scan", "notes.md")
    assert found.exit_code == 1
    assert "Ada" not in found.output
    missing = invoke("--data-dir", str(data_dir), "guard", "scan", "missing.md")
    assert missing.exit_code == 2
    assert "missing.md does not exist" in missing.output
    folder = invoke("--data-dir", str(data_dir), "guard", "scan", ".")
    assert folder.exit_code == 2
    assert "is not a file" in folder.output


def test_guard_hash_refuses_a_list_inside_the_current_git_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    plain = repo / "names.txt"
    plain.write_text("Ada Example\n", encoding="utf-8")
    data_dir = make_data(tmp_path / "elsewhere", [look_data("alpha")])
    monkeypatch.chdir(repo)
    out = tmp_path / "hashes"
    result = invoke("--data-dir", str(data_dir), "guard", "hash", str(plain), "--out", str(out))
    assert result.exit_code == 2
    assert "the plain list must live outside the repository" in result.output
    assert not out.exists()
