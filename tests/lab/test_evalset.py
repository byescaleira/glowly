import json
from pathlib import Path

from glowly.lab.evalset import load_eval_set, select_photos


def labels(framing: str = "closeup", scene: str = "beach", **changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "scene_type": scene,
        "setting": "outdoor",
        "time_of_day": "afternoon",
        "light_quality": "soft",
        "light_sources": ["sun"],
        "framing": framing,
        "people": 1,
        "consent": "written",
        "notes": "red jacket",
    }
    data.update(changes)
    return data


def add_photo(root: Path, name: str, data: dict[str, object] | None = None) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "photo.jpg").write_bytes(b"jpeg")
    if data is not None:
        (folder / "labels.yaml").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_loads_a_valid_photo(tmp_path: Path) -> None:
    add_photo(tmp_path, "01-closeup-beach", labels())
    photos, issues = load_eval_set(tmp_path)
    assert issues == []
    [photo] = photos
    assert photo.id == "01-closeup-beach"
    assert photo.path.name == "photo.jpg"


def test_rejects_folders_outside_the_pattern(tmp_path: Path) -> None:
    add_photo(tmp_path, "praia-ana", labels())
    photos, issues = load_eval_set(tmp_path)
    assert photos == []
    assert issues[0].message == "folder name must match NN-<framing>-<scene>"


def test_people_need_written_consent(tmp_path: Path) -> None:
    add_photo(tmp_path, "01-closeup-beach", labels(consent="not_applicable"))
    _, issues = load_eval_set(tmp_path)
    assert "people > 0 needs consent: written" in issues[0].message


def test_one_photo_and_labels_are_required(tmp_path: Path) -> None:
    folder = add_photo(tmp_path, "01-closeup-beach", labels())
    (folder / "photo.heic").write_bytes(b"heic")
    add_photo(tmp_path, "02-medium-beach")
    _, issues = load_eval_set(tmp_path)
    messages = sorted(issue.message for issue in issues)
    assert messages == [
        "expected exactly one photo (photo.jpg, photo.heic, photo.png, photo.tiff)",
        "labels.yaml is missing",
    ]


def test_folder_name_must_agree_with_labels(tmp_path: Path) -> None:
    add_photo(tmp_path, "01-medium-beach", labels())
    _, issues = load_eval_set(tmp_path)
    assert issues[0].message == "folder name says medium/beach but labels say closeup/beach"


def test_missing_folder(tmp_path: Path) -> None:
    _, issues = load_eval_set(tmp_path / "nope")
    assert issues[0].message == "evaluation folder is missing"


def test_selection_rotates_framings_and_keeps_a_small_photo(tmp_path: Path) -> None:
    names = [
        ("01-closeup-beach", "closeup", "beach"),
        ("02-closeup-studio", "closeup", "studio"),
        ("03-medium-beach", "medium", "beach"),
        ("04-medium-beach", "medium", "beach"),
        ("05-full_body-beach", "full_body", "beach"),
        ("06-group-event", "group", "event"),
    ]
    for name, framing, scene in names:
        add_photo(tmp_path, name, labels(framing, scene))
    photos, issues = load_eval_set(tmp_path)
    assert issues == []
    chosen = select_photos(photos, 4, frozenset())
    assert [photo.id for photo in chosen] == [
        "01-closeup-beach",
        "03-medium-beach",
        "05-full_body-beach",
        "06-group-event",
    ]
    with_small = select_photos(photos, 4, frozenset({"04-medium-beach"}))
    assert "04-medium-beach" in [photo.id for photo in with_small]
    assert len(select_photos(photos, 10, frozenset())) == 6
