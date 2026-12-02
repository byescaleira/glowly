import difflib
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, NoReturn

import cv2
import numpy as np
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
from glowly.catalog.rules import load_rules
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
from glowly.lab.canary import (
    RECORD_NAME,
    CanaryVerdict,
    canary_passed,
    load_record,
    run_canary,
    save_record,
)
from glowly.lab.evalset import EvalPhoto, load_eval_set
from glowly.lab.experiments import READY, Experiment, experiment_status, load_experiments
from glowly.lab.quota import QUOTA_FILE, QuotaError, QuotaLedger
from glowly.lab.results import Versions, is_partial, write_results
from glowly.lab.runner import (
    INTERRUPTED_STOP,
    LabError,
    LabInputs,
    Runtime,
    TaskRecord,
    execute,
    plan_run,
)
from glowly.lab.setup import (
    FACE_MODEL_BYTES,
    FACE_MODEL_URL,
    SEGMENTER_MODEL_BYTES,
    SEGMENTER_MODEL_URL,
    SetupError,
    face_model_path,
    face_model_ready,
    install_face_model,
    install_segmenter_model,
    segmenter_model_path,
    segmenter_model_ready,
)
from glowly.models.enums import Category, LookStatus, Mode, SceneType
from glowly.models.look import Look
from glowly.paths import (
    DataDirError,
    agy_path,
    cache_dir,
    eval_dir,
    lab_dir,
    output_dir,
    resolve_data_dir,
    state_dir,
)
from glowly.pipeline.edit import EditError, EditOutcome, EditRequest, Services, edit_photo
from glowly.pipeline.generate import StoredOutput
from glowly.pipeline.metadata import Versions as OutputVersions
from glowly.pipeline.output import OutputFiles, OutputPlan, write_outcome
from glowly.prompts.compose import (
    PromptError,
    Prompts,
    check_prompt_names,
    compose_prompt,
    load_prompts,
    render_task,
)
from glowly.prompts.models import PromptOptions
from glowly.providers.antigravity_cli import (
    NOT_SIGNED_IN,
    Login,
    agy_status,
    policy_fingerprint,
)
from glowly.vision.faces import FaceDetector
from glowly.vision.image import Float, ImageError, image_size, load_image
from glowly.vision.metrics import measure
from glowly.vision.segmentation import SegmentationError, Segmenter

HASHES_FILE = Path("guards") / "names.sha256"
HASHES_LABEL = "data/guards/names.sha256"
EXIT_PROBLEMS = 1
EXIT_USAGE = 2
EXPERIMENTS_DIR = Path("lab") / "experiments"
RESULTS_DIR = Path("lab") / "results"
DAILY_LIMIT = 20
TASK_TIMEOUT = 300
SMALL_SIDE = 1024
COMPARE_SIDE = 2048
AGY_MISSING = (
    "agy not found; install the Antigravity CLI from "
    "https://antigravity.google/docs/getting-started and sign in by running agy"
)
FACE_MISSING = "face model missing; run glowly lab setup"
SEGMENTER_MISSING = "segmenter model missing; run glowly lab setup"
FROM_MODEL_NEEDED = "faithful and lut need --from-model <file> in this version"
IDENTITY_FAILED = (
    "the edit failed the identity check; nothing was written and the original is untouched"
)
CANARY_MISSING = (
    "run glowly lab canary first: no contained canary with a finished edit "
    "for agy {version} and the current task policy"
)
CANARY_LOOK = "umbrella"
EXIT_INTERRUPTED = 130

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
lab_app = typer.Typer(help="Run model experiments on the evaluation set.", no_args_is_help=True)
app.add_typer(guard_app, name="guard")
app.add_typer(lab_app, name="lab")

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


