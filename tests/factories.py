from typing import cast


def look_data(codename: str = "alpha", order: int = 1, **changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "codename": codename,
        "version": 1,
        "order": order,
        "status": "core",
        "category": "travel",
        "summary": "Warm sun with soft shadows and natural skin.",
        "prompt_style": "warm soft sunlight with gentle shadows and natural skin tones",
        "look": {
            "tone": {
                "key": "mid",
                "black_point": 0.02,
                "white_point": 0.96,
                "contrast": 0.6,
                "midtone_slope": 1.0,
                "highlight_rolloff": "soft",
            },
            "balance": {
                "shadows": {"hue": 200.0, "strength": 0.03},
                "midtones": {"hue": 60.0, "strength": 0.02},
                "highlights": {"hue": 65.0, "strength": 0.06},
            },
            "color": {"saturation": 1.0, "bands": {"green": {"sat": 0.9, "lum": 1.0}}},
            "light": {"intents": ["golden_hour_warmth"], "quality": "soft"},
            "texture": {"grain": {"amount": 0.1, "size": 0.2}},
            "confidence": {
                "tone": 0.4,
                "balance": 0.4,
                "color": 0.4,
                "light": 0.4,
                "texture": 0.4,
            },
        },
        "provenance": "estimated",
        "fit": {"good_for": {"scene_type": ["beach"]}},
        "transferable": "full",
    }
    data.update(changes)
    return data


def set_path(data: dict[str, object], dotted: str, value: object) -> dict[str, object]:
    *parents, last = dotted.split(".")
    node = data
    for key in parents:
        child = node[key]
        if not isinstance(child, dict):
            raise TypeError(f"{key} is not a mapping")
        node = cast(dict[str, object], child)
    node[last] = value
    return data
