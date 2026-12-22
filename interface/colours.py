"""Colouring a doodle in, on screen only."""

from __future__ import annotations

import hashlib

import streamlit as st

from colouring_factory import generators
from colouring_factory.generators import GeneratorError
from colouring_factory.prompts import build_colour_suggestion_prompt
from colouring_factory.storage import load_settings
from interface.artwork import is_shaded
from interface.cast import recorded_cast
from interface.problems import show_guidance
from interface.services import (
    model_for,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight


def colour_key(image_bytes: bytes) -> str:
    return hashlib.sha256(image_bytes).hexdigest()


def render_doodle_with_colours(
    image_bytes: bytes, *, key_prefix: str, detailed: bool = False
) -> None:
    """The picture, with the option of seeing it coloured in as a guide.

    A toddler deciding what colour water or grass should be has nothing to copy
    from a page of outlines. The coloured version is only ever shown on screen:
    the PDF that gets printed is always the line art, because the point of the
    thing is that a child colours it.
    """

    cache = st.session_state.setdefault("colour_previews", {})
    key = colour_key(image_bytes)
    coloured = cache.get(key)
    # Keyed per sheet. One shared flag meant showing the colours on one sheet
    # showed them on the other, and a pair has two pictures a parent may well
    # want to look at differently.
    showing_key = f"showing_colours_{key_prefix}"
    showing = bool(st.session_state.get(showing_key)) and coloured is not None

    st.image(coloured if showing else image_bytes, width="stretch")
    if is_shaded(st.session_state.get("current_metadata")):
        # Finished as it is: there are no outlines to suggest colours for.
        return

    provider_id, spec, api_key = service_in_use()

    if showing:
        st.caption(
            "Suggested colours, for copying from. The page you print stays "
            "black and white."
        )
        if st.button(
            "Show the outlines",
            key=f"{key_prefix}_hide_colours",
            width="stretch",
            icon=":material/gesture:",
        ):
            st.session_state[showing_key] = False
            st.rerun()
        return

    if coloured is not None:
        if st.button(
            "Show suggested colours",
            key=f"{key_prefix}_show_colours",
            width="stretch",
            icon=":material/palette:",
        ):
            st.session_state[showing_key] = True
            st.rerun()
        return

    if not spec.supports_edit:
        st.caption(
            f"{spec.label} cannot colour a picture in. Connect OpenAI or Google Gemini to try it."
        )
        return

    if not st.button(
        "Colour it in for me",
        key=f"{key_prefix}_make_colours",
        width="stretch",
        icon=":material/palette:",
        help="Draws a coloured copy to compare against. Costs one generation, and is never printed.",
        disabled=not api_key,
    ):
        return
    colour_busy_key = f"busy_colour_{key_prefix}"
    if drawing_already_in_flight(colour_busy_key):
        # A queued replay of a click already being handled.
        return

    settings = load_settings()
    model = model_for(provider_id, spec, settings)

    try:
        with mark_in_flight(colour_busy_key):
            with st.spinner("Choosing colours…"):
                artwork = generators.refine_with_provider(
                    provider_id=provider_id,
                    api_key=api_key,
                    image_bytes=image_bytes,
                    prompt=build_colour_suggestion_prompt(
                        [
                            (member.name, member.appearance)
                            for member in recorded_cast()
                        ],
                        detailed=detailed,
                    ),
                    model=model,
                    size=spec.portrait_size,
                )
    except GeneratorError as exc:
        show_guidance(exc.code, detail=str(exc))
        return

    cache[key] = artwork.image_bytes
    st.session_state.colour_previews = cache
    st.session_state[showing_key] = True
    st.rerun()
