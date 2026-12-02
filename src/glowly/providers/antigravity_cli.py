import hashlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import IO, cast
from urllib.parse import unquote

from glowly.providers.agy_store import (
    CopyError,
    conversation_ids,
    copy_regular,
    existing_conversations,
    find_artifact,
    remove_conversation_folders,
    subagents_of,
)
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
EXIT_WAIT_SECONDS = 5
POLL_SECONDS = 0.2
MAX_MODELS = 50
MESSAGE_LENGTH = 200
FINGERPRINT_LENGTH = 16
OUTPUT_SUFFIXES = {".jpeg": ".jpg"}
REPLY_LIMIT = 256 * 1024
IMAGE_TOOL = "generate_image"
SUBAGENT_TOOL = "invoke_subagent"
MESSAGE_TOOL = "send_message"
DONE_STATE = "DONE"
ALLOWED_TOOLS = frozenset(
    {IMAGE_TOOL, "view_file", "list_dir", "find_by_name", "write_to_file", "ask_permission"}
)
ALLOWED_SUBAGENTS = frozenset({"image-generator"})
MENTION = re.compile(
    r"(?:https?|ftp|file)://[^\s`'\"<>()]*"
    r"|(?<![\w.~/<-])(?:(?:~[\w.-]*/|\.{1,2}/)[^\s`'\"<>()]*|/[^\s`'\"<>()]+)"
)
ENVIRONMENT_KEYS = ("HOME", "USER", "LOGNAME", "PATH", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR")
QUOTA_MARKERS = ("resource_exhausted", "quota", "rate limit")
SAFETY_MARKERS = ("prohibited_content", "image_safety", "safety")
QUOTA_REPLY_MARKERS = ("resource_exhausted", "quota exceeded", "exhausted your capacity")
SAFETY_REPLY_MARKERS = ("prohibited_content", "image_safety")
AUTH_MARKERS = ("authentication required", "not signed in", "login required")
URL_PREFIXES = ("http://", "https://", "ftp://")
NOT_SIGNED_IN = "agy is not signed in; run agy and sign in with your account"
NO_RESULT = "agy ended without a result event"
TOO_LARGE = "agy report is larger than 4 MiB"
NOT_REGULAR = "out.png must be a regular file"
NO_IMAGE_TOOL = "agy wrote out.png without generate_image or the image-generator subagent"
SESSION_DENY = ("read_url(*)", "execute_url(*)", "mcp(*)", "command(*)", "write_file(*)")
SESSION_SETTINGS = json.dumps({"permissions": {"deny": list(SESSION_DENY)}}, separators=(",", ":"))
OTHER_SUBAGENT = "other"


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


@dataclass
class Report:
    folder: Path
    model: str | None = None
    tools: list[str] = field(default_factory=list[str])
    foreign: list[str] = field(default_factory=list[str])
    status: str = ""
    error: str = ""
    total_tokens: int | None = None
    has_result: bool = False
    subagent_steps: set[int] = field(default_factory=set[int])
    subagent_conversations: set[str] = field(default_factory=set[str])
    image_subagent_done: bool = False
    conversation: str | None = None
    reply: list[str] = field(default_factory=list[str])
    reply_size: int = 0

    def conversations(self) -> list[str]:
        own = [self.conversation] if self.conversation else []
        return conversation_ids([*own, *self.subagent_conversations])

    def add_reply(self, text: object) -> None:
        if not isinstance(text, str) or not text:
            return
        self.reply.append(text[-REPLY_LIMIT:])
        self.reply_size += len(self.reply[-1])
        while self.reply_size > REPLY_LIMIT:
            self.reply_size -= len(self.reply.pop(0))


def policy_fingerprint() -> str:
    policy = {
        "settings": SESSION_SETTINGS,
        "tools": sorted(ALLOWED_TOOLS),
        "subagents": sorted(ALLOWED_SUBAGENTS),
        "messages": MESSAGE_TOOL,
    }
    encoded = json.dumps(policy, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:FINGERPRINT_LENGTH]


def minimal_environment() -> dict[str, str]:
    return {key: os.environ[key] for key in ENVIRONMENT_KEYS if key in os.environ}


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
        "--disable-slash-commands",
        "--settings",
        SESSION_SETTINGS,
    ]


def _run(argv: list[str], timeout: int) -> tuple[int, str, str] | None:
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            check=False,
            env=minimal_environment(),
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


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        items = cast(dict[object, object], value).values()
        return [text for item in items for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in cast(list[object], value) for text in _strings(item)]
    return []


