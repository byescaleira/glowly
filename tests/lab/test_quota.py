import threading
from datetime import date
from pathlib import Path

import pytest

from glowly.lab.quota import QuotaError, QuotaLedger


def test_reserve_counts_per_day_and_stops_at_the_limit(tmp_path: Path) -> None:
    days = [date(2026, 12, 2)]
    ledger = QuotaLedger(tmp_path / "quota.json", limit=20, today=lambda: days[0])
    assert ledger.remaining() == 20
    for _ in range(19):
        assert ledger.reserve()
    assert ledger.used_today() == 19
    assert ledger.remaining() == 1
    assert not ledger.reserve(12)
    assert ledger.reserve()
    assert not ledger.reserve()
    days[0] = date(2026, 12, 3)
    assert ledger.used_today() == 0
    assert ledger.reserve(12)


def test_old_days_are_dropped(tmp_path: Path) -> None:
    days = [date(2026, 1, 1)]
    ledger = QuotaLedger(tmp_path / "quota.json", limit=5, today=lambda: days[0])
    ledger.reserve()
    days[0] = date(2026, 6, 1)
    ledger.reserve()
    assert "2026-01-01" not in (tmp_path / "quota.json").read_text("utf-8")


def test_unreadable_file(tmp_path: Path) -> None:
    path = tmp_path / "quota.json"
    path.write_text("[", encoding="utf-8")
    with pytest.raises(QuotaError, match="unreadable"):
        QuotaLedger(path, limit=5).used_today()


def test_concurrent_reservations_do_not_lose_counts(tmp_path: Path) -> None:
    ledger = QuotaLedger(tmp_path / "quota.json", limit=100, today=lambda: date(2026, 12, 2))

    def spend() -> None:
        for _ in range(15):
            assert ledger.reserve()

    workers = [threading.Thread(target=spend) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert ledger.used_today() == 60
