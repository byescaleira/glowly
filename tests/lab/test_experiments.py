import json
from pathlib import Path

from glowly.lab.experiments import (
    Comparator,
    Criterion,
    Metric,
    experiment_status,
    load_experiments,
    recorded_verdict,
)
from tests.lab.helpers import EXPERIMENTS


def test_the_seven_experiments_and_their_status(tmp_path: Path) -> None:
    experiments, issues = load_experiments(EXPERIMENTS)
    assert issues == []
    statuses = {item.id: experiment_status(item, tmp_path) for item in experiments}
    assert statuses == {
        "e2": "after e9",
        "e3": "after e9",
        "e4": "requires style plates (F3)",
        "e5": "after e9",
        "e7": "requires the transfer (F3)",
        "e8": "after e9",
        "e9": "ready",
    }
    e9 = next(item for item in experiments if item.id == "e9")
    assert e9.planned_tasks == 12
    (tmp_path / "e9.md").write_text("# x\n\n- **Verdict:** `serves`\n", encoding="utf-8")
    assert recorded_verdict(tmp_path, "e9") == "serves"
    e2 = next(item for item in experiments if item.id == "e2")
    assert experiment_status(e2, tmp_path) == "ready"


def test_invalid_definitions_are_reported(tmp_path: Path) -> None:
    good = (EXPERIMENTS / "e9.yaml").read_text(encoding="utf-8")
    (tmp_path / "e9.yaml").write_text(good + "extra: 1\n", encoding="utf-8")
    data = {
        "id": "e5",
        "question": "q",
        "looks": ["umbrella"],
        "photos": {"limit": 1},
        "variants": [{"name": "a"}],
        "criteria": [
            {"name": "x", "metric": "nope", "comparator": "le", "threshold": 1, "min_share": 1}
        ],
    }
    (tmp_path / "e5.yaml").write_text(json.dumps(data), encoding="utf-8")
    data["id"] = "e6"
    data["criteria"] = [
        {"name": "x", "metric": "delta_e", "comparator": "le", "threshold": 1, "min_share": 1}
    ]
    (tmp_path / "e7.yaml").write_text(json.dumps(data), encoding="utf-8")
    experiments, issues = load_experiments(tmp_path)
    assert experiments == []
    fields = {(Path(issue.path).name, issue.field) for issue in issues}
    assert ("e9.yaml", "extra") in fields
    assert ("e5.yaml", "criteria.0.metric") in fields
    assert ("e7.yaml", "id") in fields


def test_criterion_comparisons() -> None:
    rule = Criterion(
        name="x", metric=Metric.DELTA_E, comparator=Comparator.GE, threshold=2, min_share=1
    )
    assert rule.passes(2.0)
    assert not rule.passes(1.9)
    assert not rule.passes(None)
    equal = Criterion(
        name="y", metric=Metric.FRAME_OK, comparator=Comparator.EQ, threshold=1, min_share=1
    )
    assert equal.passes(1.0)
    lower = Criterion(
        name="z", metric=Metric.SECONDS, comparator=Comparator.LE, threshold=3, min_share=1
    )
    assert lower.passes(3.0)
    assert not lower.passes(3.5)


def test_names_must_be_unique(tmp_path: Path) -> None:
    base = {
        "id": "e3",
        "question": "q",
        "looks": ["umbrella"],
        "photos": {"limit": 1},
        "variants": [{"name": "a"}, {"name": "a"}],
        "criteria": [
            {"name": "x", "metric": "delta_e", "comparator": "ge", "threshold": 2, "min_share": 1}
        ],
    }
    (tmp_path / "e3.yaml").write_text(json.dumps(base), encoding="utf-8")
    looks = {**base, "id": "e5", "variants": [{"name": "a"}], "looks": ["neon", "neon"]}
    (tmp_path / "e5.yaml").write_text(json.dumps(looks), encoding="utf-8")
    _, issues = load_experiments(tmp_path)
    messages = " ".join(issue.message for issue in issues)
    assert "variant names must be unique" in messages
    assert "looks must be unique" in messages
