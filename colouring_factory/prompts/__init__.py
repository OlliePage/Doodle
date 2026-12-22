"""What Doodle says to a drawing service.

styles.py     what kind of page it is and who will colour it
rules.py      how somebody or something has to look
scenes.py     a picture of an idea
changes.py    pictures made from one already drawn
portraits.py  one person or thing on its own, and character sheets
"""

from .changes import (
    build_colour_suggestion_prompt,
    build_paired_sheet_prompt,
    build_refinement_prompt,
    build_traced_page_prompt,
    build_traced_portrait_prompt,
)
from .portraits import (
    DEFAULT_PORTRAIT_EXPRESSION,
    PORTRAIT_EXPRESSIONS,
    build_angle_sheet_prompt,
    build_caricature_prompt,
    build_character_portrait_prompt,
    build_expression_sheet_prompt,
)
from .scenes import build_character_scene_prompt, build_colouring_prompt
from .styles import DEFAULT_STYLE, DETAIL_LEVELS, PENCIL_STYLE, STYLE_PRESETS

__all__ = [
    "DEFAULT_PORTRAIT_EXPRESSION",
    "DEFAULT_STYLE",
    "DETAIL_LEVELS",
    "PENCIL_STYLE",
    "PORTRAIT_EXPRESSIONS",
    "STYLE_PRESETS",
    "build_angle_sheet_prompt",
    "build_caricature_prompt",
    "build_character_portrait_prompt",
    "build_character_scene_prompt",
    "build_colour_suggestion_prompt",
    "build_colouring_prompt",
    "build_expression_sheet_prompt",
    "build_paired_sheet_prompt",
    "build_refinement_prompt",
    "build_traced_page_prompt",
    "build_traced_portrait_prompt",
]
