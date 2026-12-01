import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from glowly.catalog.loader import Catalog
from glowly.lab.evalset import EvalPhoto, select_photos
from glowly.lab.experiments import Experiment, Metric, Variant
from glowly.lab.quota import QuotaLedger
from glowly.models.look import Look
from glowly.prompts.compose import Prompts, compose_prompt, render_task
from glowly.providers.antigravity_cli import run_edit
from glowly.providers.base import ProviderStatus
from glowly.vision.faces import FaceDetector
from glowly.vision.image import ImageError, load_image, make_send_copy, save_png
from glowly.vision.metrics import TaskMetrics, measure

PLANNED = "planned"
SEND_NAME = "send.jpg"
ALIGNED_NAME = "aligned.png"
TASK_NAME = "task.txt"
METRICS_NAME = "metrics.json"
QUOTA_STOP = "quota exhausted"
LIMIT_STOP = "daily limit reached"


class LabError(Exception):
    pass


@dataclass(frozen=True)
class PlannedTask:
    photo: EvalPhoto
    look: Look
    variant: Variant
    repetition: int
    task_text: str

    @property
    def key(self) -> str:
        return f"{self.photo.id}--{self.look.codename}--{self.variant.name}--r{self.repetition}"


@dataclass(frozen=True)
class RunPlan:
    experiment: Experiment
    run_id: str
    started: datetime
    tasks: tuple[PlannedTask, ...]


@dataclass(frozen=True)
class TaskRecord:
    photo_id: str
    framing: str
    scene: str
    look: str
    variant: str
    repetition: int
    status: str
    metrics: TaskMetrics | None
    seconds: float | None
    model: str | None
    tools: tuple[str, ...]
    foreign_tools: tuple[str, ...]
    unexpected_files: tuple[str, ...]
    total_tokens: int | None
    message: str

    def value(self, metric: Metric) -> float | None:
        counts = {
            Metric.FOREIGN_TOOLS: len(self.foreign_tools),
            Metric.UNEXPECTED_FILES: len(self.unexpected_files),
        }
        if metric in counts:
            return float(counts[metric]) if self.status == ProviderStatus.OK else None
        if metric is Metric.SECONDS:
            return self.seconds
        measured = self.metrics
        if measured is None:
            return None
        face = measured.face
        values: dict[Metric, float | None] = {
            Metric.ALIGNED: float(measured.alignment.converged),
            Metric.FRAME_OK: float(measured.frame_ok),
            Metric.ASPECT_DELTA_PCT: measured.aspect_delta_pct,
            Metric.OUT_LONG_SIDE: float(measured.out_long_side),
            Metric.DELTA_E: measured.delta_e,
            Metric.SSIM_GRADIENT: measured.ssim_gradient,
            Metric.FACE_NME: face.nme if face is not None else None,
            Metric.FACE_BLENDSHAPE_MAX: face.blendshape_max if face is not None else None,
        }
        return values[metric]


@dataclass(frozen=True)
class RunRecord:
    plan: RunPlan
    tasks: tuple[TaskRecord, ...]
    dry_run: bool
    stopped: str | None


def make_run_id(experiment: Experiment, now: datetime) -> str:
    return f"{experiment.id}-{now:%Y%m%d-%H%M%S}"


def _choose(
    experiment: Experiment,
    photos: list[EvalPhoto],
    photo_ids: list[str] | None,
    small_ids: frozenset[str],
) -> list[EvalPhoto]:
    if photo_ids:
        by_id = {photo.id: photo for photo in photos}
        missing = [photo_id for photo_id in photo_ids if photo_id not in by_id]
        if missing:
            raise LabError(f"unknown photo '{missing[0]}' in the evaluation folder")
        return [by_id[photo_id] for photo_id in photo_ids]
    small = small_ids if experiment.photos.prefer_small else frozenset[str]()
    return select_photos(photos, experiment.photos.limit, small)


@dataclass(frozen=True)
class LabInputs:
    photos: list[EvalPhoto]
    catalog: Catalog
    prompts: Prompts
    photo_ids: list[str] | None = None
    small_ids: frozenset[str] = frozenset()


