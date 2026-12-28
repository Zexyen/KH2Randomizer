from pathlib import Path
from typing import NamedTuple

from Module.resources import resource_path

BackgroundPrimary = "#1b1e22"
BackgroundDark = "#0b0c0f"
FieldBackground = "#00000a"

KhDarkRed = "#3c0000"
KhMediumRed = "#4d0d0e"
KhLightRed = "#ff8080"

KhDarkYellow = "#503c00"
KhMediumYellow = "#685901"
KhLightYellow = "#fff34b"

KhDarkGreen = "#003214"
KhMediumGreen = "#04641b"
KhLightGreen = "#31f626"

KhDarkBlue = "#001e3c"
KhMediumBlue = "#032169"
KhLightBlue = "#63c6f5"

KhDarkPurple = "#281e3c"
KhMediumPurple = "#422169"
KhLightPurple = "#c663f5"

LinkColor = KhLightBlue
SelectionColor = "#00178f"
SelectionBorderColor = KhLightBlue


class Hue(NamedTuple):
    """The colors used by one section. Every row, header and background in a section shares a single hue."""
    background: str
    row: str
    selected: str
    text: str


RED = Hue("#1f0606", KhDarkRed, "#8d0f12", KhLightRed)
YELLOW = Hue("#221b06", "#3b2e06", "#927d02", KhLightYellow)
GREEN = Hue("#041a0c", KhDarkGreen, "#078a27", KhLightGreen)
BLUE = Hue("#06121f", KhDarkBlue, "#0a3aa8", KhLightBlue)
PURPLE = Hue("#150f20", KhDarkPurple, "#5f3197", KhLightPurple)
NEUTRAL = Hue(BackgroundPrimary, "#2b3036", "#4a525b", "#ffffff")
HUES = [RED, YELLOW, GREEN, BLUE, PURPLE]


def stylesheet() -> str:
    """The application stylesheet, shared by the seed generator and the updater."""
    def icon(name: str) -> str:
        return Path(resource_path(f"static/icons/misc/{name}.png")).as_posix()

    with open(resource_path("UI/stylesheet.css"), encoding="utf-8") as file:
        return file.read() % {
            "background-primary": BackgroundPrimary,
            "background-dark": BackgroundDark,
            "field-background": FieldBackground,
            "selection-color": SelectionColor,
            "selection-border-color": SelectionBorderColor,
            "ability-on": icon("ability-on"),
            "down-arrow": icon("arrow-down"),
            "plus": icon("plus"),
            "minus": icon("minus"),
        }
