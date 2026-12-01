import json
from pathlib import Path

from glowly.catalog.docs import describe_scenes, docs_are_current, render_looks_md
from glowly.catalog.loader import Catalog
from glowly.catalog.schema import look_schema, render_schema, schema_is_current, write_schema
from glowly.models.look import Look, SceneSet
from tests.factories import look_data


def _catalog() -> Catalog:
    core = Look.model_validate(look_data("alpha", 1))
    beta = Look.model_validate(
        look_data("beta", 2, status="beta", variant_of="alpha", summary="Pipe | inside text.")
    )
    return Catalog("0.1.0", (core, beta), (Path("a.yaml"), Path("b.yaml")))


def test_schema_declares_dialect_and_forbids_extra_fields() -> None:
    schema = look_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["title"] == "Glowly look"
    assert schema["additionalProperties"] is False
    required = schema["required"]
    assert isinstance(required, list)
    assert "codename" in required


def test_schema_render_is_canonical(tmp_path: Path) -> None:
    path = tmp_path / "schema" / "look.schema.json"
    assert not schema_is_current(path)
    write_schema(path)
    assert schema_is_current(path)
    assert json.loads(path.read_text("utf-8")) == json.loads(render_schema())
    path.write_text("{}\n", "utf-8")
    assert not schema_is_current(path)


def test_docs_render_is_deterministic(tmp_path: Path) -> None:
    catalog = _catalog()
    first = render_looks_md(catalog, "# Looks\n")
    assert first == render_looks_md(catalog, "# Looks\n")
    assert "| `alpha` | Warm sun with soft shadows and natural skin. | beach |" in first
    assert "Pipe \\| inside text." in first
    assert "| `alpha` |" in first.split("## Beta (1)")[1]
    assert first.endswith("Data version 0.1.0.\n")
    path = tmp_path / "looks.md"
    path.write_text(first, "utf-8")
    assert docs_are_current(path, catalog, "# Looks\n")
    path.write_text(first + "edited\n", "utf-8")
    assert not docs_are_current(path, catalog, "# Looks\n")


def test_describe_scenes_reads_every_field() -> None:
    scenes = SceneSet.model_validate(
        {
            "scene_type": ["street_night"],
            "setting": ["indoor"],
            "time_of_day": ["golden_hour"],
            "light_quality": ["hard"],
            "light_sources": ["overcast", "sun", "neon"],
            "framing": ["closeup"],
        }
    )
    assert describe_scenes(scenes) == [
        "street night",
        "indoor",
        "golden hour",
        "hard light",
        "overcast",
        "sunlight",
        "neon light",
        "closeup",
    ]
