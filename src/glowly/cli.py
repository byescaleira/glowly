import difflib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from rich.console import Console
from rich.json import JSON
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from glowly import __version__
from glowly.catalog.docs import INTRO_TEMPLATE, LOOKS_DOC, docs_are_current, render_looks_md
from glowly.catalog.issues import ValidationIssue, printable
from glowly.catalog.loader import Catalog, load_catalog
from glowly.catalog.schema import stale_schemas, write_schemas
from glowly.catalog.validate import validate_catalog
from glowly.guard.names import (
    GuardError,
    GuardHit,
    build_hashes,
    ensure_outside,
    load_hashes,
    repository_root,
    scan_files,
    scan_repository,
)
from glowly.models.enums import Category, LookStatus, SceneType
from glowly.paths import DataDirError, resolve_data_dir
from glowly.prompts.compose import check_prompt_names, load_prompts

HASHES_FILE = Path("guards") / "names.sha256"
HASHES_LABEL = "data/guards/names.sha256"
EXIT_PROBLEMS = 1
EXIT_USAGE = 2

app = typer.Typer(
    name="glowly",
    help="Relight, never retouch. Tools for the Glowly looks and open data.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
data_app = typer.Typer(help="Validate and generate the open data.", no_args_is_help=True)
guard_app = typer.Typer(help="Keep artist names out of the repository.", no_args_is_help=True)
app.add_typer(data_app, name="data")
app.add_typer(guard_app, name="guard")

console = Console(highlight=False)
errors = Console(stderr=True, highlight=False)


@dataclass(frozen=True)
class State:
    data_dir: Path | None
    debug: bool


def _state(ctx: typer.Context) -> State:
    state = ctx.find_root().obj
    return state if isinstance(state, State) else State(data_dir=None, debug=False)


def _plain(text: str) -> str:
    return escape(printable(text))


def _fail(message: str, code: int) -> NoReturn:
    errors.print(f"[bold red]error[/] {_plain(message)}")
    raise typer.Exit(code=code)


def _data_dir(ctx: typer.Context) -> Path:
    try:
        return resolve_data_dir(_state(ctx).data_dir)
    except DataDirError as error:
        _fail(str(error), EXIT_USAGE)


def _print_issues(issues: list[ValidationIssue]) -> None:
    table = Table(title=f"{len(issues)} problems", title_justify="left")
    table.add_column("File")
    table.add_column("Field")
    table.add_column("Problem")
    table.add_column("Fix")
    for issue in issues:
        cells = (str(issue.path), issue.field, issue.message, issue.hint)
        table.add_row(*(_plain(cell) for cell in cells))
    errors.print(table)


def _catalog(ctx: typer.Context) -> tuple[Path, Catalog]:
    data_dir = _data_dir(ctx)
    catalog, issues = load_catalog(data_dir)
    if catalog is None:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    return data_dir, catalog


def _hashes(data_dir: Path, required: bool) -> frozenset[str]:
    path = data_dir / HASHES_FILE
    if not path.is_file():
        if required:
            _fail(f"{path} is missing; run glowly guard hash", EXIT_USAGE)
        errors.print(f"[yellow]warning[/] name guard skipped: {HASHES_LABEL} is missing")
        return frozenset()
    try:
        return load_hashes(path)
    except GuardError as error:
        _fail(str(error), EXIT_PROBLEMS)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"glowly {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
    data_dir: Annotated[
        Path | None,
        typer.Option("--data-dir", help="Folder with VERSION and looks/ (default: search up)."),
    ] = None,
    debug: Annotated[bool, typer.Option("--debug", help="Show full error traces.")] = False,
) -> None:
    ctx.obj = State(data_dir=data_dir, debug=debug)


@app.command("looks", help="List the looks, optionally filtered.")
def list_looks(
    ctx: typer.Context,
    status: Annotated[LookStatus | None, typer.Option(help="core or beta.")] = None,
    category: Annotated[Category | None, typer.Option(help="Look category.")] = None,
    scene: Annotated[SceneType | None, typer.Option(help="Scene the look is good for.")] = None,
) -> None:
    _, catalog = _catalog(ctx)
    looks = [
        look
        for look in catalog.looks
        if (status is None or look.status is status)
        and (category is None or look.category is category)
        and (scene is None or scene in look.fit.good_for.scene_type)
    ]
    table = Table(title=f"{len(looks)} looks", title_justify="left")
    table.add_column("Look", style="bold")
    table.add_column("Category")
    table.add_column("Status")
    table.add_column("Transfer")
    table.add_column("Summary")
    for look in looks:
        cells = (look.codename, look.category, look.status, look.transferable, look.summary)
        table.add_row(*(_plain(cell) for cell in cells))
    console.print(table)


@app.command("look", help="Show one look.")
def show_look(
    ctx: typer.Context,
    codename: Annotated[str, typer.Argument(help="Codename of the look.")],
) -> None:
    _, catalog = _catalog(ctx)
    look = catalog.by_codename(codename)
    if look is None:
        known = [item.codename for item in catalog.looks]
        close = difflib.get_close_matches(codename, known, n=3, cutoff=0.4)
        suggestion = f"; did you mean {', '.join(close)}?" if close else ""
        _fail(f"unknown look '{codename}'{suggestion}", EXIT_PROBLEMS)
    details = look.model_dump(
        mode="json",
        include={"category", "status", "variant_of", "look", "fit", "provenance", "transferable"},
    )
    panel = Panel(_plain(look.summary), title=_plain(look.codename), title_align="left")
    console.print(panel)
    console.print(JSON.from_data(details))