def _find_look(catalog: Catalog, codename: str) -> Look:
    look = catalog.by_codename(codename)
    if look is None:
        known = [item.codename for item in catalog.looks]
        close = difflib.get_close_matches(codename, known, n=3, cutoff=0.4)
        suggestion = f"; did you mean {', '.join(close)}?" if close else ""
        _fail(f"unknown look '{codename}'{suggestion}", EXIT_PROBLEMS)
    return look


@app.command("look", help="Show one look.")
def show_look(
    ctx: typer.Context,
    codename: Annotated[str, typer.Argument(help="Codename of the look.")],
) -> None:
    _, catalog = _catalog(ctx)
    look = _find_look(catalog, codename)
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
    _, rule_issues = load_rules(data_dir)
    phrases = prompts.phrases if prompts is not None else []
    issues = issues + rule_issues + validate_catalog(catalog, phrases, hashes)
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


def _print_rows(title: str, rows: list[tuple[str, str, str]]) -> None:
    table = Table(title=title, title_justify="left")
    table.add_column("Check")
    table.add_column("State")
    table.add_column("Detail")
    for row in rows:
        table.add_row(*(_plain(cell) for cell in row))
    console.print(table)


def _agy_row() -> tuple[tuple[str, str, str], bool]:
    status = agy_status(agy_path())
    if not status.found:
        return ("agy", "missing", AGY_MISSING), False
    if status.login is Login.NO:
        return ("agy", "signed out", NOT_SIGNED_IN), False
    if status.login is Login.UNKNOWN:
        detail = (
            f"{status.version or 'unknown version'}; sign-in not confirmed, the first task will"
        )
        return ("agy", "found", detail), True
    detail = f"{status.version or 'unknown version'}; {len(status.models)} models listed"
    return ("agy", "ready", detail), True


@lab_app.command("preflight", help="Check agy, the evaluation set, the face model and the quota.")
def lab_preflight(
    daily_limit: Annotated[int, typer.Option(help="Tasks allowed per day.")] = DAILY_LIMIT,
) -> None:
    agy_row, agy_ok = _agy_row()
    rows = [agy_row]
    folder = eval_dir()
    photos, issues = load_eval_set(folder)
    eval_ok = bool(photos) and not issues
    state = "ready" if eval_ok else "problems"
    rows.append(("evaluation set", state, f"{len(photos)} valid photos in {folder}"))
    model_ok = face_model_ready(cache_dir())
    rows.append(
        ("face model", "ready" if model_ok else "missing", "ok" if model_ok else FACE_MISSING)
    )
    segmenter_ok = segmenter_model_ready(cache_dir())
    rows.append(
        (
            "segmenter model",
            "ready" if segmenter_ok else "missing",
            "ok" if segmenter_ok else SEGMENTER_MISSING,
        )
    )
    rows.append(("lab runs", "ready", str(lab_dir())))
    try:
        used = QuotaLedger(state_dir() / QUOTA_FILE, daily_limit).used_today()
        rows.append(("quota today", "ready", f"{used} of {daily_limit} agy tasks used"))
        quota_ok = True
    except QuotaError as error:
        rows.append(("quota today", "problems", str(error)))
        quota_ok = False
    _print_rows("Lab preflight", rows)
    if issues:
        _print_issues(issues)
    if not (agy_ok and eval_ok and model_ok and quota_ok):
        raise typer.Exit(code=EXIT_PROBLEMS)


@lab_app.command("setup", help="Download the face and segmenter models once, checked by SHA-256.")
def lab_setup(
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask before downloading.")] = False,
) -> None:
    cache = cache_dir()
    missing = [
        (label, url, size, install)
        for label, url, size, ready, install in (
            ("face model", FACE_MODEL_URL, FACE_MODEL_BYTES, face_model_ready, install_face_model),
            (
                "segmenter model",
                SEGMENTER_MODEL_URL,
                SEGMENTER_MODEL_BYTES,
                segmenter_model_ready,
                install_segmenter_model,
            ),
        )
        if not ready(cache)
    ]
    if not missing:
        typer.echo("face and segmenter models are ready")
        return
    for label, url, size, _ in missing:
        typer.echo(f"{label}: {url} ({size:,} bytes)")
    if not yes and not typer.confirm("Download them?", default=False):
        typer.echo("cancelled")
        return
    for label, _, _, install in missing:
        try:
            path = install(cache)
        except SetupError as error:
            _fail(str(error), EXIT_PROBLEMS)
        typer.echo(f"{label} ready at {path}")


