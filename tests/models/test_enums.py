from glowly.models.enums import Band, Category, LightIntent, SceneType


def test_light_intents_are_the_closed_vocabulary() -> None:
    assert len(LightIntent) == 18
    assert LightIntent("golden_hour_warmth") is LightIntent.GOLDEN_HOUR_WARMTH


def test_bands_follow_the_eight_hsl_bands() -> None:
    assert [band.value for band in Band] == [
        "red",
        "orange",
        "yellow",
        "green",
        "aqua",
        "blue",
        "purple",
        "magenta",
    ]


def test_categories_and_scenes_match_the_brief() -> None:
    assert {category.value for category in Category} == {
        "travel",
        "street",
        "portrait",
        "fashion",
        "lifestyle",
        "film",
        "trend",
    }
    assert len(SceneType) == 16