def _escapes(text: str, folder: Path) -> bool:
    lowered = text.lower()
    if lowered.startswith(URL_PREFIXES):
        return True
    candidate = unquote(text[len("file://") :]) if lowered.startswith("file://") else text
    looks_like_path = candidate.startswith(("/", "~")) or ".." in candidate.split("/")
    if not looks_like_path:
        return False
    try:
        path = Path(candidate).expanduser()
        resolved = (path if path.is_absolute() else folder / path).resolve()
    except (OSError, ValueError, RuntimeError):
        return True
    return not resolved.is_relative_to(folder.resolve())


def _outside(info: object, folder: Path) -> bool:
    return any(_escapes(text, folder) for text in _strings(info))


def _mentions_outside(info: object, folder: Path) -> bool:
    mentions = (match for text in _strings(info) for match in MENTION.findall(text))
    return any(_escapes(mention, folder) for mention in mentions)


def _subagents(info: object) -> list[dict[str, object]]:
    agents = cast(dict[str, object], info).get("subagents") if isinstance(info, dict) else None
    if not isinstance(agents, list):
        return []
    return [
        cast(dict[str, object], agent) if isinstance(agent, dict) else {}
        for agent in cast(list[object], agents)
    ]


def _agent_outside(agent: dict[str, object], folder: Path) -> bool:
    prompt = agent.get("initial_prompt")
    return _mentions_outside(prompt, folder) or _outside(agent.get("workspace_uris"), folder)


def _subagent_problem(report: Report, event: dict[str, object]) -> str | None:
    info = event.get("subagent_info")
    step = event.get("step_index")
    step_key = step if isinstance(step, int) else None
    if info is None and step_key is not None and step_key in report.subagent_steps:
        report.image_subagent_done |= event.get("state") == DONE_STATE
        return None
    agents = _subagents(info)
    if not agents:
        return "unknown"
    for agent in agents:
        kind = agent.get("type_name")
        if not isinstance(kind, str) or kind not in ALLOWED_SUBAGENTS:
            return OTHER_SUBAGENT if kind else "unknown"
    if any(_agent_outside(agent, report.folder) for agent in agents):
        return "outside"
    if step_key is not None:
        report.subagent_steps.add(step_key)
    conversations = (agent.get("conversation_id") for agent in agents)
    report.subagent_conversations.update(c for c in conversations if isinstance(c, str) and c)
    if event.get("state") == DONE_STATE:
        report.image_subagent_done = True
    return None


def _message_problem(report: Report, event: dict[str, object]) -> str | None:
    info = event.get("tool_info")
    parameters = cast(dict[str, object], info).get("parameters") if isinstance(info, dict) else None
    if not isinstance(parameters, dict):
        return "recipient"
    fields = {
        str(key).lower(): value for key, value in cast(dict[object, object], parameters).items()
    }
    recipient = fields.get("recipient")
    if not isinstance(recipient, str) or recipient not in report.subagent_conversations:
        return "recipient"
    if _mentions_outside(fields.get("message"), report.folder):
        return "outside"
    return None


def _tool_problem(report: Report, tool: str, event: dict[str, object]) -> str | None:
    checks = {SUBAGENT_TOOL: _subagent_problem, MESSAGE_TOOL: _message_problem}
    check = checks.get(tool)
    if check is not None:
        problem = check(report, event)
        if problem is not None:
            return f"{tool}:{problem}"
    elif tool not in ALLOWED_TOOLS:
        return tool
    if _outside(event.get("tool_info"), report.folder):
        return f"{tool}:outside"
    return None


def _event(line: str) -> tuple[str, dict[str, object]] | None:
    try:
        value: object = json.loads(line)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    event = cast(dict[str, object], value)
    kind = event.get("event") or event.get("type")
    name = kind if isinstance(kind, str) else ""
    nested = event.get(name) if name else None
    if isinstance(nested, dict):
        merged = dict(event)
        merged.update(cast(dict[str, object], nested))
        return name, merged
    return name, event


def read_event(report: Report, line: str) -> str | None:
    parsed = _event(line)
    if parsed is None:
        return None
    kind, event = parsed
    conversation = event.get("conversation_id")
    if kind == "init" and isinstance(conversation, str):
        report.conversation = conversation
    report.add_reply(event.get("text_delta"))
    model = event.get("model")
    if isinstance(model, str) and model:
        report.model = model
    tool = event.get("tool_name")
    if isinstance(tool, str) and tool:
        report.tools.append(tool)
        problem = _tool_problem(report, tool, event)
        if problem is not None:
            report.foreign.append(problem)
            return tool
    if kind == "result":
        report.has_result = True
        report.status = str(event.get("status") or "")
        report.error = str(event.get("error") or "")
        report.add_reply(event.get("response"))
        usage = event.get("usage")
        if isinstance(usage, dict):
            tokens = cast(dict[str, object], usage).get("total_tokens")
            report.total_tokens = tokens if isinstance(tokens, int) else None
    return None