@data_app.command("validate", help="Validate the looks, the rules and the name guard.")
def validate(ctx: typer.Context) -> None:
    data_dir, catalog = _catalog(ctx)
    hashes = _hashes(data_dir, required=False)
    prompts, issues = load_prompts(data_dir)
    phrases = prompts.phrases if prompts is not None else []
    issues = issues + validate_catalog(catalog, phrases, hashes)
    if prompts is not None:
        issues = issues + check_prompt_names(prompts, data_dir, hashes)
    if issues:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    typer.echo(f"{len(catalog.looks)} looks valid, data {catalog.data_version}")


@data_app.command("docs", help="Generate docs/looks.md from the looks.")
def docs(
    ctx: typer.Context,
    check: Annotated[
        bool, typer.Option("--check", help="Fail if the file is out of date.")
    ] = False,
) -> None:
    data_dir, catalog = _catalog(ctx)
    root = data_dir.parent
    template = root / INTRO_TEMPLATE
    if not template.is_file():
        _fail(f"{INTRO_TEMPLATE} is missing", EXIT_USAGE)
    intro = template.read_text(encoding="utf-8")
    target = root / LOOKS_DOC
    if check:
        if not docs_are_current(target, catalog, intro):
            _fail(f"{LOOKS_DOC} is out of date; run glowly data docs", EXIT_PROBLEMS)
        typer.echo(f"{LOOKS_DOC} is up to date")
        return
    target.write_text(render_looks_md(catalog, intro), encoding="utf-8")
    typer.echo(f"wrote {LOOKS_DOC}")


@data_app.command("schema", help="Generate the JSON Schemas in data/schema from the models.")
def schema(
    ctx: typer.Context,
    check: Annotated[
        bool, typer.Option("--check", help="Fail if a schema is out of date.")
    ] = False,
) -> None:
    data_dir = _data_dir(ctx)
    if check:
        stale = stale_schemas(data_dir)
        if stale:
            names = ", ".join(f"data/{path}" for path in stale)
            _fail(f"{names} out of date; run glowly data schema", EXIT_PROBLEMS)
        typer.echo("data/schema is up to date")
        return
    written = write_schemas(data_dir)
    typer.echo(f"wrote {len(written)} schemas to data/schema")


def _print_hits(hits: list[GuardHit]) -> None:
    table = Table(title=f"{len(hits)} possible artist names", title_justify="left")
    table.add_column("File")
    table.add_column("Line", justify="right")
    table.add_column("Column", justify="right")
    table.add_column("Words", justify="right")
    for hit in hits:
        table.add_row(_plain(str(hit.path)), str(hit.line), str(hit.column), str(hit.words))
    errors.print(table)


@guard_app.command("hash", help="Hash a plain list of names kept outside the repository.")
def guard_hash(
    ctx: typer.Context,
    plain_list: Annotated[Path, typer.Argument(help="Plain list, one name per line.")],
    out: Annotated[Path, typer.Option("--out", help="Where to write the hashes.")],
) -> None:
    root = _data_dir(ctx).parent
    git_root = repository_root(Path.cwd())
    try:
        if git_root is not None:
            ensure_outside(plain_list, git_root)
        hashes = build_hashes(plain_list, root)
    except GuardError as error:
        _fail(str(error), EXIT_USAGE)
    except OSError as error:
        _fail(f"could not read the plain list: {error.strerror}", EXIT_USAGE)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{value}\n" for value in hashes), encoding="utf-8")
    typer.echo(f"wrote {len(hashes)} hashes to {out}")


def _existing_files(paths: list[Path], base: Path) -> list[Path]:
    for path in paths:
        target = base / path
        if not target.exists():
            _fail(f"{path} does not exist", EXIT_USAGE)
        if not target.is_file():
            _fail(f"{path} is not a file", EXIT_USAGE)
    return paths


@guard_app.command("scan", help="Scan tracked text files for possible artist names.")
def guard_scan(
    ctx: typer.Context,
    paths: Annotated[
        list[Path] | None,
        typer.Argument(
            help="Files to scan, from the current folder (default: every tracked file)."
        ),
    ] = None,
) -> None:
    data_dir = _data_dir(ctx)
    hashes = _hashes(data_dir, required=True)
    try:
        if paths:
            cwd = Path.cwd()
            hits, scanned = scan_files(cwd, _existing_files(paths, cwd), hashes)
            label = "text files"
        else:
            hits, scanned = scan_repository(data_dir.parent, hashes)
            label = "tracked text files"
    except GuardError as error:
        _fail(str(error), EXIT_USAGE)
    if hits:
        _print_hits(hits)
        raise typer.Exit(code=EXIT_PROBLEMS)
    typer.echo(f"0 hits in {scanned} {label}")


def run() -> None:
    try:
        app()
    except Exception as error:
        if "--debug" in sys.argv:
            raise
        errors.print(f"[bold red]error[/] {_plain(str(error))}")
        raise SystemExit(EXIT_PROBLEMS) from None
