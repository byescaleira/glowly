import os
import time
from pathlib import Path

import pytest

from glowly.providers.agy_store import (
    CopyError,
    conversation_ids,
    copy_regular,
    existing_conversations,
    find_artifact,
    remove_conversation_folders,
    subagents_of,
)

MAIN = "00000000-0000-4000-8000-0000000000a1"
OTHER = "00000000-0000-4000-8000-0000000000b2"


@pytest.fixture
def brain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = tmp_path / ".gemini" / "antigravity-cli" / "brain"
    (folder / MAIN).mkdir(parents=True)
    (folder / OTHER).mkdir(parents=True)
    return folder


def write(path: Path, size: int = 10) -> Path:
    path.write_bytes(b"x" * size)
    return path


def test_the_newest_reported_image_of_the_task_conversation_wins(brain: Path) -> None:
    old = write(brain / MAIN / "out_1.jpg")
    os.utime(old, (time.time() - 5, time.time() - 5))
    new = write(brain / MAIN / "out_2.png")
    text = f"see [a](file://{old}) and [b](file://{new})."
    assert find_artifact(text, [MAIN], time.time() - 60) == new


def test_images_from_other_places_are_refused(brain: Path, tmp_path: Path) -> None:
    since = time.time() - 60
    other = write(brain / OTHER / "out.jpg")
    assert find_artifact(f"file://{other}", [MAIN], since) is None
    outside = write(tmp_path / "out.jpg")
    assert find_artifact(f"file://{outside}", [MAIN], since) is None
    note = write(brain / MAIN / "notes.txt")
    assert find_artifact(f"file://{note}", [MAIN], since) is None
    empty = write(brain / MAIN / "empty.jpg", 0)
    assert find_artifact(f"file://{empty}", [MAIN], since) is None
    climb = f"file://{brain}/{MAIN}/../{OTHER}/out.jpg"
    assert find_artifact(climb, [MAIN], since) is None


def test_old_files_and_links_are_refused(brain: Path, tmp_path: Path) -> None:
    stale = write(brain / MAIN / "stale.jpg")
    assert find_artifact(f"file://{stale}", [MAIN], time.time() + 60) is None
    target = write(tmp_path / "secret.jpg")
    link = brain / MAIN / "link.jpg"
    link.symlink_to(target)
    assert find_artifact(f"file://{link}", [MAIN], time.time() - 60) is None


def test_only_uuid_conversation_ids_pass() -> None:
    assert conversation_ids([MAIN, "--older-than=0s", "../x", MAIN, ""]) == [MAIN]


def test_a_name_cited_in_the_wrong_task_folder_is_found_in_the_right_one(brain: Path) -> None:
    saved = write(brain / MAIN / "out_9.jpg")
    cited = f"[out_9.jpg](file://{brain}/{OTHER}/out_9.jpg)"
    assert find_artifact(cited, [MAIN, OTHER], time.time() - 60) == saved
    assert find_artifact(cited, [OTHER], time.time() - 60) is None


def test_only_the_task_folders_are_removed(brain: Path, tmp_path: Path) -> None:
    write(brain / MAIN / "out.jpg")
    target = tmp_path / "kept"
    target.mkdir()
    link = brain / "0f5ec2dc-ea7f-4313-9d99-f998de20cf1a"
    link.symlink_to(target)
    removed = remove_conversation_folders([MAIN, "../..", str(link.name), "nope"])
    assert removed == [MAIN]
    assert not (brain / MAIN).exists()
    assert (brain / OTHER).is_dir()
    assert target.is_dir()


def test_existing_and_subagent_conversations_are_listed(brain: Path) -> None:
    (brain / "notes").mkdir()
    assert existing_conversations() == {MAIN, OTHER}
    records = brain / MAIN / ".system_generated" / "subagents"
    records.mkdir(parents=True)
    write(records / f"{OTHER}.json")
    write(records / "not-an-id.json")
    assert subagents_of(MAIN) == [OTHER]
    assert subagents_of("../x") == []


def test_copy_refuses_links_and_large_files(tmp_path: Path) -> None:
    source = write(tmp_path / "out.jpg", 10)
    copy_regular(source, tmp_path / "copy.jpg", 100)
    assert (tmp_path / "copy.jpg").read_bytes() == b"x" * 10
    link = tmp_path / "link.jpg"
    link.symlink_to(source)
    with pytest.raises(CopyError):
        copy_regular(link, tmp_path / "other.jpg", 100)
    with pytest.raises(CopyError):
        copy_regular(source, tmp_path / "big.jpg", 5)


def test_ids_with_a_trailing_newline_are_refused() -> None:
    assert conversation_ids([f"{MAIN}\n"]) == []