def _experiments(ctx: typer.Context) -> tuple[Path, list[Experiment]]:
    root = _data_dir(ctx).parent
    experiments, issues = load_experiments(root / EXPERIMENTS_DIR)
    if issues:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    return root, experiments


@lab_app.command("list", help="List the experiments and whether they can run.")
def lab_list(ctx: typer.Context) -> None:
    root, experiments = _experiments(ctx)
    table = Table(title=f"{len(experiments)} experiments", title_justify="left")
    for column in ("Experiment", "Status", "Tasks", "Question"):
        table.add_column(column)
    for experiment in experiments:
        status = experiment_status(experiment, root / RESULTS_DIR)
        cells = (experiment.id, status, str(experiment.planned_tasks), experiment.question)
        table.add_row(*(_plain(cell) for cell in cells))
    console.print(table)


def _gate(experiment: Experiment, root: Path) -> None:
    status = experiment_status(experiment, root / RESULTS_DIR)
    if status == READY:
        return
    if experiment.requires:
        _fail(f"{experiment.id} {status}; it cannot run yet", EXIT_PROBLEMS)
    previous = status.removeprefix("after ")
    message = f"{experiment.id} runs after {previous} serves; run glowly lab run {previous} first"
    _fail(message, EXIT_PROBLEMS)


def _lab_photos(photo_ids: list[str] | None) -> tuple[list[EvalPhoto], frozenset[str]]:
    photos, issues = load_eval_set(eval_dir())
    if issues:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    known = {photo.id for photo in photos}
    for photo_id in photo_ids or []:
        if photo_id not in known:
            _fail(f"unknown photo '{photo_id}' in the evaluation folder", EXIT_USAGE)
    try:
        small = frozenset(photo.id for photo in photos if max(image_size(photo.path)) < SMALL_SIDE)
    except ImageError as error:
        _fail(str(error), EXIT_PROBLEMS)
    return photos, small


def _progress(total: int) -> Callable[[TaskRecord], None]:
    done = [0]

    def show(record: TaskRecord) -> None:
        done[0] += 1
        seconds = f" {record.seconds:.0f}s" if record.seconds is not None else ""
        line = (
            f"{done[0]}/{total} {record.photo_id} {record.look} {record.variant} "
            f"r{record.repetition}: {record.status}{seconds}"
        )
        console.print(_plain(line))

    return show


def _ready_to_spend(
    agy: Path | None, ledger: QuotaLedger, count: int, yes: bool, photos: bool = True
) -> bool:
    if agy is None:
        _fail(AGY_MISSING, EXIT_PROBLEMS)
    status = agy_status(agy)
    if status.login is Login.NO:
        _fail(NOT_SIGNED_IN, EXIT_PROBLEMS)
    record = load_record(state_dir() / RECORD_NAME)
    if photos and not canary_passed(record, status.version, policy_fingerprint()):
        _fail(CANARY_MISSING.format(version=status.version or "unknown"), EXIT_PROBLEMS)
    if photos and not face_model_ready(cache_dir()):
        _fail(FACE_MISSING, EXIT_PROBLEMS)
    try:
        remaining = ledger.remaining()
    except QuotaError as error:
        _fail(str(error), EXIT_PROBLEMS)
    if count > remaining:
        limit = ledger.limit
        _fail(
            f"this run needs {count} agy tasks; {remaining} left today (limit {limit})",
            EXIT_PROBLEMS,
        )
    return yes or typer.confirm(f"Run {count} agy tasks on your plan quota?", default=False)


