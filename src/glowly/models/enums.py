from enum import StrEnum


class LookStatus(StrEnum):
    CORE = "core"
    BETA = "beta"


class Category(StrEnum):
    TRAVEL = "travel"
    STREET = "street"
    PORTRAIT = "portrait"
    FASHION = "fashion"
    LIFESTYLE = "lifestyle"
    FILM = "film"
    TREND = "trend"


class Provenance(StrEnum):
    ESTIMATED = "estimated"
    RECIPE = "recipe"
    MEASURED = "measured"


class Transferable(StrEnum):
    FULL = "full"
    PARTIAL = "partial"
    LOW = "low"


class Key(StrEnum):
    LOW = "low"
    MID = "mid"
    HIGH = "high"


class Rolloff(StrEnum):
    HARD = "hard"
    SOFT = "soft"
    VERY_SOFT = "very_soft"


class Band(StrEnum):
    RED = "red"
    ORANGE = "orange"
    YELLOW = "yellow"
    GREEN = "green"
    AQUA = "aqua"
    BLUE = "blue"
    PURPLE = "purple"
    MAGENTA = "magenta"


class LightIntent(StrEnum):
    WARM_LOW_KEY = "warm_low_key"
    COOL_AMBIENT = "cool_ambient"
    LIFT_SHADOWS = "lift_shadows"
    DEEPEN_SHADOWS = "deepen_shadows"
    SOFT_HIGHLIGHT_ROLLOFF = "soft_highlight_rolloff"
    HIGHLIGHT_HAZE = "highlight_haze"
    BACKLIGHT_RIM = "backlight_rim"
    HARD_SUN = "hard_sun"
    OVERCAST_SOFT = "overcast_soft"
    WINDOW_SOFT = "window_soft"
    GOLDEN_HOUR_WARMTH = "golden_hour_warmth"
    BLUE_HOUR_COOL = "blue_hour_cool"
    NEON_PRACTICALS = "neon_practicals"
    TUNGSTEN_PRACTICALS = "tungsten_practicals"
    FLASH_ON_CAMERA = "flash_on_camera"
    HIGH_KEY = "high_key"
    LOW_KEY = "low_key"
    VIGNETTE_FALLOFF = "vignette_falloff"


class LightQuality(StrEnum):
    HARD = "hard"
    SOFT = "soft"
    MIXED = "mixed"


class LightSource(StrEnum):
    SUN = "sun"
    OVERCAST = "overcast"
    WINDOW = "window"
    TUNGSTEN = "tungsten"
    LED = "led"
    NEON = "neon"
    FLASH = "flash"
    MIXED = "mixed"


class SceneType(StrEnum):
    BEACH = "beach"
    COASTAL_TOWN = "coastal_town"
    STREET_DAY = "street_day"
    STREET_NIGHT = "street_night"
    URBAN_NEON = "urban_neon"
    INTERIOR_NATURAL = "interior_natural"
    INTERIOR_ARTIFICIAL = "interior_artificial"
    STUDIO = "studio"
    NATURE = "nature"
    MOUNTAIN = "mountain"
    SNOW = "snow"
    DESERT = "desert"
    POOL = "pool"
    RESTAURANT = "restaurant"
    EVENT = "event"
    OTHER = "other"


class Setting(StrEnum):
    INDOOR = "indoor"
    OUTDOOR = "outdoor"
    MIXED = "mixed"


class TimeOfDay(StrEnum):
    SUNRISE = "sunrise"
    MORNING = "morning"
    MIDDAY = "midday"
    AFTERNOON = "afternoon"
    GOLDEN_HOUR = "golden_hour"
    BLUE_HOUR = "blue_hour"
    NIGHT = "night"
    UNKNOWN = "unknown"


class Framing(StrEnum):
    CLOSEUP = "closeup"
    MEDIUM = "medium"
    FULL_BODY = "full_body"
    ENVIRONMENTAL = "environmental"
    GROUP = "group"


class Mode(StrEnum):
    PARAMETRIC = "parametric"
    FAITHFUL = "faithful"
    LUT = "lut"


class Region(StrEnum):
    FACE = "face"
    HAIR = "hair"
    CLOTHES = "clothes"
    BODY = "body"
