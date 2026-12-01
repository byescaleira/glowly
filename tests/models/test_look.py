import pytest
from pydantic import ValidationError

from glowly.models.enums import Band, LookStatus
from glowly.models.look import Look
from tests.factories import look_data


def test_valid_look_loads() -> None:
    look = Look.model_validate(look_data())
    assert look.status is LookStatus.CORE
    assert look.look.color.bands[Band.GREEN].sat == 0.9
    assert look.variant_of is None


def test_contrast_out_of_range_is_rejected() -> None:
    data = look_data()
    data["look"]["tone"]["contrast"] = 1.4
    with pytest.raises(ValidationError):
        Look.model_validate(data)


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Look.model_validate(look_data(inspired_by="someone"))


@pytest.mark.parametrize("codename", ["Neon_Night", "ab", "9lives", "a" * 25])
def test_codename_outside_the_pattern_is_rejected(codename: str) -> None:
    with pytest.raises(ValidationError):
        Look.model_validate(look_data(codename=codename))


def test_look_is_frozen() -> None:
    look = Look.model_validate(look_data())
    with pytest.raises(ValidationError):
        look.codename = "other"
