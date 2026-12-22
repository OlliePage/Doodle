"""The homepage's choice of drawing style, each with an example."""

from __future__ import annotations

import streamlit as st

from colouring_factory.demo import assets_directory
from colouring_factory.prompts import PENCIL_STYLE
from colouring_factory.storage import QUICK_STYLE_CHOICES
from interface.artwork import slug

# Not a STYLE_PRESETS entry and never written to settings.json. It is a mode
# with a session-scoped prerequisite — the dropped picture — dressed as a
# style, so keeping it out of the persisted list is what stops the app booting
# tomorrow into a caricature with nothing to caricature.
CARICATURE_STYLE = "A caricature"


# What each style gives you, in one line, and an example Doodle drew itself at
# that setting, so a parent is looking at the real answer.
_STYLES = {
    "A scene": ("style_a_scene.png", "The subject doing something, somewhere."),
    "Just the things": (
        "style_just_the_things.png",
        "One to three big objects, nothing behind them.",
    ),
    PENCIL_STYLE: (
        "style_lifelike_pencil.png",
        "Fully shaded and true to life. One to keep, not to colour.",
    ),
    CARICATURE_STYLE: (
        "style_a_caricature.png",
        "Your picture drawn the way a seaside artist would.",
    ),
}


@st.cache_data(show_spinner=False)
def _style_example(filename: str) -> bytes:
    return (assets_directory() / filename).read_bytes()


def render_style_picker(current: str, *, caricature: bool) -> str:
    """One row per style: an example drawing, its name, and what it gives you.

    `caricature` is the only style that cannot be chosen ahead of time, because
    it needs a picture to work from. It is offered only while one is attached
    and is never written to the settings file — a style saved to disk would
    bring the app back tomorrow set to caricature with nothing to caricature.
    """

    offered = [*QUICK_STYLE_CHOICES, *([CARICATURE_STYLE] if caricature else [])]
    picked_now = st.session_state.get("home_style")
    chosen = picked_now if picked_now in offered else current

    st.caption("Drawing style")
    for name in offered:
        example, blurb = _STYLES[name]
        picture_col, words_col = st.columns([1, 3], vertical_alignment="center")
        with picture_col:
            st.image(_style_example(example), width=76)
        with words_col:
            picked = name == chosen
            if st.button(
                name,
                key=f"home_style_pick_{slug(name)}",
                type="primary" if picked else "tertiary",
                width="stretch",
                disabled=picked,
            ):
                st.session_state.home_style = name
                st.rerun()
            st.caption(blurb)
    return chosen
