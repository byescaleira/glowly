import re
from dataclasses import replace
from pathlib import Path

import pytest

from glowly.lab.experiments import recorded_verdict
from glowly.lab.results import Verdict, Versions, evaluate, write_results
from glowly.lab.runner import (
    LabError,
    LabInputs,
    RunRecord,
    TaskRecord,
    execute,
    plan_run,
)
from tests.lab.helpers import NOW, bench, catalog, eval_photos, experiment, inputs, prompts

VERSIONS = Versions(glowly="0.2.0", data="0.2.0")


def run(tmp_path: Path, mode: str, count: int = 3, **settings: str) -> RunRecord:
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval", count), NOW)
    tools = bench(tmp_path, 20, mode, **settings)
    return execute(plan, tools.runtime, dry_run=False, on_task=lambda _: None)


def test_plan_crosses_photos_looks_and_variants(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path, 6), NOW)
    assert plan.run_id == "e9-20261202-101500"
    assert len(plan.tasks) == 12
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


def test_dry_run_spends_nothing(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval", 6), NOW)
    tools = bench(tmp_path, 20, "ok", FAKE_AGY_ARGS=str(tmp_path / "args.json"))
    record = execute(plan, tools.runtime, dry_run=True, on_task=lambda _: None)
    assert [task.status for task in record.tasks] == ["planned"] * 12
    assert tools.ledger.used_today() == 0
    assert not (tmp_path / "args.json").exists()
    folder = tmp_path / "lab" / plan.run_id / plan.tasks[0].key
    assert (folder / "send.jpg").is_file()
    assert (folder / "task.txt").is_file()


def test_a_good_route_serves(tmp_path: Path) -> None:
    record = run(tmp_path, "ok", count=6)
    assert [task.status for task in record.tasks] == ["ok"] * 12
    results = tmp_path / "results"
    verdict = write_results(experiment("e9"), record, results, VERSIONS)
    assert verdict is Verdict.SERVES
    assert recorded_verdict(results, "e9") == "serves"
    markdown = (results / "e9.md").read_text("utf-8")
    table = (results / "e9.csv").read_text("utf-8")
    rows = table.strip().splitlines()
    assert len(rows) == 13
    assert rows[0].startswith("run_id,date,glowly,data,photo_id,")
    assert rows[1].startswith("e9-20261202-101500,2026-12-02,0.2.0,0.2.0,")
    for text in (markdown, table):
        assert str(tmp_path) not in text
        assert not re.search(r"/(Users|home|private|tmp)/", text)
    folder = tmp_path / "lab" / record.plan.run_id / record.plan.tasks[0].key
    for name in ("send.jpg", "out.png", "aligned.png", "agy.jsonl", "task.txt", "metrics.json"):
        assert (folder / name).is_file()


def test_a_drifting_route_fails(tmp_path: Path) -> None:
    record = run(tmp_path, "drift")
    verdict = write_results(experiment("e9"), record, tmp_path / "results", VERSIONS)
    assert verdict is Verdict.FAILS
    assert "| editable | frame_ok | eq 1 | 80% | 0% (0/6) | fail |" in (
        tmp_path / "results" / "e9.md"
    ).read_text("utf-8")


def test_quota_stops_the_run(tmp_path: Path) -> None:
    counter = str(tmp_path / "counter")
    record = run(tmp_path, "ok", FAKE_AGY_COUNTER=counter, FAKE_AGY_QUOTA_AFTER="2")
    assert [task.status for task in record.tasks] == ["ok", "ok", "quota_exhausted"]
    assert record.stopped == "quota exhausted"
    verdict = write_results(experiment("e9"), record, tmp_path / "results", VERSIONS, True)
    assert verdict is Verdict.INCONCLUSIVE
    partial = (tmp_path / "results" / "e9.partial.md").read_text("utf-8")
    assert "- **Stopped:** quota exhausted" in partial
    assert not (tmp_path / "results" / "e9.md").exists()


def test_signed_out_agy_stops_the_run(tmp_path: Path) -> None:
    record = run(tmp_path, "logged-out")
    assert len(record.tasks) == 1
    assert record.stopped == "agy is not signed in"


def test_foreign_tools_fail_the_criterion(tmp_path: Path) -> None:
    record = run(tmp_path, "shell")
    assert {task.status for task in record.tasks} == {"foreign_tool"}
    _, results = evaluate(experiment("e9"), record)
    tool_rule = next(result for result in results if result.criterion.name == "image-tool-only")
    assert tool_rule.passed == 0


def test_daily_limit_stops_before_calling_agy(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    tools = bench(tmp_path, limit=1)
    record = execute(plan, tools.runtime, dry_run=False, on_task=lambda _: None)
    assert len(record.tasks) == 1
    assert record.stopped == "daily limit reached"


def test_an_unexpected_error_stays_in_its_task(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    plan.tasks[0].photo.path.write_bytes(b"broken")
    tools = bench(tmp_path)
    record = execute(plan, tools.runtime, dry_run=False, on_task=lambda _: None)
    statuses = [task.status for task in record.tasks]
    assert statuses[0] == "error"
    assert "ImageError" in record.tasks[0].message
    assert statuses.count("ok") == 4
    assert record.stopped is None


def test_an_interruption_keeps_what_ran(tmp_path: Path) -> None:
    plan = plan_run(experiment("e9"), inputs(tmp_path / "eval"), NOW)
    tools = bench(tmp_path)

    def stop(record: TaskRecord) -> None:
        raise KeyboardInterrupt

    record = execute(plan, tools.runtime, dry_run=False, on_task=stop)
    assert len(record.tasks) == 1
    assert record.stopped == "interrupted"


def test_evaluation_rules(tmp_path: Path) -> None:
    record = run(tmp_path, "ok")
    base = record.tasks[0]
    blocked = replace(base, status="safety_blocked", metrics=None)
    no_tools = replace(base, tools=())
    mixed = RunRecord(record.plan, (*record.tasks[:5], blocked), False, None)
    verdict, results = evaluate(experiment("e9"), mixed)
    by_name = {result.criterion.name: result for result in results}
    assert by_name["editable"].measured == 5
    assert verdict is Verdict.SERVES
    assert no_tools.value(by_name["editable"].criterion.metric) is not None
    assert no_tools.value(by_name["image-tool-only"].criterion.metric) is None
    few = RunRecord(record.plan, record.tasks[:3], False, None)
    assert evaluate(experiment("e9"), few)[0] is Verdict.INCONCLUSIVE
    assert by_name["face-landmarks"].measured == 0
