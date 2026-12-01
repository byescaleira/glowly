import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast

from glowly.providers.base import EditResult, ProviderStatus

PHOTO_NAME = "photo.jpg"
OUTPUT_NAME = "out.png"
REPORT_NAME = "agy.jsonl"
ERRORS_NAME = "agy.err"
STREAM_LIMIT = 4 * 1024 * 1024
MAX_OUTPUT_BYTES = 50 * 1024 * 1024
PROBE_TIMEOUT = 20
TASK_TIMEOUT = 300
GRACE_SECONDS = 15
MAX_MODELS = 50
MESSAGE_LENGTH = 200
QUOTA_MARKERS = ("resource_exhausted", "quota", "rate limit")
SAFETY_MARKERS = ("prohibited_content", "image_safety", "safety")
AUTH_MARKERS = ("authentication required", "not signed in", "login required")
FOREIGN_MARKERS = (
    "command",
    "shell",
    "terminal",
    "exec",
    "browser",
    "fetch",
    "url",
    "web",
    "search",
    "mcp",
)
NOT_SIGNED_IN = "agy is not signed in; run agy and sign in with your account"


class Login(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AgyStatus:
    found: bool
    version: str | None
    login: Login
    models: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    model: str | None
    tools: tuple[str, ...]
    foreign: tuple[str, ...]
    status: str
    error: str
    total_tokens: int | None


def edit_arguments(agy: Path, task_text: str, timeout: int) -> list[str]:
    return [
        str(agy),
        "-p",
        task_text,
        "--output-format",
        "stream-json",
        "--mode",
        "accept-edits",
        "--sandbox",
        "--print-timeout",
        f"{timeout}s",
    ]


def _run(argv: list[str], timeout: int) -> tuple[int, str, str] | None:
    try:
        done = subprocess.run(
            argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = done.stdout[:STREAM_LIMIT].decode("utf-8", "replace")
    err = done.stderr[:STREAM_LIMIT].decode("utf-8", "replace")
    return done.returncode, out, err


def agy_status(agy: Path | None) -> AgyStatus:
    if agy is None:
        return AgyStatus(False, None, Login.UNKNOWN, ())
    version_run = _run([str(agy), "--version"], PROBE_TIMEOUT)
    version = None
    if version_run is not None and version_run[0] == 0:
        version = next((line.strip() for line in version_run[1].splitlines() if line.strip()), None)
    models_run = _run([str(agy), "models"], PROBE_TIMEOUT)
    if models_run is None:
        return AgyStatus(True, version, Login.UNKNOWN, ())
    code, out, err = models_run
    if code == 0:
        names = tuple(line.strip()[:120] for line in out.splitlines() if line.strip())
        return AgyStatus(True, version, Login.YES, names[:MAX_MODELS])
    text = f"{out}\n{err}".lower()
    login = Login.NO if any(marker in text for marker in AUTH_MARKERS) else Login.UNKNOWN
    return AgyStatus(True, version, login, ())


def _events(stream: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for line in stream.splitlines():
        try:
            value: object = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            events.append(cast(dict[str, object], value))
    return events


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [
            text for item in cast(dict[object, object], value).values() for text in _strings(item)
        ]
    if isinstance(value, list):
        return [text for item in cast(list[object], value) for text in _strings(item)]
    return []


def _outside(info: object, folder: Path) -> bool:
    for text in _strings(info):
        if text.startswith(("/", "~")):
            path = Path(text).expanduser().resolve()
            if not path.is_relative_to(folder.resolve()):
                return True
    return False


def read_report(stream: str, folder: Path) -> Report:
    model: str | None = None
    tools: list[str] = []
    foreign: list[str] = []
    status = ""
    error = ""
    total: int | None = None
    for event in _events(stream):
        found = event.get("model")
        if isinstance(found, str) and found:
            model = found
        tool = event.get("tool_name")
        if isinstance(tool, str) and tool:
            tools.append(tool)
            lowered = tool.lower()
            if any(marker in lowered for marker in FOREIGN_MARKERS):
                foreign.append(tool)
            elif _outside(event.get("tool_info"), folder):
                foreign.append(f"{tool}:outside")
        if event.get("type") == "result":
            status = str(event.get("status") or "")
            error = str(event.get("error") or "")
            usage = event.get("usage")
            if isinstance(usage, dict):
                value = cast(dict[str, object], usage).get("total_tokens")
                total = value if isinstance(value, int) else None
    return Report(model, tuple(tools), tuple(foreign), status, error, total)


def _message(report: Report, errors: str) -> str:
    lines = [line.strip() for line in errors.splitlines() if line.strip()]
    text = report.error or (lines[-1] if lines else report.status)
    return text[:MESSAGE_LENGTH]


def _classify(
    report: Report, errors: str, code: int | None, has_output: bool
) -> tuple[ProviderStatus, str]:
    text = f"{report.status}\n{report.error}\n{errors}".lower()
    if has_output:
        return ProviderStatus.OK, ""
    if any(marker in text for marker in QUOTA_MARKERS):
        return ProviderStatus.QUOTA_EXHAUSTED, _message(report, errors)
    if any(marker in text for marker in SAFETY_MARKERS):
        return ProviderStatus.SAFETY_BLOCKED, _message(report, errors)
    if any(marker in text for marker in AUTH_MARKERS):
        return ProviderStatus.ERROR, NOT_SIGNED_IN
    if code == 0:
        return ProviderStatus.NO_OUTPUT, "agy finished without writing out.png"
    return ProviderStatus.ERROR, _message(report, errors)


def _communicate(process: subprocess.Popen[bytes], timeout: int) -> tuple[bytes, bytes, bool]:
    try:
        out, err = process.communicate(timeout=timeout + GRACE_SECONDS)
        return out, err, False
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        out, err = process.communicate()
        return out, err, True


def run_edit(
    agy: Path, photo: Path, task_text: str, keep: Path, timeout: int = TASK_TIMEOUT
) -> EditResult:
    keep.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="glowly-task-") as temporary:
        work = Path(temporary)
        shutil.copyfile(photo, work / PHOTO_NAME)
        started = time.monotonic()
        process = subprocess.Popen(
            edit_arguments(agy, task_text, timeout),
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        out, err, timed_out = _communicate(process, timeout)
        seconds = time.monotonic() - started
        stream = out[:STREAM_LIMIT]
        errors = err[:STREAM_LIMIT]
        (keep / REPORT_NAME).write_bytes(stream)
        (keep / ERRORS_NAME).write_bytes(errors)
        report = read_report(stream.decode("utf-8", "replace"), work)
        output = work / OUTPUT_NAME
        has_output = output.is_file() and 0 < output.stat().st_size <= MAX_OUTPUT_BYTES
        unexpected = tuple(
            sorted(
                path.name for path in work.iterdir() if path.name not in {PHOTO_NAME, OUTPUT_NAME}
            )
        )
        image = None
        if has_output and not timed_out:
            image = keep / OUTPUT_NAME
            shutil.copyfile(output, image)
    if timed_out:
        status, message = ProviderStatus.TIMEOUT, f"agy did not finish in {timeout} s"
    else:
        text = errors.decode("utf-8", "replace")
        status, message = _classify(report, text, process.returncode, image is not None)
    return EditResult(
        status=status,
        image=image,
        seconds=seconds,
        model=report.model,
        tools=report.tools,
        foreign_tools=report.foreign,
        unexpected_files=unexpected,
        total_tokens=report.total_tokens,
        message=message,
    )
