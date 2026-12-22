"""The homepage's choice of who is in the picture."""

from __future__ import annotations

import streamlit as st

from colouring_factory.characters import toggle_chosen
from interface.cast import character_portrait, saved_characters
from interface.dropped_picture import the_dropped_picture
from interface.services import service_in_use


def _remember_chosen(character_id: str) -> None:
    """Widget keys vanish when their widget is not rendered, so the answer
    lives in a plain key and each box is told its value on the way in.

    toggle_chosen (colouring_factory.characters) is the pure add-or-remove
    logic; this is only the session-state read and write around it.
    """

    ticked = bool(st.session_state.get(f"character_pick_{character_id}"))
    st.session_state.chosen_characters = toggle_chosen(
        st.session_state.get("chosen_characters", []), character_id, ticked=ticked
    )


def render_cast_picker() -> None:
    """Rendered from the first run, unlike History and Favourites in the corner:
    hidden until a cast existed, it left no way to the characters screen, so a
    parent could never add their first one."""

    spec = service_in_use().spec
    if spec.max_reference_images < 1:
        st.caption(
            f"{spec.label} cannot draw from a picture of someone. "
            "Connect OpenAI or Google Gemini to add characters."
        )
        return

    cast = saved_characters()
    # An id left over from somebody since deleted must not be counted.
    chosen = set(st.session_state.chosen_characters) & {member.id for member in cast}
    # A dropped picture takes one of the places the service has for pictures.
    limit = spec.max_reference_images - (1 if the_dropped_picture() else 0)
    # A face rather than a word, because this item answers "who" while its
    # neighbours answer "how". The count is never a list of names: the line it
    # sits on cannot shrink.
    label = str(len(chosen) or "")
    with st.popover(label, type="tertiary", icon=":material/face:"):
        if cast:
            caption = (
                "Doodle draws these characters into the picture. "
                f"{spec.label} looks at up to {limit} at once."
            )
            if the_dropped_picture():
                caption += " The picture you dropped takes one of its places."
            st.caption(caption)
        else:
            st.caption(
                "Save a person, toy or character once, then put them "
                "in any picture Doodle draws."
            )
        for character in cast:
            ticked = character.id in chosen
            # The portrait is what tells two of the same name apart: a girl and
            # her teddy were both called Ida.
            portrait_col, tick_col = st.columns([1, 4], vertical_alignment="center")
            with portrait_col:
                portrait = character_portrait(character.id)
                if portrait is not None:
                    st.image(portrait, width=36)
                else:
                    st.markdown(":material/broken_image:")
            with tick_col:
                st.checkbox(
                    character.name,
                    key=f"character_pick_{character.id}",
                    value=ticked,
                    on_change=_remember_chosen,
                    args=(character.id,),
                    # One more than the service will look at is a request that
                    # cannot succeed. A ticked box stays enabled, so there is
                    # always a way back under the limit.
                    disabled=not ticked and len(chosen) >= limit,
                )
        if st.button("Add a character", width="stretch"):
            st.session_state.screen = "characters"
            st.rerun()
