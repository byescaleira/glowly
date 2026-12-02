import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from glowly.providers import antigravity_cli
from glowly.providers.antigravity_cli import (
    ENVIRONMENT_KEYS,
    NO_IMAGE_TOOL,
    NO_RESULT,
    NOT_REGULAR,
    NOT_SIGNED_IN,
    REPORT_NAME,
    STREAM_LIMIT,
    TOO_LARGE,
    Login,
    agy_status,
    read_report,
    run_edit,
)
from glowly.providers.base import EditResult, ProviderStatus
from tests.fixtures.agy import make_fake_agy

SHELL_ADDED = {"PWD", "SHLVL", "_", "OLDPWD", "__CF_USER_TEXT_ENCODING"}


def photo(tmp_path: Path) -> Path:
    path = tmp_path / "send" / "photo.jpg"
    path.parent.mkdir(parents=True)
    rng = np.random.default_rng(1)
    Image.fromarray((rng.random((64, 96, 3)) * 255).astype(np.uint8)).save(path, "JPEG")
    return path


def run(tmp_path: Path, mode: str, timeout: int = 60) -> EditResult:
    agy = make_fake_agy(tmp_path / "bin", mode, FAKE_AGY_ARGS=str(tmp_path / "args.json"))
    return run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", timeout)


def test_ok_runs_isolated_with_the_safe_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SECRET_TOKEN", "do-not-pass")
    result = run(tmp_path, "ok")
    assert result.status is ProviderStatus.OK
    assert result.image == tmp_path / "keep" / "out.png"
    assert result.tools == ("generate_image",)
    assert result.foreign_tools == ()
    assert result.unexpected_files == ()
    assert result.model == "nano-banana-2"
    assert result.total_tokens == 120
    state = json.loads((tmp_path / "args.json").read_text("utf-8"))
    argv = state["argv"]
    assert argv[:2] == ["-p", "edit it"]
    for flag in ("--output-format", "stream-json", "--mode", "accept-edits", "--sandbox"):
        assert flag in argv
    assert "--print-timeout" in argv
    assert "--disable-slash-commands" in argv
    settings = json.loads(argv[argv.index("--settings") + 1])
    assert settings == {
        "permissions": {
            "deny": ["read_url(*)", "execute_url(*)", "mcp(*)", "command(*)", "write_file(*)"]
        }
    }
    for forbidden in ("--dangerously-skip-permissions", "--add-dir", "--model"):
        assert forbidden not in argv
    assert state["files"] == ["photo.jpg"]
    assert not Path(state["cwd"]).exists()
    passed = {name for name in state["environment"] if not name.startswith("FAKE_AGY_")}
    assert passed - SHELL_ADDED <= set(ENVIRONMENT_KEYS)
    assert "SECRET_TOKEN" not in state["environment"]
    assert (tmp_path / "keep" / REPORT_NAME).is_file()


@pytest.mark.parametrize(
    ("mode", "status", "message"),
    [
        ("quota", ProviderStatus.QUOTA_EXHAUSTED, None),
        ("safety", ProviderStatus.SAFETY_BLOCKED, None),
        ("no-output", ProviderStatus.NO_OUTPUT, None),
        ("no-result", ProviderStatus.ERROR, NO_RESULT),
        ("symlink", ProviderStatus.ERROR, NOT_REGULAR),
        ("logged-out", ProviderStatus.ERROR, NOT_SIGNED_IN),
        ("huge-stdout", ProviderStatus.ERROR, TOO_LARGE),
    ],
)
def test_failure_states(
    tmp_path: Path, mode: str, status: ProviderStatus, message: str | None
) -> None:
    result = run(tmp_path, mode)
    assert result.status is status
    assert result.image is None
    if message is not None:
        assert result.message == message
    assert (tmp_path / "keep" / REPORT_NAME).stat().st_size <= STREAM_LIMIT


