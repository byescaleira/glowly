import subprocess
from pathlib import Path

import pytest

from glowly.guard.names import (
    GuardError,
    GuardHit,
    build_hashes,
    ensure_outside,
    fold,
    load_hashes,
    normalize,
    repository_root,
    scan_repository,
    scan_text,
    term_hash,
)


def _hashes(*names: str) -> frozenset[str]:
    return frozenset(term_hash(normalize(name)) for name in names)


def test_fold_strips_accents_case_and_symbols() -> None:
    assert fold("Zoë") == "zoe"
    assert fold("ÁNGEL") == "angel"


def test_normalize_splits_handles_and_punctuation() -> None:
    assert normalize("@ada_example, Ada-Example!") == ["ada", "example", "ada", "example"]


def test_scan_finds_a_listed_name_without_returning_it() -> None:
    hits = scan_text("Warm light\nlike Ada Example at dusk", _hashes("Ada Example"))
    assert hits == [GuardHit(path=Path("<text>"), line=2, column=6, words=2)]


def test_scan_finds_names_split_across_lines() -> None:
    hits = scan_text("by Ada\nExample", _hashes("Ada Example"))
    assert hits == [GuardHit(path=Path("<text>"), line=1, column=4, words=2)]


def test_scan_matches_accented_spellings() -> None:
    assert len(scan_text("by Adá Exámple", _hashes("Ada Example"))) == 1


def test_scan_without_hashes_finds_nothing() -> None:
    assert scan_text("Ada Example", frozenset()) == []


def test_build_hashes_refuses_a_list_inside_the_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    plain = repo / "names.txt"
    plain.write_text("Ada Example\n", encoding="utf-8")
    with pytest.raises(GuardError, match="the plain list must live outside the repository"):
        build_hashes(plain, repo)


def test_build_hashes_sorts_and_deduplicates(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    plain = tmp_path / "names.txt"
    plain.write_text("Ada Example\nada example\n\nBo Sample\n", encoding="utf-8")
    hashes = build_hashes(plain, repo)
    assert hashes == sorted(_hashes("Ada Example", "Bo Sample"))


def test_build_hashes_rejects_long_entries(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    plain = tmp_path / "names.txt"
    plain.write_text("one two three four\n", encoding="utf-8")
    with pytest.raises(GuardError, match="more than 3 words"):
        build_hashes(plain, repo)


def test_load_hashes_rejects_garbage(tmp_path: Path) -> None:
    path = tmp_path / "names.sha256"
    path.write_text("not-a-hash\n", encoding="utf-8")
    with pytest.raises(GuardError, match="is not a SHA-256 hash"):
        load_hashes(path)


def test_scan_repository_reads_tracked_text_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "notes.md").write_text("inspired by Ada Example\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("Ada Example\n", encoding="utf-8")
    (tmp_path / "image.bin").write_bytes(b"\0Ada Example")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    hits, scanned = scan_repository(tmp_path, _hashes("Ada Example"))
    assert scanned == 1
    assert hits == [GuardHit(path=Path("notes.md"), line=1, column=13, words=2)]


def test_repository_root(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    nested = tmp_path / "a"
    nested.mkdir()
    root = repository_root(nested)
    assert root is not None
    assert root.resolve() == tmp_path.resolve()
    assert repository_root(tmp_path / "missing") is None


def test_ensure_outside(tmp_path: Path) -> None:
    ensure_outside(tmp_path / "names.txt", tmp_path / "repo")
    with pytest.raises(GuardError, match="must live outside the repository"):
        ensure_outside(tmp_path / "repo" / "names.txt", tmp_path / "repo")
