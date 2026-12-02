from dataclasses import replace
from pathlib import Path

from glowly.catalog.rules import load_rules
from glowly.models.enums import Mode
from glowly.models.rules import RetryRules
from glowly.pipeline.qc import Failure, ModelCheck
from glowly.pipeline.retry import AttemptRecord, DecisionKind, decide, step_down
from glowly.prompts.models import Degree
from glowly.providers.base import ProviderStatus
from tests.pipeline.fakes import model_check

DATA = Path(__file__).resolve().parents[2] / "data"


def rules() -> RetryRules:
    loaded, issues = load_rules(DATA)
    assert issues == []
    assert loaded is not None
    return loaded.retry


def attempt(
    number: int,
    status: ProviderStatus = ProviderStatus.OK,
    check: ModelCheck | None = None,
    **changes: object,
) -> AttemptRecord:
    record = AttemptRecord(number, status, check, Degree.MODERATE, None, False, 1, None, "")
    return replace(record, **changes)


def test_a_clean_output_goes_to_the_transfer() -> None:
    decision = decide([attempt(1, check=model_check())], 3, rules(), Mode.FAITHFUL)
    assert decision.kind is DecisionKind.TRANSFER
    assert decision.mode is Mode.FAITHFUL
    assert decision.attempt == 1


def test_a_frame_failure_retries_with_the_reframe_phrase_then_falls_back() -> None:
    first = attempt(1, check=model_check((Failure.FRAME,)))
    decision = decide([first], 3, rules(), Mode.FAITHFUL)
    assert decision.kind is DecisionKind.RETRY
    assert decision.reframe is True
    assert decision.degree is Degree.MODERATE
    second = attempt(2, check=model_check((Failure.FRAME,)), reframe=True)
    third = attempt(3, check=model_check((Failure.FRAME,)), reframe=True)
    final = decide([first, second, third], 3, rules(), Mode.FAITHFUL)
    assert final.kind is DecisionKind.FALLBACK
    assert final.mode is Mode.PARAMETRIC
    assert final.reason == "all 3 attempts changed the framing"


def test_low_valid_steps_the_degree_down_and_falls_back_to_the_lut_of_the_best() -> None:
    first = attempt(1, check=model_check((Failure.LOW_VALID, Failure.CLOTHES), 0.5))
    decision = decide([first], 3, rules(), Mode.FAITHFUL)
    assert decision.kind is DecisionKind.RETRY
    assert decision.degree is Degree.SUBTLE
    assert decision.failures == (Failure.CLOTHES,)
    second = attempt(2, check=model_check((Failure.LOW_VALID,), 0.56), degree=Degree.SUBTLE)
    third = attempt(3, check=model_check((Failure.LOW_VALID,), 0.5), degree=Degree.SUBTLE)
    final = decide([first, second, third], 3, rules(), Mode.FAITHFUL)
    assert final.kind is DecisionKind.FALLBACK
    assert final.mode is Mode.LUT
    assert final.attempt == 2
    assert final.reason.endswith("used the global LUT on attempt 2")


def test_quota_safety_and_foreign_tools_never_retry() -> None:
    for status in (
        ProviderStatus.QUOTA_EXHAUSTED,
        ProviderStatus.SAFETY_BLOCKED,
        ProviderStatus.FOREIGN_TOOL,
    ):
        decision = decide([attempt(1, status)], 3, rules(), Mode.FAITHFUL)
        assert decision.kind is DecisionKind.FALLBACK
        assert decision.mode is Mode.PARAMETRIC
        assert decision.reason


def test_an_error_repeats_once_without_counting() -> None:
    repeat = decide([attempt(1, ProviderStatus.ERROR, calls=1)], 3, rules(), Mode.LUT)
    assert repeat.kind is DecisionKind.REPEAT
    counted = decide([attempt(1, ProviderStatus.ERROR, calls=2)], 3, rules(), Mode.LUT)
    assert counted.kind is DecisionKind.RETRY
    last = decide(
        [attempt(1, ProviderStatus.NO_OUTPUT), attempt(2, ProviderStatus.ERROR, calls=2)],
        2,
        rules(),
        Mode.LUT,
    )
    assert last.kind is DecisionKind.FALLBACK
    assert last.mode is Mode.PARAMETRIC
    assert last.reason == "all 2 attempts failed the checks"


def test_a_single_stored_output_falls_back_at_once() -> None:
    decision = decide([attempt(1, check=model_check((Failure.FRAME,)))], 1, rules(), Mode.FAITHFUL)
    assert decision.kind is DecisionKind.FALLBACK
    assert decision.reason == "the attempt changed the framing"


def test_step_down_stops_at_subtle() -> None:
    assert step_down(Degree.STRONG, 1) is Degree.MODERATE
    assert step_down(Degree.SUBTLE, 1) is Degree.SUBTLE
