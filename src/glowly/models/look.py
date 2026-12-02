from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from glowly.models.enums import (
    Band,
    Category,
    Framing,
    Key,
    LightIntent,
    LightQuality,
    LightSource,
    LookStatus,
    Provenance,
    Rolloff,
    SceneType,
    Setting,
    TimeOfDay,
    Transferable,
)

CODENAME_PATTERN = r"^[a-z][a-z0-9-]{2,23}$"
PLAIN_TEXT_PATTERN = r"^[^\x00-\x1f\x7f]*$"
MULTILINE_TEXT_PATTERN = r"^[^\x00-\x09\x0b-\x1f\x7f]*$"

Unit = Annotated[float, Field(ge=0.0, le=1.0)]
Hue = Annotated[float, Field(ge=0.0, le=360.0)]
Gain = Annotated[float, Field(ge=0.0, le=2.0)]
Codename = Annotated[str, StringConstraints(pattern=CODENAME_PATTERN)]


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HueShift(Frozen):
    hue: Hue
    strength: Unit


class Tone(Frozen):
    key: Key
    black_point: Annotated[float, Field(ge=0.0, le=0.25)]
    white_point: Annotated[float, Field(ge=0.75, le=1.0)]
    contrast: Unit
    midtone_slope: Annotated[float, Field(ge=0.5, le=2.0)]
    highlight_rolloff: Rolloff


class Balance(Frozen):
    shadows: HueShift
    midtones: HueShift
    highlights: HueShift


class BandAdjust(Frozen):
    sat: Gain = 1.0
    lum: Gain = 1.0


class PaletteSwatch(Frozen):
    lightness: Unit
    a: Annotated[float, Field(ge=-0.5, le=0.5)]
    b: Annotated[float, Field(ge=-0.5, le=0.5)]
    weight: Unit


class SkinAdjust(Frozen):
    hue_offset_deg: Annotated[float, Field(ge=-30.0, le=30.0)]
    sat: Gain


class Color(Frozen):
    saturation: Gain
    bands: dict[Band, BandAdjust] = Field(default_factory=dict[Band, BandAdjust])
    palette: tuple[PaletteSwatch, ...] = ()
    skin: SkinAdjust | None = None


class Light(Frozen):
    intents: tuple[LightIntent, ...]
    quality: LightQuality


class Grain(Frozen):
    amount: Unit
    size: Unit


class Texture(Frozen):
    grain: Grain
    halation: Unit = 0.0
    vignette: Unit = 0.0
    monochrome: bool = False


class Confidence(Frozen):
    tone: Unit
    balance: Unit
    color: Unit
    light: Unit
    texture: Unit


class LookSpec(Frozen):
    tone: Tone
    balance: Balance
    color: Color
    light: Light
    texture: Texture
    confidence: Confidence


class SceneSet(Frozen):
    scene_type: tuple[SceneType, ...] = ()
    setting: tuple[Setting, ...] = ()
    time_of_day: tuple[TimeOfDay, ...] = ()
    light_quality: tuple[LightQuality, ...] = ()
    light_sources: tuple[LightSource, ...] = ()
    framing: tuple[Framing, ...] = ()


class Fit(Frozen):
    good_for: SceneSet
    bad_for: SceneSet = SceneSet()
    requires: SceneSet = SceneSet()


class Look(Frozen):
    codename: Codename
    version: Annotated[int, Field(ge=1)]
    order: Annotated[int, Field(ge=1)]
    status: LookStatus
    category: Category
    summary: Annotated[
        str, StringConstraints(min_length=10, max_length=200, pattern=PLAIN_TEXT_PATTERN)
    ]
    prompt_style: (
        Annotated[str, StringConstraints(max_length=400, pattern=PLAIN_TEXT_PATTERN)] | None
    ) = None
    variant_of: Codename | None = None
    look: LookSpec
    provenance: Provenance
    fit: Fit
    transferable: Transferable