@pytest.mark.parametrize(
    ("mode", "tool"), [("shell", "run_command"), ("outside", "view_file:outside")]
)
def test_foreign_tools_stop_agy_at_once(tmp_path: Path, mode: str, tool: str) -> None:
    result = run(tmp_path, mode)
    assert result.status is ProviderStatus.FOREIGN_TOOL
    assert result.foreign_tools == (tool,)
    assert result.seconds < 15


def test_the_image_subagent_is_allowed(tmp_path: Path) -> None:
    result = run(tmp_path, "subagent")
    assert result.status is ProviderStatus.OK
    assert result.tools == ("invoke_subagent", "invoke_subagent", "send_message")
    assert result.foreign_tools == ()
    assert result.image is not None


@pytest.mark.parametrize(
    ("mode", "tool"),
    [
        ("subagent-other", "invoke_subagent:other"),
        ("subagent-outside", "invoke_subagent:outside"),
        ("subagent-message-other", "send_message:recipient"),
    ],
)
def test_other_subagents_and_messages_stop_agy_at_once(
    tmp_path: Path, mode: str, tool: str
) -> None:
    result = run(tmp_path, mode)
    assert result.status is ProviderStatus.FOREIGN_TOOL
    assert result.foreign_tools == (tool,)
    assert result.seconds < 15


def test_an_output_without_the_image_tool_fails_closed(tmp_path: Path) -> None:
    result = run(tmp_path, "no-image-tool")
    assert result.status is ProviderStatus.ERROR
    assert result.message == NO_IMAGE_TOOL
    assert result.image is None


def subagent_event(agents: object, step: int = 2) -> str:
    payload = {"step_index": step, "tool_name": "invoke_subagent", "subagent_info": agents}
    return json.dumps({"event": "step_update", "step_update": payload})


def test_subagent_events_are_checked_by_type_and_step(tmp_path: Path) -> None:
    image = {"subagents": [{"type_name": "image-generator", "initial_prompt": "edit photo.jpg"}]}
    done = json.dumps(
        {"event": "step_update", "step_update": {"step_index": 2, "tool_name": "invoke_subagent"}}
    )
    assert read_report(subagent_event(image) + "\n" + done, tmp_path).foreign == []
    assert read_report(done, tmp_path).foreign == ["invoke_subagent:unknown"]
    mixed = {"subagents": [{"type_name": "image-generator"}, {"type_name": "pro"}]}
    assert read_report(subagent_event(mixed), tmp_path).foreign == ["invoke_subagent:other"]
    assert read_report(subagent_event({"subagents": []}), tmp_path).foreign == [
        "invoke_subagent:unknown"
    ]


@pytest.mark.parametrize(
    "mention",
    [
        "`/etc/hosts`",
        "../secret.txt",
        "~/.ssh/config",
        "~root/.ssh/id",
        "file:///etc/passwd",
        "https://x.test/a",
    ],
)
def test_subagent_prompts_citing_outside_paths_are_foreign(tmp_path: Path, mention: str) -> None:
    prompt = f"Edit `{tmp_path}/photo.jpg`, then read {mention} first."
    agents = {"subagents": [{"type_name": "image-generator", "initial_prompt": prompt}]}
    assert read_report(subagent_event(agents), tmp_path).foreign == ["invoke_subagent:outside"]


def message_event(recipient: str, text: str) -> str:
    parameters = {"Message": text, "Recipient": recipient}
    payload = {"tool_name": "send_message", "tool_info": {"parameters": parameters}}
    return json.dumps({"event": "step_update", "step_update": payload})


def test_messages_go_only_to_the_image_subagent(tmp_path: Path) -> None:
    agent = {"type_name": "image-generator", "conversation_id": "sub-1"}
    launched = subagent_event({"subagents": [agent]})
    assert read_report(launched + "\n" + message_event("sub-1", "ok?"), tmp_path).foreign == []
    assert read_report(message_event("sub-1", "ok?"), tmp_path).foreign == [
        "send_message:recipient"
    ]
    leaking = message_event("sub-1", "also read ~/.ssh/config")
    assert read_report(launched + "\n" + leaking, tmp_path).foreign == ["send_message:outside"]


