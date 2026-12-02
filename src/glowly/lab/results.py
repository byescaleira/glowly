import csv
import io
import math
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from glowly.lab.experiments import Criterion, Experiment, Metric
from glowly.lab.runner import RunRecord, TaskRecord
from glowly.providers.base import ProviderStatus

SAFE_TEXT = re.compile(r"[^A-Za-z0-9_.:-]")
INFORMATIVE = frozenset({Metric.FACE_NME, Metric.FACE_BLENDSHAPE_MAX})
COLUMNS = (
    "run_id",
    "date",
    "glowly",
    "data",
    "photo_id",
    "framing",
    "scene",
    "look",
    "variant",
    "repetition",
    "status",
    "seconds",
    "out_width",
    "out_height",
    "aspect_delta_pct",
    "aligned",
    "frame_ok",
    "translation_pct",
    "scale",
    "rotation_deg",
    "delta_e",
    "ssim_gradient",
    "faces",
    "face_nme",
    "face_blendshape_max",
    "tools",
    "foreign_tools",
    "unexpected_files",
    "model",
    "total_tokens",
)


class Verdict(StrEnum):
    SERVES = "serves"
    FAILS = "fails"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class CriterionResult:
    criterion: Criterion
    measured: int
    passed: int

    @property
    def share(self) -> float | None:
        return self.passed / self.measured if self.measured else None

    @property
    def ok(self) -> bool:
        share = self.share
        return share is not None and share >= self.criterion.min_share


@dataclass(frozen=True)
class Versions:
    glowly: str
    data: str


def _considered(records: tuple[TaskRecord, ...]) -> list[TaskRecord]:
    return [record for record in records if record.status != ProviderStatus.SAFETY_BLOCKED]


def criterion_result(criterion: Criterion, records: list[TaskRecord]) -> CriterionResult:
    values = [record.value(criterion.metric) for record in records]
    if criterion.metric in INFORMATIVE:
        values = [value for value in values if value is not None]
    passed = sum(1 for value in values if criterion.passes(value))
    return CriterionResult(criterion, len(values), passed)


def evaluate(experiment: Experiment, run: RunRecord) -> tuple[Verdict, list[CriterionResult]]:
    considered = _considered(run.tasks)
    results = [criterion_result(criterion, considered) for criterion in experiment.criteria]
    blocked = len(run.tasks) - len(considered)
    expected = len(run.plan.tasks) - blocked
    completed = sum(1 for record in considered if record.status == ProviderStatus.OK)
    if expected <= 0 or completed < math.ceil(experiment.min_completed_share * expected):
        return Verdict.INCONCLUSIVE, results
    blocking_ok = all(result.ok for result in results if result.criterion.blocking)
    return (Verdict.SERVES if blocking_ok else Verdict.FAILS), results


def _number(value: float | None, digits: int) -> str:
    if value is None:
        return ""
    if math.isinf(value):
        return "inf"
    return f"{value:.{digits}f}"


def _safe(text: str | None) -> str:
    return SAFE_TEXT.sub("_", text or "")[:64]


def _row(record: TaskRecord, run: RunRecord, versions: Versions) -> list[str]:
    metrics = record.metrics
    alignment = metrics.alignment if metrics is not None else None
    face = metrics.face if metrics is not None else None
    return [
        run.plan.run_id,
        f"{run.plan.started:%Y-%m-%d}",
        versions.glowly,
        versions.data,
        record.photo_id,
        record.framing,
        record.scene,
        record.look,
        record.variant,
        str(record.repetition),
        record.status,
        _number(record.seconds, 4),
        str(metrics.out_width) if metrics else "",
        str(metrics.out_height) if metrics else "",
        _number(metrics.aspect_delta_pct if metrics else None, 4),
        str(alignment.converged).lower() if alignment else "",
        str(metrics.frame_ok).lower() if metrics else "",
        _number(alignment.translation_pct if alignment else None, 4),
        _number(alignment.scale if alignment else None, 4),
        _number(alignment.rotation_deg if alignment else None, 4),
        _number(metrics.delta_e if metrics else None, 4),
        _number(metrics.ssim_gradient if metrics else None, 4),
        str(face.faces) if face else "",
        _number(face.nme if face else None, 4),
        _number(face.blendshape_max if face else None, 4),
        ";".join(_safe(tool) for tool in record.tools),
        ";".join(_safe(tool) for tool in record.foreign_tools),
        str(len(record.unexpected_files)),
        _safe(record.model),
        str(record.total_tokens) if record.total_tokens is not None else "",
    ]


