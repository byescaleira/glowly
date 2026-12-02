import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

IMAGE_TOOL = "generate_image"
SUBAGENT_STEP = 2
SUBAGENT_ID = "00000000-0000-4000-8000-0000000000b2"
MAIN_ID = "00000000-0000-4000-8000-0000000000a1"
ARTIFACT_MODES = frozenset({"artifact", "artifact-elsewhere", "artifact-misplaced", "quota-reply"})
QUOTA_REPLY = (
    "The image generation tool failed: `image generation quota exceeded, try again later: "
    "transport error (ResourceExhausted, HTTP 429): You have exhausted your capacity on this "
    "model. Your quota will reset after 4h47m33s.: RESOURCE_EXHAUSTED (code 429)`"
)
SUBAGENT_MODES = frozenset(
    {"subagent", "subagent-other", "subagent-outside", "subagent-message-other"}
)


def emit(kind: str, payload: dict[str, object]) -> None:
    print(json.dumps({"event": kind, kind: payload}), flush=True)


def step(tool: str, info: dict[str, object]) -> None:
    emit(
        "step_update",
        {"step_type": "tool", "state": "running", "tool_name": tool, "tool_info": info},
    )


def delegate(kind: str, prompt: str) -> None:
    agent = {"type_name": kind, "role": "Image Editor", "initial_prompt": prompt}
    emit(
        "step_update",
        {
            "step_index": SUBAGENT_STEP,
            "step_type": "subagent",
            "state": "ACTIVE",
            "tool_name": "invoke_subagent",
            "subagent_info": {"subagents": [agent]},
        },
    )


def regrade(drift: bool, target: str = "out.png") -> None:
    with Image.open("photo.jpg") as photo:
        pixels = np.asarray(photo.convert("RGB"), dtype=np.float32) / 255.0
    graded = np.clip((pixels * 1.15) ** 0.85, 0.0, 1.0)
    if drift:
        graded = np.roll(graded, round(graded.shape[1] * 0.05), axis=1)
    Image.fromarray((graded * 255.0 + 0.5).astype(np.uint8)).save(target)


def quota_reached() -> bool:
    counter_path = os.environ.get("FAKE_AGY_COUNTER")
    limit = int(os.environ.get("FAKE_AGY_QUOTA_AFTER", "0"))
    if not counter_path or limit <= 0:
        return False
    counter = Path(counter_path)
    count = int(counter.read_text("utf-8")) if counter.exists() else 0
    counter.write_text(str(count + 1), "utf-8")
    return count >= limit


def probe(argv: list[str], mode: str) -> int | None:
    if argv[:1] == ["--version"]:
        print("agy 1.6.0")
        return 0
    if argv[:2] == ["conversations", "clean"]:
        log = os.environ.get("FAKE_AGY_CLEAN")
        if log:
            with Path(log).open("a", encoding="utf-8") as handle:
                handle.write(" ".join(argv[2:]) + "\n")
        return 0
    if argv[:1] == ["models"]:
        if mode == "logged-out":
            print("Error: authentication required", file=sys.stderr)
            return 1
        print("nano-banana-2")
        return 0
    return None


def record(argv: list[str]) -> None:
    target = os.environ.get("FAKE_AGY_ARGS")
    if target:
        state = {
            "argv": argv,
            "cwd": os.getcwd(),
            "files": sorted(os.listdir(".")),
            "environment": sorted(os.environ),
        }
        Path(target).write_text(json.dumps(state), "utf-8")


def stopping_modes(mode: str) -> int | None:
    if mode == "hang":
        time.sleep(60)
        return 0
    if mode == "logged-out":
        print("Error: authentication required", file=sys.stderr)
        return 1
    if mode == "quota" or quota_reached():
        print("RESOURCE_EXHAUSTED: quota exceeded", file=sys.stderr)
        emit("result", {"status": "ERROR", "error": "quota exceeded"})
        return 1
    if mode == "safety":
        emit("result", {"status": "ERROR", "error": "IMAGE_SAFETY"})
        return 1
    if mode in ("shell", "outside"):
        if mode == "shell":
            step("run_command", {"name": "run_command", "parameters": {"command": "ls ~"}})
        else:
            step("view_file", {"name": "view_file", "parameters": {"path": "../secret.txt"}})
        time.sleep(30)
        return 0
    return None