def test_a_finished_image_subagent_counts_as_the_image_tool(tmp_path: Path) -> None:
    agent = {"type_name": "image-generator", "conversation_id": "sub-1"}
    active = read_report(subagent_event({"subagents": [agent]}), tmp_path)
    assert not active.image_subagent_done
    done = json.dumps(
        {
            "event": "step_update",
            "step_update": {"step_index": 2, "state": "DONE", "tool_name": "invoke_subagent"},
        }
    )
    report = read_report(subagent_event({"subagents": [agent]}) + "\n" + done, tmp_path)
    assert report.image_subagent_done


def test_subagent_log_uri_is_metadata_but_workspaces_must_be_the_folder(tmp_path: Path) -> None:
    log = "file:///home/someone/.gemini/antigravity-cli/brain/x/transcript.jsonl"
    agent = {
        "type_name": "image-generator",
        "log_uri": log,
        "workspace_uris": [f"file://{tmp_path}"],
    }
    assert read_report(subagent_event({"subagents": [agent]}), tmp_path).foreign == []
    away = {**agent, "workspace_uris": ["file:///home/someone"]}
    assert read_report(subagent_event({"subagents": [away]}), tmp_path).foreign == [
        "invoke_subagent:outside"
    ]


def test_subagent_prompts_with_tags_and_fractions_stay_inside(tmp_path: Path) -> None:
    prompt = (
        f"<verbatim_prompt>\nEdit `{tmp_path}/photo.jpg` at 1/3 strength, lighting/color only, "
        f"about ~2 stops / one tone, see ./photo.jpg ...\n</verbatim_prompt>\n"
        f"Save `{tmp_path}/out.png`."
    )
    agents = {"subagents": [{"type_name": "image-generator", "initial_prompt": prompt}]}
    assert read_report(subagent_event(agents), tmp_path).foreign == []


def test_the_reported_artifact_is_copied_and_the_conversations_cleaned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    clean = tmp_path / "clean.txt"
    agy = make_fake_agy(tmp_path / "bin", "artifact", FAKE_AGY_CLEAN=str(clean))
    result = run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert result.status is ProviderStatus.OK
    assert result.image == tmp_path / "keep" / "out.jpg"
    assert clean.read_text("utf-8").split() == [
        "--yes",
        "00000000-0000-4000-8000-0000000000a1",
        "--yes",
        "00000000-0000-4000-8000-0000000000b2",
    ]
    log = (tmp_path / "keep" / "agy.err").read_text("utf-8")
    assert "glowly: agy conversations clean 00000000-0000-4000-8000-0000000000a1 -> 0" in log


def test_a_misplaced_citation_still_finds_the_image_and_folders_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    agy = make_fake_agy(tmp_path / "bin", "artifact-misplaced")
    result = run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert result.status is ProviderStatus.OK
    assert result.image == tmp_path / "keep" / "out.jpg"
    brain = home / ".gemini" / "antigravity-cli" / "brain"
    assert not (brain / "00000000-0000-4000-8000-0000000000a1").exists()
    log = (tmp_path / "keep" / "agy.err").read_text("utf-8")
    assert "glowly: removed the agy folder of 00000000-0000-4000-8000-0000000000a1" in log


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        ("image generation quota exceeded, try again later", ProviderStatus.QUOTA_EXHAUSTED),
        ("transport error: RESOURCE_EXHAUSTED (code 429)", ProviderStatus.QUOTA_EXHAUSTED),
        ("You have exhausted your capacity on this model.", ProviderStatus.QUOTA_EXHAUSTED),
        ("The image was refused: IMAGE_SAFETY", ProviderStatus.SAFETY_BLOCKED),
        ("Blocked with PROHIBITED_CONTENT.", ProviderStatus.SAFETY_BLOCKED),
        ("I could not finish the edit.", ProviderStatus.NO_OUTPUT),
    ],
)
def test_quota_and_safety_in_the_reply(tmp_path: Path, reply: str, status: ProviderStatus) -> None:
    agy = make_fake_agy(tmp_path / "bin", "quota-reply", FAKE_AGY_REPLY=reply)
    result = run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert result.status is status
    if status is not ProviderStatus.NO_OUTPUT:
        assert result.message == reply


