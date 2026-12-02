import hashlib
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from glowly.catalog.rules import Rules
from glowly.look.render import global_grade, render_look
from glowly.look.texture import grain_sigma
from glowly.models.enums import Mode
from glowly.models.look import Look
from glowly.pipeline.generate import GenerationRequest, Generator
from glowly.pipeline.qc import (
    REGION_FAILURES,
    Checkers,
    FaceFinder,
    Failure,
    FinalCheck,
    FinalContext,
    ModelCheck,
    ModelReference,
    analysis_view,
    check_final,
    check_model_output,
)
from glowly.pipeline.retry import AttemptRecord, Decision, DecisionKind, decide
from glowly.pipeline.transfer import (
    fit_global,
    model_size_original,
    transfer_faithful,
    transfer_lut,
)
from glowly.prompts.compose import correction_text
from glowly.prompts.models import Degree, EditPrompt
from glowly.providers.base import ProviderStatus
from glowly.vision.bilateral_grid import IllConditioned
from glowly.vision.cdl import Cdl, fit_cdl
from glowly.vision.image import OUTPUT_MAX_PIXELS, ImageError, load_image, make_send_copy
from glowly.vision.lut import Lut3D
from glowly.vision.oklab import linear_p3_to_oklab, linear_p3_to_srgb, oklab_to_linear_p3
from glowly.vision.scopes import measure_scopes
from glowly.vision.segmentation import Regions, RegionSegmenter
from glowly.vision.working import Original, from_encoded, read_original, to_encoded

Float = NDArray[np.float32]
Mask = NDArray[np.bool_]

SEND_LONG_SIDE = 2048
SCOPE_SAMPLES = 1024
HALF = 0.5
SAMPLE_STEP = 7
VISION_MISSING = "vision models missing; run glowly lab setup"
NO_GENERATOR = "faithful and lut need a model output"
SKIPPED_HINT = "face and region checks skipped; run glowly lab setup"
ILL_CONDITIONED = "grid ill-conditioned; used the global LUT"
CHAINS = {
    Mode.FAITHFUL: (Mode.FAITHFUL, Mode.LUT, Mode.PARAMETRIC),
    Mode.LUT: (Mode.LUT, Mode.PARAMETRIC),
    Mode.PARAMETRIC: (Mode.PARAMETRIC,),
}


class EditError(Exception):
    pass


@dataclass(frozen=True)
class EditRequest:
    photo: Path
    look: Look
    mode: Mode
    intensity: float
    max_attempts: int


@dataclass(frozen=True)
class Services:
    rules: Rules
    edit_prompt: EditPrompt | None
    generator: Generator | None
    detector: FaceFinder | None
    segmenter: RegionSegmenter | None
    workdir: Path


@dataclass(frozen=True)
class EditOutcome:
    request: EditRequest
    original: Original
    delivered: Mode | None
    final: Float | None
    attempts: tuple[AttemptRecord, ...]
    final_check: FinalCheck | None
    fallback_reason: str | None
    warnings: tuple[str, ...]
    lut: Lut3D
    cdl: Cdl
    model_output: Path | None


@dataclass
class _OnceSegmenter:
    inner: RegionSegmenter
    key: tuple[tuple[int, ...], bytes] | None = None
    regions: Regions | None = None

    def segment(self, image_srgb: Float) -> Regions:
        sample = np.ascontiguousarray(image_srgb[::SAMPLE_STEP, ::SAMPLE_STEP]).tobytes()
        key = (image_srgb.shape, hashlib.sha256(sample).digest())
        if self.regions is None or key != self.key:
            self.key, self.regions = key, self.inner.segment(image_srgb)
        return self.regions


@dataclass(frozen=True)
class _Generated:
    attempts: tuple[AttemptRecord, ...]
    aligned: dict[int, Float]
    decision: Decision


