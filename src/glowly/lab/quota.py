import fcntl
import json
import os
import tempfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import cast

KEEP_DAYS = 60
QUOTA_FILE = "quota.json"


class QuotaError(Exception):
    pass


@dataclass
class QuotaLedger:
    path: Path
    limit: int
    today: Callable[[], date] = field(default=date.today)

    def _read(self) -> dict[str, int]:
        if not self.path.is_file():
            return {}
        try:
            raw: object = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise QuotaError(f"{self.path} is unreadable; delete it to reset the count") from error
        if not isinstance(raw, dict):
            raise QuotaError(f"{self.path} is unreadable; delete it to reset the count")
        entries = cast(dict[object, object], raw)
        counts: dict[str, int] = {}
        for key, value in entries.items():
            if isinstance(key, str) and isinstance(value, int):
                counts[key] = value
        return counts

    def _write(self, counts: dict[str, int]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        oldest = (self.today() - timedelta(days=KEEP_DAYS)).isoformat()
        kept = {day: count for day, count in sorted(counts.items()) if day >= oldest}
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".quota-")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(kept, stream, indent=2, sort_keys=True)
            stream.write("\n")
        Path(temporary).replace(self.path)

    def used_today(self) -> int:
        return self._read().get(self.today().isoformat(), 0)

    def remaining(self) -> int:
        return max(0, self.limit - self.used_today())

    @contextmanager
    def _locked(self) -> Generator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with (self.path.parent / f"{self.path.name}.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def reserve(self, count: int = 1) -> bool:
        with self._locked():
            counts = self._read()
            day = self.today().isoformat()
            used = counts.get(day, 0)
            if used + count > self.limit:
                return False
            counts[day] = used + count
            self._write(counts)
            return True
