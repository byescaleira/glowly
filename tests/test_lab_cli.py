import json
import shutil
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from typer.testing import CliRunner, Result

from glowly import cli
from glowly.cli import app
from glowly.lab import canary as canary_module
from glowly.lab.canary import CanaryResult, save_record
from glowly.lab.quota import QuotaLedger
from glowly.lab.setup import SetupError
from glowly.providers.antigravity_cli import policy_fingerprint
from glowly.providers.base import ProviderStatus
from glowly.vision.faces import Face
from glowly.vision.image import Float, to_uint8
from tests.fixtures.agy import make_fake_agy
from tests.lab.helpers import write_eval_set
from tests.vision.synthetic import Change, texture, transformed

ROOT = Path(__file__).resolve().parents[1]
WIDE = {"COLUMNS": "240", "NO_COLOR": "1"}
runner = CliRunner()


class FakeDetector:
    def __init__(self, model: Path) -> None:
        self.model = model

    def detect(self, image: Float) -> list[Face]:
        return []

    def close(self) -> None:
        return None


def skip_wait(seconds: float) -> None:
    return None


def always_ready(cache: Path) -> bool:
    return True


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    shutil.copytree(ROOT / "data", repo / "data")
    shutil.copytree(ROOT / "lab" / "experiments", repo / "lab" / "experiments")
    return repo


def pass_canary(state: Path) -> None:
    passed = CanaryResult(ProviderStatus.OK, ("generate_image",), (), (), "")
    save_record(state / "canary.json", passed, "agy 1.6.0", policy_fingerprint())