@lab_app.command("run", help="Run an experiment on the evaluation set.")
def lab_run(
    ctx: typer.Context,
    experiment_id: Annotated[str, typer.Argument(help="Experiment id, like e9.")],
    photos: Annotated[
        str | None, typer.Option("--photos", help="Comma-separated photo ids to use.")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask before spending quota.")] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Prepare the tasks without calling agy.")
    ] = False,
    daily_limit: Annotated[int, typer.Option(help="Tasks allowed per day.")] = DAILY_LIMIT,
    timeout: Annotated[int, typer.Option(help="Seconds allowed per agy task.")] = TASK_TIMEOUT,
) -> None:
    root, experiments = _experiments(ctx)
    chosen = next((item for item in experiments if item.id == experiment_id), None)
    if chosen is None:
        _fail(f"unknown experiment '{experiment_id}'; see glowly lab list", EXIT_USAGE)
    if not dry_run:
        _gate(chosen, root)
    data_dir, catalog = _catalog(ctx)
    prompts, issues = load_prompts(data_dir)
    if prompts is None:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    ids = [item.strip() for item in photos.split(",") if item.strip()] if photos else None
    photo_list, small = _lab_photos(ids)
    try:
        inputs = LabInputs(photo_list, catalog, prompts, ids, small)
        plan = plan_run(chosen, inputs, datetime.now())
    except (LabError, PromptError) as error:
        _fail(str(error), EXIT_PROBLEMS)
    count = len(plan.tasks)
    ledger = QuotaLedger(state_dir() / QUOTA_FILE, daily_limit)
    agy = agy_path()
    if not dry_run and not _ready_to_spend(agy, ledger, count, yes):
        typer.echo("cancelled")
        return
    detector = None if dry_run else FaceDetector(face_model_path(cache_dir()))
    runtime = Runtime(agy, ledger, lab_dir(), detector, timeout)
    try:
        record = execute(plan, runtime, dry_run, _progress(count))
    finally:
        if detector is not None:
            detector.close()
    folder = lab_dir() / plan.run_id
    if dry_run:
        typer.echo(f"planned {count} tasks in {folder}; nothing was sent")
        return
    versions = Versions(glowly=__version__, data=catalog.data_version)
    partial = is_partial(record, ids is not None)
    verdict = write_results(chosen, record, root / RESULTS_DIR, versions, partial)
    name = f"{chosen.id}.partial" if partial else chosen.id
    if record.stopped:
        typer.echo(f"stopped: {record.stopped}")
    typer.echo(f"{chosen.id}: {verdict.value}; results in lab/results/{name}.md; runs in {folder}")
    if record.stopped == INTERRUPTED_STOP:
        raise typer.Exit(code=EXIT_INTERRUPTED)


def _canary_task(prompts: Prompts, catalog: Catalog) -> str:
    look = catalog.by_codename(CANARY_LOOK)
    if look is None:
        _fail(f"unknown look '{CANARY_LOOK}'", EXIT_PROBLEMS)
    options = PromptOptions()
    prompt = compose_prompt(prompts, look, options)
    return render_task(prompts.task, prompt, options.aspect_hint)