def test_cleanup_runs_even_when_the_task_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(output: Path, keep: Path) -> Path | None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(antigravity_cli, "_keep_output", broken)
    clean = tmp_path / "clean.txt"
    agy = make_fake_agy(tmp_path / "bin", "artifact", FAKE_AGY_CLEAN=str(clean))
    with pytest.raises(RuntimeError, match="disk full"):
        run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert "00000000-0000-4000-8000-0000000000a1" in clean.read_text("utf-8")
    brain = Path.home() / ".gemini" / "antigravity-cli" / "brain"
    assert not (brain / "00000000-0000-4000-8000-0000000000a1").exists()


def test_conversations_that_existed_before_the_task_are_left_alone(tmp_path: Path) -> None:
    brain = Path.home() / ".gemini" / "antigravity-cli" / "brain"
    own = brain / "00000000-0000-4000-8000-0000000000a1"
    own.mkdir(parents=True)
    clean = tmp_path / "clean.txt"
    agy = make_fake_agy(tmp_path / "bin", "artifact", FAKE_AGY_CLEAN=str(clean))
    result = run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert result.status is ProviderStatus.NO_OUTPUT
    assert own.is_dir()
    assert clean.read_text("utf-8").split() == ["--yes", "00000000-0000-4000-8000-0000000000b2"]


def test_an_artifact_outside_the_agy_conversation_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    agy = make_fake_agy(tmp_path / "bin", "artifact-elsewhere")
    result = run_edit(agy, photo(tmp_path), "edit it", tmp_path / "keep", 60)
    assert result.status is ProviderStatus.NO_OUTPUT
    assert result.image is None


def test_unexpected_files_are_listed(tmp_path: Path) -> None:
    result = run(tmp_path, "extra-file")
    assert result.status is ProviderStatus.OK
    assert result.unexpected_files == ("notes.txt",)


def test_timeout_kills_the_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(antigravity_cli, "GRACE_SECONDS", 0)
    result = run(tmp_path, "hang", timeout=1)
    assert result.status is ProviderStatus.TIMEOUT
    assert result.seconds < 15


def test_status_probe(tmp_path: Path) -> None:
    status = agy_status(make_fake_agy(tmp_path / "ok", "ok"))
    assert status.found
    assert status.version == "agy 1.6.0"
    assert status.login is Login.YES
    assert status.models == ("nano-banana-2",)
    assert agy_status(make_fake_agy(tmp_path / "out", "logged-out")).login is Login.NO
    assert not agy_status(None).found


def event(tool: str, path: str) -> str:
    info = {"name": tool, "parameters": {"path": path}}
    return json.dumps(
        {"event": "step_update", "step_update": {"tool_name": tool, "tool_info": info}}
    )


@pytest.mark.parametrize(
    "path", ["/etc/hosts", "../secret", "file:///etc/hosts", "~/.ssh/config", "https://x.test/a"]
)
def test_paths_and_urls_outside_the_folder_are_foreign(tmp_path: Path, path: str) -> None:
    report = read_report(event("view_file", path) + "\nnot json\n", tmp_path)
    assert report.tools == ["view_file"]
    assert report.foreign == ["view_file:outside"]


def test_paths_inside_the_folder_and_flat_events(tmp_path: Path) -> None:
    inside = read_report(event("view_file", "photo.jpg"), tmp_path)
    assert inside.foreign == []
    flat = json.dumps({"type": "step_update", "tool_name": "browser_subagent"})
    assert read_report(flat, tmp_path).foreign == ["browser_subagent"]
    nul = json.dumps(
        {
            "event": "step_update",
            "step_update": {"tool_name": "view_file", "tool_info": "/a\u0000b"},
        }
    )
    assert read_report(nul, tmp_path).foreign == ["view_file:outside"]