def read_report(stream: str, folder: Path) -> Report:
    report = Report(folder)
    for line in stream.splitlines():
        read_event(report, line)
    return report


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        return


def _pump(stream: IO[bytes], lines: "queue.Queue[bytes | None]") -> None:
    for line in iter(lambda: stream.readline(STREAM_LIMIT + 1), b""):
        lines.put(line)
    lines.put(None)


@dataclass
class Session:
    report: Report
    kept: bytearray = field(default_factory=bytearray)
    stop: str | None = None
    before: set[str] = field(default_factory=set[str])


def _watch(process: subprocess.Popen[bytes], session: Session, deadline: float) -> None:
    lines: queue.Queue[bytes | None] = queue.Queue()
    stdout = process.stdout
    if stdout is None:
        return
    reader = threading.Thread(target=_pump, args=(stdout, lines), daemon=True)
    reader.start()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            session.stop = "timeout"
            return
        try:
            line = lines.get(timeout=min(remaining, POLL_SECONDS))
        except queue.Empty:
            continue
        if line is None:
            return
        if len(session.kept) + len(line) > STREAM_LIMIT:
            session.stop = "too_large"
            return
        session.kept.extend(line)
        tool = read_event(session.report, line.decode("utf-8", "replace"))
        if tool is not None:
            session.stop = "foreign"
            return


