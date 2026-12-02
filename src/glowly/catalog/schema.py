import json
from pathlib import Path

from pydantic import BaseModel

from glowly.models.look import Look
from glowly.models.rules import EngineRules, QcRules, RetryRules
from glowly.prompts.models import AgyTask, EditPrompt, Preservation

SCHEMA_DIR = Path("schema")
SCHEMA_FILE = SCHEMA_DIR / "look.schema.json"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_BASE = "https://raw.githubusercontent.com/byescaleira/glowly/main/data/schema/"
SCHEMAS: dict[str, tuple[type[BaseModel], str]] = {
    "look": (Look, "Glowly look"),
    "edit-prompt": (EditPrompt, "Glowly edit prompt"),
    "agy-task": (AgyTask, "Glowly Antigravity task"),
    "preservation": (Preservation, "Glowly preservation rules"),
    "engine": (EngineRules, "Glowly engine rules"),
    "qc": (QcRules, "Glowly quality check thresholds"),
    "retry": (RetryRules, "Glowly retry rules"),
}


def schema_file(name: str) -> Path:
    return SCHEMA_DIR / f"{name}.schema.json"


def model_schema(name: str = "look") -> dict[str, object]:
    model, title = SCHEMAS[name]
    generated: dict[str, object] = model.model_json_schema(mode="validation")
    body = {key: value for key, value in generated.items() if key != "title"}
    schema_id = SCHEMA_BASE + schema_file(name).name
    return {"$schema": SCHEMA_DIALECT, "$id": schema_id, "title": title, **body}


def look_schema() -> dict[str, object]:
    return model_schema("look")


def render_schema(name: str = "look") -> str:
    return json.dumps(model_schema(name), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_schema(path: Path, name: str = "look") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_schema(name), encoding="utf-8")


def schema_is_current(path: Path, name: str = "look") -> bool:
    return path.is_file() and path.read_text(encoding="utf-8") == render_schema(name)


def write_schemas(data_dir: Path) -> list[Path]:
    written: list[Path] = []
    for name in SCHEMAS:
        path = data_dir / schema_file(name)
        write_schema(path, name)
        written.append(path)
    return written


def stale_schemas(data_dir: Path) -> list[Path]:
    return [
        schema_file(name)
        for name in SCHEMAS
        if not schema_is_current(data_dir / schema_file(name), name)
    ]