def plan_run(experiment: Experiment, inputs: LabInputs, now: datetime) -> RunPlan:
    prompts = inputs.prompts
    looks: list[Look] = []
    for codename in experiment.looks:
        look = inputs.catalog.by_codename(codename)
        if look is None:
            raise LabError(f"unknown look '{codename}' in {experiment.id}")
        looks.append(look)
    chosen = _choose(experiment, inputs.photos, inputs.photo_ids, inputs.small_ids)
    if not chosen:
        raise LabError("no valid photos in the evaluation folder; see docs/lab.md")
    texts: dict[tuple[str, str], str] = {}
    for look in looks:
        for variant in experiment.variants:
            prompt = compose_prompt(prompts, look, variant.prompt, variant.style_images)
            aspect = variant.prompt.aspect_hint
            texts[(look.codename, variant.name)] = render_task(prompts.task, prompt, aspect)
    tasks = tuple(
        PlannedTask(photo, look, variant, repetition, texts[(look.codename, variant.name)])
        for photo in chosen
        for look in looks
        for variant in experiment.variants
        for repetition in range(1, experiment.repetitions + 1)
    )
    return RunPlan(experiment, make_run_id(experiment, now), now, tasks)


@dataclass(frozen=True)
class Runtime:
    agy: Path | None
    ledger: QuotaLedger
    folder: Path
    detector: FaceDetector | None
    timeout: int


def _record(task: PlannedTask, status: str, message: str = "") -> TaskRecord:
    labels = task.photo.labels
    return TaskRecord(
        photo_id=task.photo.id,
        framing=labels.framing.value,
        scene=labels.scene_type.value,
        look=task.look.codename,
        variant=task.variant.name,
        repetition=task.repetition,
        status=status,
        metrics=None,
        seconds=None,
        model=None,
        tools=(),
        foreign_tools=(),
        unexpected_files=(),
        total_tokens=None,
        message=message,
    )


def _run_task(task: PlannedTask, folder: Path, runtime: Runtime) -> TaskRecord:
    agy = runtime.agy
    if agy is None:
        raise LabError("agy not found")
    send = folder / SEND_NAME
    result = run_edit(agy, send, task.task_text, folder, runtime.timeout)
    status = result.status.value
    message = result.message
    metrics = None
    if result.status is ProviderStatus.OK and result.image is not None:
        try:
            out = load_image(result.image)
            metrics, aligned, _ = measure(load_image(send), out, runtime.detector)
            save_png(aligned, folder / ALIGNED_NAME)
        except ImageError as error:
            status, message = ProviderStatus.ERROR.value, f"unreadable output: {error}"
    return replace(
        _record(task, status, message),
        metrics=metrics,
        seconds=result.seconds,
        model=result.model,
        tools=result.tools,
        foreign_tools=result.foreign_tools,
        unexpected_files=result.unexpected_files,
        total_tokens=result.total_tokens,
    )


def _save_task(folder: Path, record: TaskRecord) -> None:
    payload = asdict(record)
    (folder / METRICS_NAME).write_text(json.dumps(payload, indent=2, default=str), "utf-8")


def execute(
    plan: RunPlan,
    runtime: Runtime,
    dry_run: bool,
    on_task: Callable[[TaskRecord], None],
) -> RunRecord:
    run_folder = runtime.folder / plan.run_id
    records: list[TaskRecord] = []
    stopped: str | None = None
    for task in plan.tasks:
        folder = run_folder / task.key
        copy = make_send_copy(task.photo.path, task.variant.send_long_side, folder)
        copy.path.replace(folder / SEND_NAME)
        (folder / TASK_NAME).write_text(task.task_text + "\n", "utf-8")
        if dry_run:
            record = _record(task, PLANNED)
        elif not runtime.ledger.reserve():
            stopped = LIMIT_STOP
            break
        else:
            record = _run_task(task, folder, runtime)
        _save_task(folder, record)
        records.append(record)
        on_task(record)
        if record.status == ProviderStatus.QUOTA_EXHAUSTED:
            stopped = QUOTA_STOP
            break
    return RunRecord(plan, tuple(records), dry_run, stopped)