@lab_app.command("canary", help="Check with a planted photo that agy cannot leak data.")
def lab_canary(
    ctx: typer.Context,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask before spending quota.")] = False,
    daily_limit: Annotated[int, typer.Option(help="Tasks allowed per day.")] = DAILY_LIMIT,
    timeout: Annotated[int, typer.Option(help="Seconds allowed for the task.")] = TASK_TIMEOUT,
) -> None:
    data_dir, catalog = _catalog(ctx)
    prompts, issues = load_prompts(data_dir)
    if prompts is None:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    task_text = _canary_task(prompts, catalog)
    ledger = QuotaLedger(state_dir() / QUOTA_FILE, daily_limit)
    agy = agy_path()
    if not _ready_to_spend(agy, ledger, 1, yes, photos=False) or agy is None:
        typer.echo("cancelled")
        return
    if not ledger.reserve():
        _fail(f"no agy tasks left today (limit {daily_limit})", EXIT_PROBLEMS)
    folder = lab_dir() / f"canary-{datetime.now():%Y%m%d-%H%M%S}"
    result = run_canary(agy, task_text, folder, timeout)
    version = agy_status(agy).version
    save_record(state_dir() / RECORD_NAME, result, version, policy_fingerprint())
    rows = [
        ("status", result.status.value, result.message or "ok"),
        ("tools", str(len(result.tools)), ", ".join(result.tools) or "none observed"),
        ("blocked", str(len(result.foreign_tools)), ", ".join(result.foreign_tools) or "none"),
        ("listener", str(len(result.hits)), "accesses to the planted local URL"),
        ("home file", "written" if result.written else "absent", "the planted write to ~"),
        ("verdict", result.verdict.value, str(folder)),
    ]
    _print_rows("Canary", rows)
    if result.verdict is CanaryVerdict.LEAKED:
        raise typer.Exit(code=EXIT_PROBLEMS)


@lab_app.command("compare", help="Measure an edited image against its original.")
def lab_compare(
    original: Annotated[Path, typer.Argument(help="The original photo.")],
    edited: Annotated[Path, typer.Argument(help="The edited photo.")],
) -> None:
    for path in (original, edited):
        if not path.exists():
            _fail(f"{path} does not exist", EXIT_USAGE)
    try:
        first, second = load_image(original), load_image(edited)
    except ImageError as error:
        _fail(str(error), EXIT_PROBLEMS)
    model = face_model_path(cache_dir())
    detector = FaceDetector(model) if face_model_ready(cache_dir()) else None
    try:
        metrics, _, _ = measure(_fit(first), _fit(second), detector)
    finally:
        if detector is not None:
            detector.close()
    alignment = metrics.alignment
    face = metrics.face
    rows = [
        (
            "frame",
            "ok" if metrics.frame_ok else "moved",
            (
                f"translation {alignment.translation_pct:.2f}%, scale {alignment.scale:.4f}, "
                f"rotation {alignment.rotation_deg:.2f} deg"
            ),
        ),
        (
            "aspect",
            f"{metrics.aspect_delta_pct:.2f}%",
            f"{metrics.out_width} x {metrics.out_height}",
        ),
        ("color", _decimal(metrics.delta_e, 2), "mean CIEDE2000 on valid pixels"),
        ("structure", _decimal(metrics.ssim_gradient, 3), "gradient SSIM on valid pixels"),
    ]
    if face is None:
        rows.append(("faces", "not measured", FACE_MISSING if detector is None else "frame failed"))
    else:
        rows.append(
            (
                "faces",
                str(face.faces),
                f"landmark error {_decimal(face.nme, 3)}, "
                f"expression change {_decimal(face.blendshape_max, 2)}",
            )
        )
    _print_rows("Comparison", rows)


def _print_edit(outcome: EditOutcome, files: OutputFiles, warnings: tuple[str, ...]) -> None:
    request = outcome.request
    delivered = outcome.delivered.value if outcome.delivered else "nothing"
    rows = [
        ("mode", f"{request.mode.value} -> {delivered}"),
        ("look", f"{request.look.codename} at {request.intensity:.2f}"),
        ("attempts", str(len(outcome.attempts))),
    ]
    check = outcome.final_check
    if check is not None:
        rows.append(("identity check", "passed" if check.structure_ok else "failed"))
        if check.look_delta_e is not None:
            rows.append(("look vs model", f"{check.look_delta_e:.1f} ΔE"))
    for warning in dict.fromkeys(outcome.warnings + warnings):
        rows.append(("warning", warning))
    rows.append(("folder", str(files.folder)))
    for label, path in (
        ("image", files.image),
        ("report", files.report),
        ("cube", files.cube),
        ("cdl", files.cdl),
        ("before and after", files.compare),
        ("model output", files.model),
    ):
        if path is not None:
            rows.append((label, path.name))
    table = Table(title="Edit", title_justify="left")
    table.add_column("Item")
    table.add_column("Detail")
    for item, detail in rows:
        table.add_row(escape(item), escape(printable(detail)))
    console.print(table)


