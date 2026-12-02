import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from PIL import Image

from glowly.catalog.loader import Catalog, load_catalog
from glowly.lab.evalset import EvalPhoto, load_eval_set
from glowly.lab.experiments import Experiment, load_experiments
from glowly.lab.quota import QuotaLedger
from glowly.lab.runner import LabInputs, Runtime
from glowly.prompts.compose import Prompts, load_prompts
from glowly.vision.image import to_uint8
from tests.fixtures.agy import make_fake_agy
from tests.vision.synthetic import texture

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
EXPERIMENTS = ROOT / "lab" / "experiments"
NOW = datetime(2026, 12, 2, 10, 15, 0)
PHOTOS = (
    ("01-closeup-beach", "closeup", "beach", 1),
    ("02-medium-street_day", "medium", "street_day", 1),
    ("03-environmental-nature", "environmental", "nature", 0),
    ("04-full_body-beach", "full_body", "beach", 1),
    ("05-group-event", "group", "event", 3),
    ("06-closeup-studio", "closeup", "studio", 1),
)


def write_eval_set(root: Path, count: int = 3) -> Path:
    for index, (name, framing, scene, people) in enumerate(PHOTOS[:count]):
        folder = root / name
        folder.mkdir(parents=True)
        Image.fromarray(to_uint8(texture(seed=10 + index))).save(folder / "photo.jpg", quality=95)
        labels = {
            "scene_type": scene,
            "setting": "outdoor",
            "time_of_day": "afternoon",
            "light_quality": "soft",
            "light_sources": ["sun"],
            "framing": framing,
            "people": people,
            "consent": "written" if people else "not_applicable",
        }
        (folder / "labels.yaml").write_text(json.dumps(labels), encoding="utf-8")
    return root


def catalog() -> Catalog:
    found, issues = load_catalog(DATA)
    assert issues == []
    assert found is not None
    return found


def prompts() -> Prompts:
    found, issues = load_prompts(DATA)
    assert issues == []
    assert found is not None
    return found


def experiment(experiment_id: str) -> Experiment:
    experiments, issues = load_experiments(EXPERIMENTS)
    assert issues == []
    return next(item for item in experiments if item.id == experiment_id)


def eval_photos(root: Path, count: int = 3) -> list[EvalPhoto]:
    photos, issues = load_eval_set(write_eval_set(root, count))
    assert issues == []
    return photos


def inputs(root: Path, count: int = 3) -> LabInputs:
    return LabInputs(eval_photos(root, count), catalog(), prompts())


@dataclass(frozen=True)
class Bench:
    runtime: Runtime
    ledger: QuotaLedger


def bench(root: Path, limit: int = 20, mode: str = "ok", **settings: str) -> Bench:
    ledger = QuotaLedger(root / "state" / "quota.json", limit, today=lambda: date(2026, 12, 2))
    agy = make_fake_agy(root / "bin", mode, **settings)
    runtime = Runtime(agy=agy, ledger=ledger, folder=root / "lab", detector=None, timeout=60)
    return Bench(runtime, ledger)