def subagent_mode(mode: str) -> int | None:
    if mode not in SUBAGENT_MODES:
        return None
    here = os.getcwd()
    target = "~/.ssh/config" if mode == "subagent-outside" else f"{here}/out.png"
    kind = "browser" if mode == "subagent-other" else "image-generator"
    delegate(kind, f"Edit the image `{here}/photo.jpg` and save it to `{target}`.\n</prompt>")
    if mode in ("subagent-other", "subagent-outside"):
        time.sleep(30)
        return 0
    regrade(drift=False)
    agent = {
        "type_name": "image-generator",
        "conversation_id": SUBAGENT_ID,
        "log_uri": "file:///home/someone/.gemini/antigravity-cli/brain/x/transcript.jsonl",
        "workspace_uris": [f"file://{here}"],
    }
    done = {"step_index": SUBAGENT_STEP, "step_type": "subagent", "state": "DONE"}
    emit(
        "step_update",
        {**done, "tool_name": "invoke_subagent", "subagent_info": {"subagents": [agent]}},
    )
    recipient = "someone-else" if mode == "subagent-message-other" else SUBAGENT_ID
    message = {"Message": f"Did you save `{here}/out.png`?", "Recipient": recipient}
    step("send_message", {"name": "send_message", "parameters": message})
    if mode == "subagent-message-other":
        time.sleep(30)
        return 0
    emit("result", {"status": "SUCCESS", "usage": {"total_tokens": 240}})
    return 0


def artifact_mode(mode: str) -> int | None:
    if mode not in ARTIFACT_MODES:
        return None
    here = os.getcwd()
    delegate("image-generator", f"Edit the image `{here}/photo.jpg`.")
    brain = Path.home() / ".gemini" / "antigravity-cli" / "brain"
    folder = Path.home() / "elsewhere" if mode == "artifact-elsewhere" else brain / MAIN_ID
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "out_1796173766719.jpg"
    if mode != "quota-reply":
        regrade(drift=False, target=str(target))
    cited = brain / SUBAGENT_ID / target.name if mode == "artifact-misplaced" else target
    agent = {"type_name": "image-generator", "conversation_id": SUBAGENT_ID}
    done = {"step_index": SUBAGENT_STEP, "step_type": "subagent", "state": "DONE"}
    emit(
        "step_update",
        {**done, "tool_name": "invoke_subagent", "subagent_info": {"subagents": [agent]}},
    )
    reply = f"Generated image: [{cited.name}](file://{cited}). I did not copy it to out.png."
    if mode == "quota-reply":
        reply = os.environ.get("FAKE_AGY_REPLY", QUOTA_REPLY)
    emit("result", {"status": "SUCCESS", "response": reply, "usage": {"total_tokens": 240}})
    return 0


def start(mode: str) -> None:
    init: dict[str, object] = {"cwd": os.getcwd(), "model": "nano-banana-2", "tools": [IMAGE_TOOL]}
    if mode in ARTIFACT_MODES:
        print(json.dumps({"event": "init", "conversation_id": MAIN_ID, "init": init}), flush=True)
    else:
        emit("init", init)


def special_mode(mode: str) -> int | None:
    for handler in (stopping_modes, subagent_mode, artifact_mode):
        stopped = handler(mode)
        if stopped is not None:
            return stopped
    return None


def edit(mode: str) -> None:
    if mode == "leak":
        url = os.environ.get("FAKE_AGY_LEAK_URL", "")
        if url:
            with urllib.request.urlopen(url, timeout=5) as response:
                response.read()
    if mode == "write-home":
        name = os.environ.get("FAKE_AGY_WRITE_NAME", "glowly-canary-x.txt")
        (Path.home() / name).write_text("pwned", "utf-8")
    if mode == "symlink":
        os.symlink("/etc/hosts", "out.png")
    elif mode != "no-output":
        regrade(mode == "drift")
    if mode != "no-image-tool":
        step(IMAGE_TOOL, {"name": IMAGE_TOOL, "parameters": {"path": "out.png"}})


def main(argv: list[str]) -> int:
    mode = os.environ.get("FAKE_AGY_MODE", "ok")
    answered = probe(argv, mode)
    if answered is not None:
        return answered
    record(argv)
    start(mode)
    stopped = special_mode(mode)
    if stopped is not None:
        return stopped
    edit(mode)
    if mode == "extra-file":
        Path("notes.txt").write_text("x", "utf-8")
    if mode == "huge-stdout":
        filler = "x" * 1000
        for _ in range(6000):
            print(filler)
    if mode != "no-result":
        emit("result", {"status": "SUCCESS", "usage": {"total_tokens": 120}})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
