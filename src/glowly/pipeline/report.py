from datetime import datetime

from glowly.pipeline.edit import EditOutcome
from glowly.pipeline.metadata import Versions
from glowly.pipeline.qc import ModelCheck
from glowly.pipeline.retry import AttemptRecord
from glowly.vision.working import ProfileKind

REPORT_VERSION = 1
DIGITS = 4


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, DIGITS)


def _check(check: ModelCheck | None) -> dict[str, object] | None:
    if check is None:
        return None
    return {
        "frame_ok": check.frame_ok,
        "composition": _round(check.composition_ssim),
        "valid_share": _round(check.valid_share),
        "blobs": check.blobs,
        "failures": [failure.value for failure in check.failures],
        "regions": [
            {
                "region": result.region.value,
                "iou": _round(result.iou),
                "structure": _round(result.ssim),
                "hue_difference": _round(result.delta_e_extra),
                "passed": result.passed,
                "guarded": result.guarded,
            }
            for result in check.regions
        ],
    }


def _attempt(attempt: AttemptRecord) -> dict[str, object]:
    return {
        "number": attempt.number,
        "status": attempt.status.value,
        "degree": attempt.degree.value,
        "reframe": attempt.reframe,
        "correction": attempt.correction is not None,
        "calls": attempt.calls,
        "check": _check(attempt.check),
    }


def _domain(outcome: EditOutcome) -> str:
    source = outcome.original.source
    if source.icc and source.profile is ProfileKind.MATRIX:
        return "original profile"
    return "sRGB"


def build_report(
    outcome: EditOutcome,
    files: dict[str, str | None],
    warnings: tuple[str, ...],
    versions: Versions,
    now: datetime,
) -> dict[str, object]:
    final = outcome.final_check
    request = outcome.request
    return {
        "report_version": REPORT_VERSION,
        "date": now.isoformat(timespec="seconds"),
        "glowly": versions.glowly,
        "data": versions.data,
        "photo": request.photo.name,
        "status": "delivered" if outcome.final is not None else "structure_failed",
        "look": {"codename": request.look.codename, "version": request.look.version},
        "mode": {
            "requested": request.mode.value,
            "delivered": outcome.delivered.value if outcome.delivered else None,
        },
        "intensity": request.intensity,
        "attempts": [_attempt(attempt) for attempt in outcome.attempts],
        "fallback": outcome.fallback_reason,
        "final_check": None
        if final is None
        else {
            "structure_ok": final.structure_ok,
            "structure": {name: _round(value) for name, value in final.structure.items()},
            "faces": None
            if final.faces is None
            else {
                "count": final.faces.faces,
                "landmark_error": _round(final.faces.nme),
                "expression_change": _round(final.faces.blendshape_max),
            },
            "look_delta_e": _round(final.look_delta_e),
            "skin_corrected": final.skin_corrected,
            "highlights_corrected": final.highlights_corrected,
            "skipped": list(final.skipped),
        },
        "lut_domain": _domain(outcome),
        "warnings": list(dict.fromkeys(outcome.warnings + warnings)),
        "files": files,
    }