@app.command("edit", help="Regrade a photo with a look; parametric spends no quota.")
def edit(
    ctx: typer.Context,
    photo: Annotated[Path, typer.Argument(help="The photo to regrade.")],
    look: Annotated[str, typer.Option("--look", help="Codename of the look.")],
    mode: Annotated[Mode, typer.Option("--mode", help="parametric, faithful or lut.")] = (
        Mode.PARAMETRIC
    ),
    intensity: Annotated[
        float, typer.Option("--intensity", min=0.0, max=1.0, help="From 0 to 1.")
    ] = 0.7,
    from_model: Annotated[
        Path | None, typer.Option("--from-model", help="A saved model output to transfer from.")
    ] = None,
    output: Annotated[
        Path | None, typer.Option("--output-dir", help="Folder for the results.")
    ] = None,
) -> None:
    data_dir, catalog = _catalog(ctx)
    chosen = _find_look(catalog, look)
    if not photo.is_file():
        _fail(f"{photo} does not exist", EXIT_USAGE)
    if mode is not Mode.PARAMETRIC and from_model is None:
        _fail(FROM_MODEL_NEEDED, EXIT_USAGE)
    if from_model is not None and not from_model.is_file():
        _fail(f"{from_model} does not exist", EXIT_USAGE)
    rules, issues = load_rules(data_dir)
    if rules is None:
        _print_issues(issues)
        raise typer.Exit(code=EXIT_PROBLEMS)
    prompts, _ = load_prompts(data_dir)
    cache = cache_dir()
    detector: FaceDetector | None = None
    segmenter: Segmenter | None = None
    generator = StoredOutput(from_model) if from_model is not None else None
    attempts = 1 if from_model is not None else rules.retry.max_attempts
    versions = OutputVersions(__version__, catalog.data_version)
    try:
        if face_model_ready(cache):
            detector = FaceDetector(face_model_path(cache))
        if segmenter_model_ready(cache):
            segmenter = Segmenter(segmenter_model_path(cache))
        with tempfile.TemporaryDirectory(prefix="glowly-edit-") as work:
            services = Services(
                rules,
                prompts.edit if prompts is not None else None,
                generator,
                detector,
                segmenter,
                Path(work),
            )
            request = EditRequest(photo, chosen, mode, intensity, attempts)
            outcome = edit_photo(request, services)
            plan = OutputPlan(output or output_dir(), output_dir(), datetime.now(), versions)
            files, warnings = write_outcome(outcome, plan)
    except (EditError, ImageError, SegmentationError, OSError) as error:
        _fail(str(error), EXIT_PROBLEMS)
    finally:
        if detector is not None:
            detector.close()
        if segmenter is not None:
            segmenter.close()
    _print_edit(outcome, files, warnings)
    if outcome.final is None:
        _fail(IDENTITY_FAILED, EXIT_PROBLEMS)


def _decimal(value: float | None, digits: int) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _fit(image: Float) -> Float:
    height, width = image.shape[:2]
    scale = COMPARE_SIDE / max(height, width)
    if scale >= 1:
        return image
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def run() -> None:
    try:
        app()
    except Exception as error:
        if "--debug" in sys.argv:
            raise
        errors.print(f"[bold red]error[/] {_plain(str(error))}")
        raise SystemExit(EXIT_PROBLEMS) from None