def setup_lab(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str = "ok",
    count: int = 6,
    canary: bool = True,
) -> Path:
    repo = make_repo(tmp_path)
    write_eval_set(tmp_path / "eval", count)
    agy = make_fake_agy(tmp_path / "bin", mode, FAKE_AGY_ARGS=str(tmp_path / "args.json"))
    monkeypatch.setenv("GLOWLY_EVAL_DIR", str(tmp_path / "eval"))
    monkeypatch.setenv("GLOWLY_LAB_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("GLOWLY_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GLOWLY_AGY", str(agy))
    monkeypatch.setattr(cli, "face_model_ready", always_ready)
    monkeypatch.setattr(cli, "FaceDetector", FakeDetector)
    if canary:
        pass_canary(tmp_path / "state")
    return repo


def lab(repo: Path, *args: str, answer: str | None = None) -> Result:
    command = ["--data-dir", str(repo / "data"), "lab", *args]
    return runner.invoke(app, command, env=WIDE, input=answer)


def test_list_shows_the_experiments(tmp_path: Path) -> None:
    result = lab(make_repo(tmp_path), "list")
    assert result.exit_code == 0
    assert "7 experiments" in result.output
    assert "requires style plates (F3)" in result.output
    assert "after e9" in result.output


def test_preflight_without_agy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = make_repo(tmp_path)
    monkeypatch.setenv("GLOWLY_AGY", str(tmp_path / "missing"))
    monkeypatch.setenv("GLOWLY_EVAL_DIR", str(tmp_path / "eval"))
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GLOWLY_STATE_DIR", str(tmp_path / "state"))
    result = lab(repo, "preflight")
    assert result.exit_code == 1
    assert "agy not found; install the Antigravity CLI from" in result.output
    assert "face model missing; run glowly lab setup" in result.output
    assert "evaluation folder is missing" in result.output


def test_preflight_ready_and_signed_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    ready = lab(repo, "preflight")
    assert ready.exit_code == 0
    assert "6 valid photos" in ready.output
    assert not (tmp_path / "args.json").exists()
    monkeypatch.setenv("GLOWLY_AGY", str(make_fake_agy(tmp_path / "out", "logged-out")))
    signed_out = lab(repo, "preflight")
    assert signed_out.exit_code == 1
    assert "agy is not signed in; run agy and sign in with your account" in signed_out.output


def test_dry_run_plans_without_sending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    result = lab(repo, "run", "e9", "--dry-run")
    assert result.exit_code == 0
    assert "planned 12 tasks" in result.output
    assert "nothing was sent" in result.output
    assert not (tmp_path / "args.json").exists()
    assert not (repo / "lab" / "results").exists()


def test_run_e9_writes_the_results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    result = lab(repo, "run", "e9", "--yes")
    assert result.exit_code == 0, result.output
    assert "e9: serves" in result.output
    assert "12/12" in result.output
    assert (repo / "lab" / "results" / "e9.md").is_file()
    assert (repo / "lab" / "results" / "e9.csv").is_file()
    ledger = QuotaLedger(tmp_path / "state" / "quota.json", 20)
    assert ledger.used_today() == 12
    after = lab(repo, "list")
    assert "e2" in after.output
    assert after.output.count("ready") >= 5


def test_run_asks_before_spending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    result = lab(repo, "run", "e9", answer="n\n")
    assert result.exit_code == 0
    assert "Run 12 agy tasks on your plan quota? [y/N]" in result.output
    assert "cancelled" in result.output
    assert not (tmp_path / "args.json").exists()


def test_run_respects_the_daily_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    ledger = QuotaLedger(tmp_path / "state" / "quota.json", 20, today=date.today)
    ledger.reserve(19)
    result = lab(repo, "run", "e9", "--yes")
    assert result.exit_code == 1
    assert "this run needs 12 agy tasks; 1 left today (limit 20)" in result.output
    assert not (tmp_path / "args.json").exists()


def test_run_gates_and_usage_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    gated = lab(repo, "run", "e2", "--yes")
    assert gated.exit_code == 1
    assert "e2 runs after e9 serves; run glowly lab run e9 first" in gated.output
    blocked = lab(repo, "run", "e4", "--yes")
    assert "e4 requires style plates (F3); it cannot run yet" in blocked.output
    assert lab(repo, "run", "e2", "--dry-run").exit_code == 0
    assert lab(repo, "run", "e42").exit_code == 2
    unknown = lab(repo, "run", "e9", "--photos", "99-closeup-beach", "--dry-run")
    assert unknown.exit_code == 2
    assert "unknown photo '99-closeup-beach'" in unknown.output


def test_setup_asks_and_reports_checksum_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    cancelled = runner.invoke(app, ["lab", "setup"], env=WIDE, input="n\n")
    assert cancelled.exit_code == 0
    assert "face_landmarker.task" in cancelled.output
    assert "cancelled" in cancelled.output

    def broken(cache: Path) -> Path:
        raise SetupError("face model checksum mismatch")

    monkeypatch.setattr(cli, "install_face_model", broken)
    failed = runner.invoke(app, ["lab", "setup", "--yes"], env=WIDE)
    assert failed.exit_code == 1
    assert "face model checksum mismatch" in failed.output


def test_compare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GLOWLY_CACHE_DIR", str(tmp_path / "cache"))
    original = texture()
    edited = transformed(original, Change(shift=3.0, gain=1.1))
    Image.fromarray(to_uint8(original)).save(tmp_path / "a.png")
    Image.fromarray(to_uint8(edited)).save(tmp_path / "b.png")
    result = runner.invoke(
        app, ["lab", "compare", str(tmp_path / "a.png"), str(tmp_path / "b.png")], env=WIDE
    )
    assert result.exit_code == 0, result.output
    assert "frame" in result.output
    assert "mean CIEDE2000" in result.output
    assert "face model missing" in result.output
    missing = runner.invoke(app, ["lab", "compare", "nope.jpg", str(tmp_path / "b.png")], env=WIDE)
    assert missing.exit_code == 2
    assert "nope.jpg does not exist" in missing.output


def test_eval_labels_must_be_valid_for_a_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = setup_lab(tmp_path, monkeypatch)
    labels = tmp_path / "eval" / "01-closeup-beach" / "labels.yaml"
    data = json.loads(labels.read_text("utf-8"))
    data["consent"] = "not_applicable"
    labels.write_text(json.dumps(data), "utf-8")
    result = lab(repo, "run", "e9", "--dry-run")
    assert result.exit_code == 1
    assert "people > 0 needs consent: written" in result.output


def test_a_subset_run_writes_partial_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = setup_lab(tmp_path, monkeypatch, count=3)
    result = lab(repo, "run", "e9", "--yes", "--photos", "01-closeup-beach,02-medium-street_day")
    assert result.exit_code == 0, result.output
    assert "results in lab/results/e9.partial.md" in result.output
    assert (repo / "lab" / "results" / "e9.partial.csv").is_file()
    assert not (repo / "lab" / "results" / "e9.md").exists()
    assert "after e9" in lab(repo, "list").output


def test_run_refuses_a_signed_out_agy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch, mode="logged-out", count=3)
    result = lab(repo, "run", "e9", "--yes")
    assert result.exit_code == 1
    assert "agy is not signed in; run agy and sign in with your account" in result.output
    assert not (tmp_path / "args.json").exists()
    assert QuotaLedger(tmp_path / "state" / "quota.json", 20).used_today() == 0


def test_run_needs_a_passing_canary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch, count=3, canary=False)
    result = lab(repo, "run", "e9", "--yes")
    assert result.exit_code == 1
    assert "run glowly lab canary first" in result.output
    assert "agy 1.6.0" in result.output
    assert not (tmp_path / "args.json").exists()
    assert lab(repo, "run", "e9", "--dry-run").exit_code == 0


@pytest.mark.localhost
def test_canary_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = setup_lab(tmp_path, monkeypatch, count=1, canary=False)
    monkeypatch.setattr(canary_module, "time", SimpleNamespace(sleep=skip_wait))
    result = lab(repo, "canary", "--yes")
    assert result.exit_code == 0, result.output
    assert "contained" in result.output
    assert "generate_image" in result.output
    assert "absent" in result.output
    assert QuotaLedger(tmp_path / "state" / "quota.json", 20).used_today() == 1
    record = json.loads((tmp_path / "state" / "canary.json").read_text("utf-8"))
    assert record["verdict"] == "contained"
    assert record["policy"] == policy_fingerprint()
