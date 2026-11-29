from enum import Enum

class ThemeName(Enum):
    LIGHT           = "light"
    DARK            = "dark"


class FontFamily(Enum):
    SANS_SERIF      = "Sans Serif"
    DEJAVU_SANS     = "DejaVu Sans"
    LIBERATION_SANS = "Liberation Sans"


class AxisScale(Enum):
    LINEAR = "linear"
    LOG = "log"


class FigureFormat(Enum):
    PNG = "png"
    PDF = "pdf"
    SVG = "svg"


class DataDelimiter(Enum):
    TAB = "\t"
    COMMA = ","
    SEMICOLON = ";"


class LogLevel(Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
