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
    Service,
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

    coloured = st.session_state.colour_previews.get(colour_key(image_bytes))
    # Keyed per sheet. One shared flag meant showing the colours on one sheet
    # showed them on the other, and a pair has two pictures a parent may well
    # want to look at differently.
    showing_key = f"showing_colours_{key_prefix}"
    showing = coloured is not None and st.session_state.get(showing_key)

    st.image(coloured if showing else image_bytes, width="stretch")
    if is_shaded(st.session_state.current_metadata):
        # Finished as it is: there are no outlines to suggest colours for.
        return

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

    service = service_in_use()
    if not service.spec.supports_edit:
        st.caption(
            f"{service.spec.label} cannot colour a picture in. Connect OpenAI or Google Gemini to try it."
        )
        return
    busy_key = f"busy_colour_{key_prefix}"
    if not st.button(
        "Colour it in for me",
        key=f"{key_prefix}_make_colours",
        width="stretch",
        icon=":material/palette:",
        help="Draws a coloured copy to compare against. Costs one generation, and is never printed.",
        disabled=not service.key,
    ) or drawing_already_in_flight(busy_key):
        return
    try:
        with mark_in_flight(busy_key), st.spinner("Choosing colours…"):
            suggestion = _colour_in(image_bytes, service, detailed=detailed)
    except GeneratorError as exc:
        show_guidance(exc.code, detail=str(exc))
        return
    st.session_state.colour_previews[colour_key(image_bytes)] = suggestion
    st.session_state[showing_key] = True
    st.rerun()


def _colour_in(image_bytes: bytes, service: Service, *, detailed: bool) -> bytes:
    return generators.refine_with_provider(
        provider_id=service.id,
        api_key=service.key,
        image_bytes=image_bytes,
        prompt=build_colour_suggestion_prompt(
            [(member.name, member.appearance) for member in recorded_cast()],
            detailed=detailed,
        ),
        model=model_for(service.id, service.spec, load_settings()),
        size=service.spec.portrait_size,
    ).image_bytes