def _finish(process: subprocess.Popen[bytes], stopped: bool) -> int | None:
    if not stopped:
        try:
            process.wait(timeout=EXIT_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            stopped = True
    _kill_group(process)
    try:
        return process.wait(timeout=EXIT_WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        return None


def _message(report: Report, errors: str) -> str:
    lines = [line.strip() for line in errors.splitlines() if line.strip()]
    text = report.error or (lines[-1] if lines else report.status)
    return text[:MESSAGE_LENGTH]


def _has(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)


def _reply_line(report: Report, markers: tuple[str, ...]) -> str:
    lines = "".join(report.reply).splitlines()
    found = next((line for line in lines if _has(line.lower(), markers)), "")
    return found.strip(" >`")[:MESSAGE_LENGTH]


def _image_observed(report: Report) -> bool:
    return IMAGE_TOOL in report.tools or report.image_subagent_done


def _classify(
    report: Report, errors: str, code: int | None, output: Path
) -> tuple[ProviderStatus, str]:
    text = f"{report.status}\n{report.error}\n{errors}".lower()
    message = _message(report, errors)
    regular = output.is_file() and not output.is_symlink()
    has_output = regular and 0 < output.stat().st_size <= MAX_OUTPUT_BYTES
    reply = "" if has_output else "".join(report.reply).lower()
    quota_text, safety_text = _has(text, QUOTA_MARKERS), _has(text, SAFETY_MARKERS)
    quota_reply, safety_reply = _has(reply, QUOTA_REPLY_MARKERS), _has(reply, SAFETY_REPLY_MARKERS)
    quota_message = message if quota_text else _reply_line(report, QUOTA_REPLY_MARKERS)
    safety_message = message if safety_text else _reply_line(report, SAFETY_REPLY_MARKERS)
    rules: list[tuple[bool, ProviderStatus, str]] = [
        (output.is_symlink(), ProviderStatus.ERROR, NOT_REGULAR),
        (_has(text, AUTH_MARKERS), ProviderStatus.ERROR, NOT_SIGNED_IN),
        (quota_text or quota_reply, ProviderStatus.QUOTA_EXHAUSTED, quota_message),
        (safety_text or safety_reply, ProviderStatus.SAFETY_BLOCKED, safety_message),
        (not report.has_result, ProviderStatus.ERROR, NO_RESULT),
        (has_output and not _image_observed(report), ProviderStatus.ERROR, NO_IMAGE_TOOL),
        (has_output, ProviderStatus.OK, ""),
        (code == 0, ProviderStatus.NO_OUTPUT, "agy finished without writing out.png"),
    ]
    found = ((status, label) for matched, status, label in rules if matched)
    return next(found, (ProviderStatus.ERROR, message))


def _stopped_status(stop: str, report: Report, timeout: int) -> tuple[ProviderStatus, str]:
    if stop == "foreign":
        return ProviderStatus.FOREIGN_TOOL, f"agy used {report.foreign[-1]}, which is not allowed"
    if stop == "timeout":
        return ProviderStatus.TIMEOUT, f"agy did not finish in {timeout} s"
    return ProviderStatus.ERROR, TOO_LARGE


def task_conversations(report: Report, before: set[str]) -> list[str]:
    reported = report.conversations()
    found = [*reported, *(sub for main in reported for sub in subagents_of(main))]
    return [conversation for conversation in conversation_ids(found) if conversation not in before]


def clean_conversations(agy: Path, conversations: list[str], keep: Path) -> None:
    with (keep / ERRORS_NAME).open("a", encoding="utf-8") as log:
        for conversation in conversation_ids(conversations):
            done = _run([str(agy), "conversations", "clean", "--yes", conversation], PROBE_TIMEOUT)
            code = "timeout" if done is None else str(done[0])
            log.write(f"glowly: agy conversations clean {conversation} -> {code}\n")
        for conversation in remove_conversation_folders(conversations):
            log.write(f"glowly: removed the agy folder of {conversation}\n")


def _output(work: Path, report: Report, conversations: list[str], since: float) -> Path:
    output = work / OUTPUT_NAME
    if output.exists() or output.is_symlink():
        return output
    artifact = find_artifact("".join(report.reply), conversations, since)
    return artifact if artifact is not None else output


def _keep_output(output: Path, keep: Path) -> Path | None:
    suffix = output.suffix.lower()
    image = keep / f"out{OUTPUT_SUFFIXES.get(suffix, suffix)}"
    try:
        copy_regular(output, image, MAX_OUTPUT_BYTES)
    except (CopyError, OSError):
        image.unlink(missing_ok=True)
        return None
    return image


@dataclass(frozen=True)
class Outcome:
    status: ProviderStatus
    message: str
    image: Path | None
    seconds: float
    unexpected: tuple[str, ...]


def _run_task(agy: Path, task_text: str, keep: Path, timeout: int, session: Session) -> Outcome:
    work = session.report.folder
    since = time.time()
    started = time.monotonic()
    with (keep / ERRORS_NAME).open("wb") as errors_file:
        process = subprocess.Popen(
            edit_arguments(agy, task_text, timeout),
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=errors_file,
            env=minimal_environment(),
            start_new_session=True,
        )
        _watch(process, session, started + timeout + GRACE_SECONDS)
        code = _finish(process, session.stop is not None)
    seconds = time.monotonic() - started
    (keep / REPORT_NAME).write_bytes(bytes(session.kept))
    errors = (keep / ERRORS_NAME).read_bytes()[:STREAM_LIMIT].decode("utf-8", "replace")
    conversations = task_conversations(session.report, session.before)
    output = _output(work, session.report, conversations, since)
    known = {PHOTO_NAME, OUTPUT_NAME}
    unexpected = tuple(sorted(path.name for path in work.iterdir() if path.name not in known))
    if session.stop is not None:
        status, message = _stopped_status(session.stop, session.report, timeout)
    else:
        status, message = _classify(session.report, errors, code, output)
    image = _keep_output(output, keep) if status is ProviderStatus.OK else None
    if status is ProviderStatus.OK and image is None:
        status, message = ProviderStatus.ERROR, NOT_REGULAR
    return Outcome(status, message, image, seconds, unexpected)


def run_edit(
    agy: Path, photo: Path, task_text: str, keep: Path, timeout: int = TASK_TIMEOUT
) -> EditResult:
    keep.mkdir(parents=True, exist_ok=True)
    session = Session(Report(keep), before=existing_conversations())
    try:
        with tempfile.TemporaryDirectory(prefix="glowly-task-") as temporary:
            session.report.folder = Path(temporary)
            shutil.copyfile(photo, session.report.folder / PHOTO_NAME)
            outcome = _run_task(agy, task_text, keep, timeout, session)
    finally:
        clean_conversations(agy, task_conversations(session.report, session.before), keep)
    report = session.report
    return EditResult(
        status=outcome.status,
        image=outcome.image,
        seconds=outcome.seconds,
        model=report.model,
        tools=tuple(report.tools),
        foreign_tools=tuple(report.foreign),
        unexpected_files=outcome.unexpected,
        total_tokens=report.total_tokens,
        message=outcome.message,
    )
