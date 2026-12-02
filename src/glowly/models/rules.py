from typing import Annotated, Self

from pydantic import Field, model_validator

from glowly.models.enums import Band, Mode, Rolloff
from glowly.models.look import Frozen, Hue, Unit

Positive = Annotated[float, Field(gt=0.0)]
Share = Annotated[float, Field(gt=0.0, le=1.0)]


class ToneRules(Frozen):
    max_shift: Share
    min_gap: Annotated[float, Field(gt=0.0, le=0.1)]
    knee: dict[Rolloff, Share]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if set(self.knee) != set(Rolloff):
            raise ValueError("knee must define hard, soft and very_soft")
        return self


class BalanceRules(Frozen):
    shadows_below: Unit
    highlights_above: Unit
    ramp: Share
    max_strength: Share

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.shadows_below >= self.highlights_above:
            raise ValueError("shadows_below must be lower than highlights_above")
        return self


class ColorRules(Frozen):
    band_hues: dict[Band, Hue]
    band_half_width: Annotated[float, Field(gt=0.0, le=90.0)]
    band_chroma: Share
    max_chroma_gain: Annotated[float, Field(ge=1.0, le=4.0)]
    skin_line_deg: Hue
    skin_feather: Share

    @model_validator(mode="after")
    def _check(self) -> Self:
        if set(self.band_hues) != set(Band):
            raise ValueError("band_hues must define the 8 bands")
        return self


class TextureRules(Frozen):
    vignette_depth: Share
    vignette_start: Unit
    halation_threshold: Unit
    halation_radius: Share
    halation_hue: Hue
    halation_chroma: Share
    grain_sigma: Share
    grain_blur_base: Positive
    grain_blur_size: Positive
    grain_reference: Annotated[int, Field(ge=100, le=10000)]
    grain_shadow_level: Unit
    grain_shadow_factor: Unit


class TransferRules(Frozen):
    cells: Annotated[int, Field(ge=2, le=64)]
    bins: Annotated[int, Field(ge=2, le=32)]
    regularization: Positive
    smoothing: Positive
    coefficient_blur: Annotated[float, Field(ge=0.0, le=4.0)]
    model_intensity: Share
    max_gain: Annotated[float, Field(ge=1.0, le=4.0)]
    band_rows: Annotated[int, Field(ge=16, le=8192)]
    guard_feather: Share


class LutRules(Frozen):
    size: Annotated[int, Field(ge=2, le=65)]
    laplacian_weight: Unit
    laplacian_iterations: Annotated[int, Field(ge=0, le=200)]
    cdl_power_min: Positive
    cdl_power_max: Positive
    cdl_power_step: Positive

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.cdl_power_min >= self.cdl_power_max:
            raise ValueError("cdl_power_min must be lower than cdl_power_max")
        return self


class EngineRules(Frozen):
    tone: ToneRules
    balance: BalanceRules
    color: ColorRules
    texture: TextureRules
    transfer: TransferRules
    lut: LutRules


class FrameThresholds(Frozen):
    max_translation_pct: Positive
    min_scale: Positive
    max_scale: Positive
    max_rotation_deg: Positive

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.min_scale >= self.max_scale:
            raise ValueError("min_scale must be lower than max_scale")
        return self


class RegionThresholds(Frozen):
    min_iou: Unit
    min_ssim: Unit | None = None
    max_delta_e_extra: Positive | None = None


class ModelThresholds(Frozen):
    coarse_long_side: Annotated[int, Field(ge=64, le=2048)]
    coarse_floor: Share
    coarse_blur: Annotated[float, Field(ge=0.0, le=8.0)]
    frame: FrameThresholds
    face_nme: Positive
    face_blendshape: Positive
    face_ssim: Unit
    face_dilate: Unit
    hair: RegionThresholds
    clothes: RegionThresholds
    body: RegionThresholds
    composition_ssim: Unit
    blob_ssim: Unit
    blob_area: Share
    min_valid_share: Share


class FinalThresholds(Frozen):
    analysis_long_side: Annotated[int, Field(ge=256, le=8192)]
    composition_ssim: Unit
    structure_floor: Share
    blob_correlation: Unit
    blob_area: Share
    region_blob_share: Share
    face_nme: Positive
    face_blendshape: Positive
    look_delta_e: Positive
    skin_tolerance_deg: Annotated[float, Field(gt=0.0, le=90.0)]
    clipped_level: Unit
    max_new_clipped: Share
    rolloff_step: Share
    knee_start: Share
    knee_min: Share
    knee_long_side: Annotated[int, Field(ge=64, le=4096)]
    min_grain_sigma: Annotated[float, Field(ge=0.0, le=4.0)]


class QcRules(Frozen):
    model: ModelThresholds
    final: FinalThresholds


class RetryRules(Frozen):
    max_attempts: Annotated[int, Field(ge=1, le=3)]
    repeat_on_error: Annotated[int, Field(ge=0, le=2)]
    degree_steps_down: Annotated[int, Field(ge=0, le=2)]
    fallback: tuple[Mode, ...]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.fallback or self.fallback[-1] is not Mode.PARAMETRIC:
            raise ValueError("fallback must end with parametric")
        if Mode.FAITHFUL in self.fallback or len(set(self.fallback)) != len(self.fallback):
            raise ValueError("fallback lists lut and parametric at most once each")
        return self
