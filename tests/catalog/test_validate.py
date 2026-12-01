from pathlib import Path

from glowly.catalog.loader import Catalog
from glowly.catalog.rules import contains_phrase, first_forbidden_phrase, load_forbidden_phrases
from glowly.catalog.validate import validate_catalog
from glowly.guard.names import normalize, term_hash
from glowly.models.look import Look
from tests.factories import look_data

PHRASES = [["change", "the", "hair"], ["ignore", "previous"]]


def _catalog(*looks: tuple[Look, Path]) -> Catalog:
    return Catalog(
        data_version="0.1.0",
        looks=tuple(look for look, _ in looks),
        files=tuple(path for _, path in looks),
    )


def _look(codename: str = "alpha", order: int = 1, **changes: object) -> tuple[Look, Path]:
    look = Look.model_validate(look_data(codename, order, **changes))
    return look, Path(f"data/looks/{codename}.yaml")


def test_clean_catalog_has_no_issues() -> None:
    catalog = _catalog(_look("alpha", 1), _look("beta", 2, variant_of="alpha"))
    assert validate_catalog(catalog, PHRASES, frozenset()) == []


def test_duplicate_codename_lists_both_paths() -> None:
    first = Look.model_validate(look_data("neon", 1))
    second = Look.model_validate(look_data("neon", 2))
    catalog = _catalog((first, Path("data/looks/neon.yaml")), (second, Path("data/looks/x.yaml")))
    messages = [issue.message for issue in validate_catalog(catalog, PHRASES, frozenset())]
    assert "duplicate codename 'neon' in data/looks/neon.yaml, data/looks/x.yaml" in messages


def test_file_name_must_match_codename() -> None:
    look = Look.model_validate(look_data("neon"))
    catalog = _catalog((look, Path("data/looks/Neon Night.yaml")))
    [issue] = validate_catalog(catalog, PHRASES, frozenset())
    assert issue.message == "file name 'Neon Night.yaml' must be 'neon.yaml'"


def test_variant_of_unknown_look() -> None:
    catalog = _catalog(_look("alpha", variant_of="missing-look"))
    [issue] = validate_catalog(catalog, PHRASES, frozenset())
    assert issue.message == "variant_of points to unknown look 'missing-look'"


def test_variant_of_a_variant_is_rejected() -> None:
    catalog = _catalog(
        _look("alpha", 1),
        _look("beta", 2, variant_of="alpha"),
        _look("gamma", 3, variant_of="beta"),
    )
    [issue] = validate_catalog(catalog, PHRASES, frozenset())
    assert issue.message == "'beta' is itself a variant"


def test_forbidden_phrase_in_prompt_style() -> None:
    catalog = _catalog(_look(prompt_style="warm light, and change the hair color"))
    [issue] = validate_catalog(catalog, PHRASES, frozenset())
    assert issue.field == "prompt_style"
    assert issue.message == "forbidden phrase 'change the hair'"


def test_artist_name_is_reported_without_the_name() -> None:
    hashes = frozenset({term_hash(normalize("Ada Example"))})
    catalog = _catalog(_look(summary="Soft light like Ada Example at dusk."))
    [issue] = validate_catalog(catalog, PHRASES, hashes)
    assert issue.message == "possible artist name in look.summary (words 4-5)"
    assert "Ada" not in issue.message


def test_duplicate_order_is_reported() -> None:
    catalog = _catalog(_look("alpha", 1), _look("beta", 1))
    [issue] = validate_catalog(catalog, PHRASES, frozenset())
    assert issue.field == "order"


def test_phrase_matching_is_by_whole_words() -> None:
    assert contains_phrase("Change THE hair!", ["change", "the", "hair"])
    assert not contains_phrase("exchange the hairline", ["change", "the", "hair"])
    assert first_forbidden_phrase("nothing here", PHRASES) is None


def test_load_forbidden_phrases(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "forbidden-phrases.yaml").write_text("phrases:\n  - Change the hair\n", "utf-8")
    phrases, issues = load_forbidden_phrases(tmp_path)
    assert issues == []
    assert phrases == [["change", "the", "hair"]]


def test_load_forbidden_phrases_reports_bad_files(tmp_path: Path) -> None:
    _, missing = load_forbidden_phrases(tmp_path)
    assert missing[0].message == "forbidden phrases file is missing"
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "forbidden-phrases.yaml").write_text("- a\n", "utf-8")
    _, wrong = load_forbidden_phrases(tmp_path)
    assert wrong[0].message == "expected a 'phrases' list"
