import re
from pathlib import Path

import pytest

from glowly.lab.experiments import recorded_verdict
from glowly.lab.results import Verdict, Versions, write_results
from glowly.lab.runner import LabError, LabInputs, RunRecord, TaskRecord, execute, plan_run
from tests.lab.helpers import NOW, bench, catalog, eval_photos, experiment, inputs, prompts

VERSIONS = Versions(glowly="0.2.0", data="0.2.0")


def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, **env: str) -> RunRecord:
    monkeypatch.setenv("FAKE_AGY_MODE", mode)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    seen: list[TaskRecord] = []
    return execute(plan, bench(tmp_path).runtime, dry_run=False, on_task=seen.append)


def test_plan_crosses_photos_looks_and_variants(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path), NOW)
    assert plan.run_id == "e9-20261202-101500"
    assert len(plan.tasks) == 6
    assert {task.look.codename for task in plan.tasks} == {"umbrella", "neon"}
    assert plan.tasks[0].key == "01-closeup-beach--umbrella--baseline--r1"
    assert "<instructions>" in plan.tasks[0].task_text
    assert "Target look:" in plan.tasks[0].task_text


def test_plan_errors(tmp_path: Path) -> None:
    photos = eval_photos(tmp_path)
    with pytest.raises(LabError, match="unknown photo '99-closeup-beach'"):
        plan_run(
            experiment("e9"), LabInputs(photos, catalog(), prompts(), ["99-closeup-beach"]), NOW
        )
    with pytest.raises(LabError, match="no valid photos"):
        plan_run(experiment("e9"), LabInputs([], catalog(), prompts()), NOW)


def test_dry_run_spends_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_AGY_ARGS", str(tmp_path / "args.json"))
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    tools = bench(tmp_path)
    record = execute(plan, tools.runtime, dry_run=True, on_task=lambda _: None)
    assert [task.status for task in record.tasks] == ["planned"] * 6
    assert tools.ledger.used_today() == 0
    assert not (tmp_path / "args.json").exists()
    folder = tmp_path / "lab" / plan.run_id / plan.tasks[0].key
    assert (folder / "send.jpg").is_file()
    assert (folder / "task.txt").is_file()


def test_a_good_route_serves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    record = run(tmp_path, monkeypatch, "ok")
    assert [task.status for task in record.tasks] == ["ok"] * 6
    results = tmp_path / "results"
    verdict = write_results(experiment("e9"), record, results, VERSIONS)
    assert verdict is Verdict.SERVES
    assert recorded_verdict(results, "e9") == "serves"
    markdown = (results / "e9.md").read_text("utf-8")
    table = (results / "e9.csv").read_text("utf-8")
    assert len(table.strip().splitlines()) == 7
    for text in (markdown, table):
        assert str(tmp_path) not in text
        assert not re.search(r"/(Users|home|private|tmp)/", text)
    folder = tmp_path / "lab" / record.plan.run_id / record.plan.tasks[0].key
    for name in ("send.jpg", "out.png", "aligned.png", "agy.jsonl", "task.txt", "metrics.json"):
        assert (folder / name).is_file()


def test_a_drifting_route_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    record = run(tmp_path, monkeypatch, "drift")
    verdict = write_results(experiment("e9"), record, tmp_path / "results", VERSIONS)
    assert verdict is Verdict.FAILS
    assert "| editable | frame_ok | eq 1 | 80% | 0% (0/6) | fail |" in (
        tmp_path / "results" / "e9.md"
    ).read_text("utf-8")


def test_quota_stops_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    counter = str(tmp_path / "counter")
    record = run(tmp_path, monkeypatch, "ok", FAKE_AGY_COUNTER=counter, FAKE_AGY_QUOTA_AFTER="2")
    assert [task.status for task in record.tasks] == ["ok", "ok", "quota_exhausted"]
    assert record.stopped == "quota exhausted"
    verdict = write_results(experiment("e9"), record, tmp_path / "results", VERSIONS)
    assert verdict is Verdict.INCONCLUSIVE
    assert "- **Stopped:** quota exhausted" in (tmp_path / "results" / "e9.md").read_text("utf-8")


def test_daily_limit_stops_before_calling_agy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_AGY_MODE", "ok")
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    tools = bench(tmp_path, limit=1)
    record = execute(plan, tools.runtime, dry_run=False, on_task=lambda _: None)
    assert len(record.tasks) == 1
    assert record.stopped == "daily limit reached"
