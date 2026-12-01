from pathlib import Path

from glowly.catalog.loader import Catalog
from glowly.models.enums import LightSource, LookStatus
from glowly.models.look import Look, SceneSet

LOOKS_DOC = Path("docs") / "looks.md"
INTRO_TEMPLATE = Path("docs") / "templates" / "looks-intro.md"

CORE_HEADER = (
    "| Look | Light and color | Best for | Fails on | Transfer | Provenance |\n"
    "| --- | --- | --- | --- | --- | --- |"
)
BETA_HEADER = (
    "| Look | Light and color | Best for | Transfer | Variant of |\n| --- | --- | --- | --- | --- |"
)


def _words(value: str) -> str:
    return value.replace("_", " ")


SOURCE_LABELS = {LightSource.OVERCAST: "overcast", LightSource.SUN: "sunlight"}


def _source(source: LightSource) -> str:
    return SOURCE_LABELS.get(source, f"{_words(source)} light")


def describe_scenes(scenes: SceneSet) -> list[str]:
    parts = [_words(value) for value in scenes.scene_type]
    parts += [_words(value) for value in scenes.setting]
    parts += [_words(value) for value in scenes.time_of_day]
    parts += [f"{_words(value)} light" for value in scenes.light_quality]
    parts += [_source(value) for value in scenes.light_sources]
    parts += [_words(value) for value in scenes.framing]
    return list(dict.fromkeys(parts))


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _join(parts: list[str], empty: str) -> str:
    return ", ".join(parts) if parts else empty


def _core_row(look: Look) -> str:
    cells = [
        f"`{look.codename}`",
        _cell(look.summary),
        _join(describe_scenes(look.fit.good_for), "any scene"),
        _join(describe_scenes(look.fit.bad_for), "nothing known yet"),
        str(look.transferable),
        str(look.provenance),
    ]
    return "| " + " | ".join(cells) + " |"


def _beta_row(look: Look) -> str:
    cells = [
        f"`{look.codename}`",
        _cell(look.summary),
        _join(describe_scenes(look.fit.good_for), "any scene"),
        str(look.transferable),
        f"`{look.variant_of}`" if look.variant_of else "",
    ]
    return "| " + " | ".join(cells) + " |"


def render_looks_md(catalog: Catalog, intro: str) -> str:
    core = [look for look in catalog.looks if look.status is LookStatus.CORE]
    beta = [look for look in catalog.looks if look.status is LookStatus.BETA]
    lines = [intro.rstrip("\n"), "", f"## Core ({len(core)})", "", CORE_HEADER]
    lines += [_core_row(look) for look in core]
    lines += ["", f"## Beta ({len(beta)})", "", BETA_HEADER]
    lines += [_beta_row(look) for look in beta]
    lines += ["", f"Data version {catalog.data_version}."]
    return "\n".join(lines) + "\n"


def docs_are_current(path: Path, catalog: Catalog, intro: str) -> bool:
    return path.is_file() and path.read_text(encoding="utf-8") == render_looks_md(catalog, intro)
