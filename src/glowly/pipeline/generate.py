from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from glowly.models.look import Look
from glowly.prompts.compose import Prompts, compose_prompt, render_task
from glowly.prompts.models import Degree, PromptOptions
from glowly.providers.antigravity_cli import run_edit
from glowly.providers.base import ProviderStatus

TASK_NAME = "task.txt"
USED_ALREADY = "the stored model output was already used"


@dataclass(frozen=True)
class GenerationRequest:
    send_copy: Path
    degree: Degree
    correction: str | None
    reframe: bool
    attempt: int


@dataclass(frozen=True)
class GenerationResult:
    status: ProviderStatus
    image: Path | None
    message: str


class Generator(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResult: ...


@dataclass
class StoredOutput:
    path: Path
    calls: int = field(default=0)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.calls += 1
        if self.calls > 1:
            return GenerationResult(ProviderStatus.NO_OUTPUT, None, USED_ALREADY)
        return GenerationResult(ProviderStatus.OK, self.path, "")


@dataclass(frozen=True)
class AgyGenerator:
    agy: Path
    prompts: Prompts
    look: Look
    workdir: Path
    timeout: int

    def task_text(self, request: GenerationRequest) -> str:
        options = PromptOptions(
            degree=request.degree, reframe=request.reframe, correction=request.correction
        )
        prompt = compose_prompt(self.prompts, self.look, options)
        return render_task(self.prompts.task, prompt, options.aspect_hint)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        folder = self.workdir / f"attempt-{request.attempt}"
        folder.mkdir(parents=True, exist_ok=True)
        text = self.task_text(request)
        (folder / TASK_NAME).write_text(text + "\n", encoding="utf-8")
        result = run_edit(self.agy, request.send_copy, text, folder, self.timeout)
        return GenerationResult(result.status, result.image, result.message)
