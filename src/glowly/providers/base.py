from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ProviderStatus(StrEnum):
    OK = "ok"
    FOREIGN_TOOL = "foreign_tool"
    QUOTA_EXHAUSTED = "quota_exhausted"
    SAFETY_BLOCKED = "safety_blocked"
    NO_OUTPUT = "no_output"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass(frozen=True)
class EditResult:
    status: ProviderStatus
    image: Path | None
    seconds: float
    model: str | None
    tools: tuple[str, ...]
    foreign_tools: tuple[str, ...]
    unexpected_files: tuple[str, ...]
    total_tokens: int | None
    message: str
