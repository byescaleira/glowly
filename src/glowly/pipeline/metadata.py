from dataclasses import dataclass
from xml.sax.saxutils import escape

from PIL import Image

from glowly.models.enums import Mode

GLOWLY_NS = "https://github.com/byescaleira/glowly/xmp/1.0/"
IPTC_NS = "http://iptc.org/std/Iptc4xmpExt/2008-02-29/"
AI_EDITED = "http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia"
ORIENTATION = 0x0112
SOFTWARE = 0x0131
AI_MODES = frozenset({Mode.FAITHFUL, Mode.LUT})
QUOTES = {'"': "&quot;"}


@dataclass(frozen=True)
class Versions:
    glowly: str
    data: str


def glowly_xmp(look: str, mode: Mode, intensity: float, versions: Versions) -> bytes:
    fields = {
        "Look": look,
        "Mode": mode.value,
        "Intensity": f"{intensity:.2f}",
        "Version": versions.glowly,
        "DataVersion": versions.data,
    }
    attributes = " ".join(
        f'glowly:{name}="{escape(value, QUOTES)}"' for name, value in fields.items()
    )
    source = ""
    if mode in AI_MODES:
        source = f' Iptc4xmpExt:DigitalSourceType="{AI_EDITED}"'
    packet = (
        '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        f'<rdf:Description rdf:about="" xmlns:glowly="{GLOWLY_NS}" '
        f'xmlns:Iptc4xmpExt="{IPTC_NS}" {attributes}{source}/>'
        "</rdf:RDF></x:xmpmeta>"
        '<?xpacket end="w"?>'
    )
    return packet.encode("utf-8")


def software(look: str, mode: Mode, intensity: float, versions: Versions) -> str:
    return (
        f"Glowly {versions.glowly} (look {look}, mode {mode.value}, "
        f"intensity {intensity:.2f}, data {versions.data})"
    )


def upright_exif(exif: bytes | None, tool: str) -> bytes:
    parsed = Image.Exif()
    if exif:
        try:
            parsed.load(exif)
        except (OSError, ValueError, SyntaxError):
            parsed = Image.Exif()
    parsed[ORIENTATION] = 1
    parsed[SOFTWARE] = tool
    return parsed.tobytes()
