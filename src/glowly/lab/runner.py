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
from glowly.providers.antigravity_cli import NOT_SIGNED_IN, run_edit
from glowly.providers.base import ProviderStatus
from glowly.vision.faces import FaceDetector
from glowly.vision.image import OUTPUT_MAX_PIXELS, load_image, make_send_copy, save_png
from glowly.vision.metrics import TaskMetrics, measure

PLANNED = "planned"
SEND_NAME = "send.jpg"
ALIGNED_NAME = "aligned.png"
TASK_NAME = "task.txt"
METRICS_NAME = "metrics.json"
QUOTA_STOP = "quota exhausted"
LIMIT_STOP = "daily limit reached"
SIGNED_OUT_STOP = "agy is not signed in"
INTERRUPTED_STOP = "interrupted"
MESSAGE_LENGTH = 200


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
        if metric is Metric.FOREIGN_TOOLS:
            return self._foreign_value()
        if metric is Metric.UNEXPECTED_FILES:
            ok = self.status == ProviderStatus.OK
            return float(len(self.unexpected_files)) if ok else None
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

    def _foreign_value(self) -> float | None:
        if self.status == ProviderStatus.FOREIGN_TOOL:
            return float(max(1, len(self.foreign_tools)))
        if self.status == ProviderStatus.OK and self.tools:
            return float(len(self.foreign_tools))
        return None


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
            out = load_image(result.image, OUTPUT_MAX_PIXELS)
            metrics, aligned, _ = measure(load_image(send), out, runtime.detector)
            save_png(aligned, folder / ALIGNED_NAME)
        except Exception as error:
            status, message = ProviderStatus.ERROR.value, _describe(error)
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


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:MESSAGE_LENGTH]


def _attempt(task: PlannedTask, folder: Path, runtime: Runtime, dry_run: bool) -> TaskRecord:
    try:
        copy = make_send_copy(task.photo.path, task.variant.send_long_side, folder)
        copy.path.replace(folder / SEND_NAME)
        (folder / TASK_NAME).write_text(task.task_text + "\n", "utf-8")
        if dry_run:
            return _record(task, PLANNED)
        return _run_task(task, folder, runtime)
    except Exception as error:
        return _record(task, ProviderStatus.ERROR.value, _describe(error))


def _stop_reason(record: TaskRecord) -> str | None:
    if record.status == ProviderStatus.QUOTA_EXHAUSTED:
        return QUOTA_STOP
    if record.message == NOT_SIGNED_IN:
        return SIGNED_OUT_STOP
    return None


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
    try:
        for task in plan.tasks:
            if not dry_run and not runtime.ledger.reserve():
                stopped = LIMIT_STOP
                break
            folder = run_folder / task.key
            folder.mkdir(parents=True, exist_ok=True)
            record = _attempt(task, folder, runtime, dry_run)
            _save_task(folder, record)
            records.append(record)
            on_task(record)
            stopped = _stop_reason(record)
            if stopped is not None:
                break
    except KeyboardInterrupt:
        stopped = INTERRUPTED_STOP
    return RunRecord(plan, tuple(records), dry_run, stopped)
