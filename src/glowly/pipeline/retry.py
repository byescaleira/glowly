from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from glowly.models.enums import Mode
from glowly.models.rules import RetryRules
from glowly.pipeline.qc import Failure, ModelCheck
from glowly.prompts.models import Degree
from glowly.providers.base import ProviderStatus

DEGREES = (Degree.SUBTLE, Degree.MODERATE, Degree.STRONG)
STOPPING = {
    ProviderStatus.QUOTA_EXHAUSTED: "the image quota is exhausted",
    ProviderStatus.SAFETY_BLOCKED: "the model refused the photo for safety",
    ProviderStatus.FOREIGN_TOOL: "agy tried a tool outside the allowed list",
}


class DecisionKind(StrEnum):
    REPEAT = "repeat"
    RETRY = "retry"
    TRANSFER = "transfer"
    FALLBACK = "fallback"


@dataclass(frozen=True)
class AttemptRecord:
    number: int
    status: ProviderStatus
    check: ModelCheck | None
    degree: Degree
    correction: str | None
    reframe: bool
    calls: int
    image: Path | None
    message: str

    @property
    def usable(self) -> bool:
        return (
            self.status is ProviderStatus.OK
            and self.check is not None
            and self.check.frame_ok
            and self.check.valid_share > 0.0
        )


@dataclass(frozen=True)
class Decision:
    kind: DecisionKind
    degree: Degree = Degree.MODERATE
    failures: tuple[Failure, ...] = ()
    reframe: bool = False
    mode: Mode | None = None
    attempt: int | None = None
    reason: str = ""


def step_down(degree: Degree, steps: int) -> Degree:
    index = max(0, DEGREES.index(degree) - steps)
    return DEGREES[index]


def _all(count: int, what: str) -> str:
    return f"the attempt {what}" if count == 1 else f"all {count} attempts {what}"


def _fallback_reason(attempts: list[AttemptRecord]) -> str:
    count = len(attempts)
    checks = [attempt.check for attempt in attempts if attempt.check is not None]
    if len(checks) == count and all(Failure.FRAME in check.failures for check in checks):
        return _all(count, "changed the framing")
    if len(checks) == count and all(Failure.LOW_VALID in check.failures for check in checks):
        return _all(count, "kept too few valid pixels")
    return _all(count, "failed the checks")


def _fallback(attempts: list[AttemptRecord], rules: RetryRules) -> Decision:
    reason = _fallback_reason(attempts)
    usable = [attempt for attempt in attempts if attempt.usable]
    if Mode.LUT in rules.fallback and usable:
        best = max(usable, key=lambda item: item.check.valid_share if item.check else 0.0)
        return Decision(
            DecisionKind.FALLBACK,
            mode=Mode.LUT,
            attempt=best.number,
            reason=f"{reason}; used the global LUT on attempt {best.number}",
        )
    return Decision(DecisionKind.FALLBACK, mode=Mode.PARAMETRIC, reason=reason)


def decide(
    attempts: list[AttemptRecord], max_attempts: int, rules: RetryRules, requested: Mode
) -> Decision:
    last = attempts[-1]
    if last.status in STOPPING:
        return Decision(DecisionKind.FALLBACK, mode=Mode.PARAMETRIC, reason=STOPPING[last.status])
    if last.status is ProviderStatus.ERROR and last.calls <= rules.repeat_on_error:
        return Decision(DecisionKind.REPEAT, degree=last.degree, reframe=last.reframe)
    check = last.check
    if last.status is ProviderStatus.OK and check is not None and not check.global_failure:
        return Decision(DecisionKind.TRANSFER, mode=requested, attempt=last.number)
    if len(attempts) >= max_attempts:
        return _fallback(attempts, rules)
    degree = last.degree
    failures: tuple[Failure, ...] = ()
    reframe = last.reframe
    if check is not None:
        if Failure.LOW_VALID in check.failures:
            degree = step_down(degree, rules.degree_steps_down)
        reframe = reframe or Failure.FRAME in check.failures
        failures = check.regional_failures
    return Decision(DecisionKind.RETRY, degree=degree, failures=failures, reframe=reframe)