def bake_global(
    original: Original, look: Look, intensity: float, rules: Rules
) -> tuple[Lut3D, Cdl]:
    engine = rules.engine
    size = engine.lut.size
    steps = np.linspace(0.0, 1.0, size, dtype=np.float32)
    blue, green, red = np.meshgrid(steps, steps, steps, indexing="ij")
    lattice = np.stack([red, green, blue], axis=-1).reshape(size * size, size, 3)
    step = max(1, max(original.linear_p3.shape[:2]) // SCOPE_SAMPLES)
    sample = linear_p3_to_oklab(original.linear_p3[::step, ::step])
    scopes = measure_scopes(sample, engine.balance)
    lab = linear_p3_to_oklab(from_encoded(lattice, original.source))
    graded = global_grade(lab, look.look, intensity, engine, scopes)
    encoded, _ = to_encoded(oklab_to_linear_p3(graded), original.source)
    table = encoded.reshape(size, size, size, 3).astype(np.float32)
    everywhere = np.ones(lattice.shape[:2], dtype=np.bool_)
    cdl = fit_cdl(lattice, encoded, everywhere, engine.lut)
    return Lut3D(size, table), cdl


def _skin(original: Original, segmenter: RegionSegmenter | None, rules: Rules) -> Mask | None:
    if segmenter is None:
        return None
    view = analysis_view(original.linear_p3, rules.qc.final.analysis_long_side)
    skin = segmenter.segment(view).skin
    height, width = original.linear_p3.shape[:2]
    resized = cv2.resize(skin.astype(np.float32), (width, height), interpolation=cv2.INTER_LINEAR)
    return np.asarray(resized > HALF)


def _checkers(services: Services) -> Checkers:
    return Checkers(services.detector, services.segmenter)


def _once(services: Services) -> Services:
    if services.segmenter is None or isinstance(services.segmenter, _OnceSegmenter):
        return services
    return replace(services, segmenter=_OnceSegmenter(services.segmenter))


def _parametric(
    original: Original, request: EditRequest, services: Services
) -> tuple[Float | None, FinalCheck]:
    rules = services.rules
    skin = _skin(original, services.segmenter, rules)
    rendered = render_look(original.linear_p3, request.look, request.intensity, rules.engine, skin)
    long_side = max(original.linear_p3.shape[:2])
    sigma = grain_sigma(request.look.look.texture, long_side, rules.engine.texture)
    context = FinalContext(
        rules.qc.final,
        rules.engine.color.skin_line_deg,
        sigma,
        _checkers(services),
        skin_feather=rules.engine.color.skin_feather,
    )
    check, corrected = check_final(original.linear_p3, rendered.final, context)
    return (corrected if check.structure_ok else None), check


def _correction(prompt: EditPrompt | None, failures: tuple[Failure, ...]) -> str | None:
    if prompt is None:
        return None
    regions = [region for region, failure in REGION_FAILURES.items() if failure in failures]
    return correction_text(prompt, regions, Failure.OBJECTS in failures)


@dataclass(frozen=True)
class _Try:
    status: ProviderStatus
    image: Path | None
    message: str
    check: ModelCheck | None = None
    aligned: Float | None = None


def _attempt(original: Original, request: GenerationRequest, services: Services) -> _Try:
    generator, detector, segmenter = services.generator, services.detector, services.segmenter
    if generator is None or detector is None or segmenter is None:
        raise EditError(VISION_MISSING)
    result = generator.generate(request)
    if result.status is not ProviderStatus.OK or result.image is None:
        return _Try(result.status, result.image, result.message)
    try:
        model = load_image(result.image, OUTPUT_MAX_PIXELS)
    except ImageError as error:
        return _Try(ProviderStatus.ERROR, result.image, str(error))
    height, width = model.shape[:2]
    small = linear_p3_to_srgb(model_size_original(original, (width, height)))
    check, aligned = check_model_output(small, model, detector, segmenter, services.rules.qc.model)
    return _Try(ProviderStatus.OK, result.image, result.message, check, aligned)


def _generate(original: Original, request: EditRequest, services: Services) -> _Generated:
    send = make_send_copy(request.photo, SEND_LONG_SIDE, services.workdir / "send")
    attempts: list[AttemptRecord] = []
    aligned: dict[int, Float] = {}
    number, calls = 1, 0
    degree, reframe, correction = Degree.MODERATE, False, None
    while True:
        calls += 1
        ask = GenerationRequest(send.path, degree, correction, reframe, number)
        outcome = _attempt(original, ask, services)
        if outcome.aligned is not None:
            aligned[number] = outcome.aligned
        record = AttemptRecord(
            number,
            outcome.status,
            outcome.check,
            degree,
            correction,
            reframe,
            calls,
            outcome.image,
            outcome.message,
        )
        if attempts and attempts[-1].number == number:
            attempts[-1] = record
        else:
            attempts.append(record)
        decision = decide(attempts, request.max_attempts, services.rules.retry, request.mode)
        if decision.kind is DecisionKind.REPEAT:
            continue
        if decision.kind is not DecisionKind.RETRY:
            return _Generated(tuple(attempts), aligned, decision)
        number, calls = number + 1, 0
        degree, reframe = decision.degree, decision.reframe
        correction = _correction(services.edit_prompt, decision.failures)


def _model_context(services: Services, aligned: Float, valid: Mask) -> FinalContext:
    rules = services.rules
    reference = ModelReference(
        aligned, valid, rules.qc.model.coarse_long_side, rules.qc.model.coarse_blur
    )
    return FinalContext(
        rules.qc.final,
        rules.engine.color.skin_line_deg,
        0.0,
        _checkers(services),
        reference,
        rules.engine.color.skin_feather,
    )


def _empty(original: Original, request: EditRequest, services: Services) -> tuple[Lut3D, Cdl]:
    return bake_global(original, request.look, request.intensity, services.rules)


def _deliver_parametric(
    original: Original,
    request: EditRequest,
    services: Services,
    generated: _Generated,
    warnings: list[str],
) -> EditOutcome:
    decision = generated.decision
    fallback = decision.reason if decision.kind is DecisionKind.FALLBACK else None
    final, check = _parametric(original, request, services)
    lut, cdl = _empty(original, request, services)
    return EditOutcome(
        request,
        original,
        Mode.PARAMETRIC if final is not None else None,
        final,
        generated.attempts,
        check,
        fallback,
        tuple(warnings) + check.warnings,
        lut,
        cdl,
        None,
    )


def edit_photo(request: EditRequest, services: Services) -> EditOutcome:
    services = _once(services)
    original = read_original(request.photo)
    warnings: list[str] = []
    if services.detector is None or services.segmenter is None:
        if request.mode is not Mode.PARAMETRIC:
            raise EditError(VISION_MISSING)
        warnings.append(SKIPPED_HINT)
    if request.mode is Mode.PARAMETRIC:
        final, check = _parametric(original, request, services)
        lut, cdl = _empty(original, request, services)
        return EditOutcome(
            request,
            original,
            Mode.PARAMETRIC if final is not None else None,
            final,
            (),
            check,
            None,
            tuple(warnings) + check.warnings,
            lut,
            cdl,
            None,
        )
    if services.generator is None:
        raise EditError(NO_GENERATOR)
    generated = _generate(original, request, services)
    decision = generated.decision
    fallback = decision.reason if decision.kind is DecisionKind.FALLBACK else None
    if fallback:
        warnings.append(fallback)
    chain = CHAINS[decision.mode or Mode.PARAMETRIC]
    chosen = next((item for item in generated.attempts if item.number == decision.attempt), None)
    for mode in chain:
        if mode is Mode.PARAMETRIC or chosen is None or chosen.check is None:
            break
        aligned = generated.aligned[chosen.number]
        valid = chosen.check.valid
        if mode is Mode.FAITHFUL:
            try:
                result = transfer_faithful(
                    original, aligned, chosen.check, request.intensity, services.rules.engine
                )
            except IllConditioned:
                warnings.append(ILL_CONDITIONED)
                continue
            lut, cdl = fit_global(original, aligned, valid, services.rules.engine)
        else:
            transfer = transfer_lut(
                original, aligned, valid, request.intensity, services.rules.engine
            )
            result, lut, cdl = transfer.final, transfer.lut, transfer.cdl
        check, corrected = check_final(
            original.linear_p3, result, _model_context(services, aligned, valid)
        )
        if check.structure_ok:
            return EditOutcome(
                request,
                original,
                mode,
                corrected,
                generated.attempts,
                check,
                fallback,
                tuple(warnings) + check.warnings,
                lut,
                cdl,
                chosen.image,
            )
        warnings.append(f"{mode.value} failed the identity check")
    return _deliver_parametric(original, request, services, generated, warnings)
