from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from glowly.models.enums import Framing, LightQuality, LightSource, SceneType, Setting, TimeOfDay
from glowly.models.look import PLAIN_TEXT_PATTERN, Frozen


class Consent(StrEnum):
    WRITTEN = "written"
    NOT_APPLICABLE = "not_applicable"


class Labels(Frozen):
    scene_type: SceneType
    setting: Setting
    time_of_day: TimeOfDay
    light_quality: LightQuality
    light_sources: tuple[LightSource, ...] = ()
    framing: Framing
    people: Annotated[int, Field(ge=0, le=20)]
    consent: Consent
    notes: Annotated[str, StringConstraints(max_length=200, pattern=PLAIN_TEXT_PATTERN)] = ""

    @model_validator(mode="after")
    def _needs_consent(self) -> Self:
        if self.people > 0 and self.consent is not Consent.WRITTEN:
            raise ValueError("people > 0 needs consent: written")
        return self
