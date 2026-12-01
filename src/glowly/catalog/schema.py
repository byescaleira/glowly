import json
from pathlib import Path
from typing import Any

from glowly.models.look import Look

SCHEMA_FILE = Path("schema") / "look.schema.json"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ID = "https://raw.githubusercontent.com/byescaleira/glowly/main/data/schema/look.schema.json"


def look_schema() -> dict[str, Any]:
    generated = Look.model_json_schema(mode="validation")
    body = {key: value for key, value in generated.items() if key != "title"}
    return {"$schema": SCHEMA_DIALECT, "$id": SCHEMA_ID, "title": "Glowly look", **body}


def render_schema() -> str:
    return json.dumps(look_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_schema(), encoding="utf-8")


def schema_is_current(path: Path) -> bool:
    return path.is_file() and path.read_text(encoding="utf-8") == render_schema()