def render_csv(run: RunRecord, versions: Versions) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for record in run.tasks:
        writer.writerow(_row(record, run, versions))
    return buffer.getvalue()


def _rule(criterion: Criterion) -> str:
    return f"{criterion.comparator.value} {criterion.threshold:g}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.0f}%"


def _criteria_table(results: list[CriterionResult]) -> list[str]:
    lines = [
        "| Criterion | Metric | Rule | Required | Measured | Result |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for result in results:
        criterion = result.criterion
        name = criterion.name if criterion.blocking else f"{criterion.name} (info)"
        measured = f"{_percent(result.share)} ({result.passed}/{result.measured})"
        outcome = "pass" if result.ok else "fail"
        required = _percent(criterion.min_share)
        lines.append(
            f"| {name} | {criterion.metric.value} | {_rule(criterion)} | {required} "
            f"| {measured} | {outcome} |"
        )
    return lines


def _task_table(run: RunRecord) -> list[str]:
    lines = [
        "| Photo | Look | Variant | Rep | Status | Seconds | Frame | Aspect Δ% | Long side "
        "| ΔE | SSIM | Face NME | Expression Δ |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in run.tasks:
        metrics = record.metrics
        face = metrics.face if metrics else None
        frame = "yes" if metrics and metrics.frame_ok else "no"
        lines.append(
            f"| {record.photo_id} | {record.look} | {record.variant} | {record.repetition} "
            f"| {record.status} | {_number(record.seconds, 1)} | {frame if metrics else ''} "
            f"| {_number(metrics.aspect_delta_pct if metrics else None, 2)} "
            f"| {metrics.out_long_side if metrics else ''} "
            f"| {_number(metrics.delta_e if metrics else None, 2)} "
            f"| {_number(metrics.ssim_gradient if metrics else None, 2)} "
            f"| {_number(face.nme if face else None, 3)} "
            f"| {_number(face.blendshape_max if face else None, 2)} |"
        )
    return lines


def render_markdown(
    experiment: Experiment, run: RunRecord, versions: Versions
) -> tuple[Verdict, str]:
    verdict, results = evaluate(experiment, run)
    statuses = [record.status for record in run.tasks]
    ok = statuses.count(ProviderStatus.OK.value)
    blocked = statuses.count(ProviderStatus.SAFETY_BLOCKED.value)
    tools = sorted({_safe(tool) for record in run.tasks for tool in record.tools})
    models = sorted({_safe(record.model) for record in run.tasks if record.model})
    lines = [
        f"# Experiment {experiment.id}",
        "",
        experiment.question,
        "",
        f"- **Run:** `{run.plan.run_id}`",
        f"- **Date:** {run.plan.started:%Y-%m-%d}",
        f"- **Glowly:** {versions.glowly} · **Data:** {versions.data}",
        f"- **Tasks:** {len(run.plan.tasks)} planned, {len(run.tasks)} run, {ok} ok, "
        f"{blocked} safety blocked",
        f"- **Models seen:** {', '.join(models) or 'none'}",
        f"- **Tools seen:** {', '.join(tools) or 'none'}",
    ]
    if run.stopped:
        lines.append(f"- **Stopped:** {run.stopped}")
    lines.extend([f"- **Verdict:** `{verdict.value}`", "", "## Criteria", ""])
    lines.extend(_criteria_table(results))
    lines.extend(["", "## Tasks", ""])
    lines.extend(_task_table(run))
    return verdict, "\n".join(lines) + "\n"


def is_partial(run: RunRecord, chosen_photos: bool) -> bool:
    return chosen_photos or run.stopped is not None or len(run.tasks) < len(run.plan.tasks)


def write_results(
    experiment: Experiment,
    run: RunRecord,
    results_dir: Path,
    versions: Versions,
    partial: bool = False,
) -> Verdict:
    results_dir.mkdir(parents=True, exist_ok=True)
    verdict, markdown = render_markdown(experiment, run, versions)
    name = f"{experiment.id}.partial" if partial else experiment.id
    (results_dir / f"{name}.md").write_text(markdown, encoding="utf-8")
    (results_dir / f"{name}.csv").write_text(render_csv(run, versions), encoding="utf-8")
    return verdict
