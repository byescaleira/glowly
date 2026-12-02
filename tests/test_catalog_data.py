from pathlib import Path

from glowly.catalog.docs import INTRO_TEMPLATE, LOOKS_DOC, docs_are_current
from glowly.catalog.loader import Catalog, load_catalog
from glowly.catalog.rules import load_forbidden_phrases
from glowly.catalog.schema import SCHEMA_FILE, schema_is_current, stale_schemas
from glowly.catalog.validate import validate_catalog
from glowly.guard.names import load_hashes, scan_repository
from glowly.models.enums import LookStatus

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CORE = [
    "riviera",
    "poolside",
    "alpine",
    "ember",
    "neon",
    "umbrella",
    "prism",
    "asphalt",
    "petal",
    "linen",
    "honey",
    "tungsten",
]


def _catalog() -> Catalog:
    catalog, issues = load_catalog(DATA)
    assert issues == []
    assert catalog is not None
    return catalog


def test_catalog_has_the_twelve_core_and_twenty_beta_looks() -> None:
    catalog = _catalog()
    assert catalog.data_version == "0.2.0"
    assert len(catalog.looks) == 32
    core = [look.codename for look in catalog.looks if look.status is LookStatus.CORE]
    beta = [look for look in catalog.looks if look.status is LookStatus.BETA]
    assert core == CORE
    assert len(beta) == 20
    assert [look.order for look in catalog.looks] == list(range(1, 33))


def test_variants_point_to_their_origin() -> None:
    catalog = _catalog()
    variants = {look.codename: look.variant_of for look in catalog.looks if look.variant_of}
    assert variants == {"poolside-faded": "poolside", "fjord": "ember"}


def test_recipe_looks_are_the_two_film_recipes() -> None:
    catalog = _catalog()
    recipes = [look.codename for look in catalog.looks if look.provenance == "recipe"]
    assert recipes == ["honey", "tungsten"]


def test_real_catalog_passes_every_rule() -> None:
    catalog = _catalog()
    phrases, issues = load_forbidden_phrases(DATA)
    assert issues == []
    hashes = load_hashes(DATA / "guards" / "names.sha256")
    assert len(hashes) > 50
    assert validate_catalog(catalog, phrases, hashes) == []


def test_generated_files_are_current() -> None:
    catalog = _catalog()
    intro = (ROOT / INTRO_TEMPLATE).read_text(encoding="utf-8")
    assert schema_is_current(DATA / SCHEMA_FILE)
    assert stale_schemas(DATA) == []
    assert docs_are_current(ROOT / LOOKS_DOC, catalog, intro)


def test_repository_has_no_listed_names() -> None:
    hashes = load_hashes(DATA / "guards" / "names.sha256")
    hits, scanned = scan_repository(ROOT, hashes)
    assert hits == []
    assert scanned > 50
