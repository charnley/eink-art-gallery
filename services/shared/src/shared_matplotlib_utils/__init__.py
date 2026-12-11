"""Panel pictures drawn with matplotlib.

get_basic_text, get_basic_404, and get_basic_wifi are the pictures.
FONT, FONT_MONO, OUTLINE, and BBOX are the shared text style.
"""

from .canvas import BBOX, FONT, FONT_MONO, OUTLINE
from .panels import generate_wifi_qrcode, get_basic_404, get_basic_text, get_basic_wifi

__all__ = [
    "BBOX",
    "FONT",
    "FONT_MONO",
    "OUTLINE",
    "generate_wifi_qrcode",
    "get_basic_404",
    "get_basic_text",
    "get_basic_wifi",
]
