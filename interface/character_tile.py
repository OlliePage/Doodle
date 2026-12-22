"""One saved character: their portrait, and what can be done with it."""

from __future__ import annotations

import streamlit as st

from colouring_factory import faces
from colouring_factory.characters import Character, delete_character
from colouring_factory.generators import GeneratorError
from interface.cast import character_portrait
from interface.character_edit import render_character_edit
from interface.portraits import (
    cost_of,
    draw_character_caricature_as_doodle,
    open_character_portrait_as_doodle,
    portrait_choice_count,
    redraw_character,
    sheet_previews,
)
from interface.problems import show_guidance
from interface.services import Service
from interface.session import drawing_already_in_flight, mark_in_flight


def render_character_tile(character: Character, service: Service) -> None:
    portrait = character_portrait(character.id)
    if portrait is not None:
        st.image(portrait, width="stretch")
    else:
        # A portrait cut short by a disk fault or a sync placeholder once took
        # the whole screen down with it, the add form included.
        st.info("This picture could not be shown.", icon=":material/broken_image:")
    st.markdown(f"**{character.name}**")
    if character.photos == "weak":
        st.caption(
            f":orange[Their photos are the weak point.] {character.photo_advice}"
        )

    sheets = sheet_previews(character.id)
    if (
        character.kind == "person"
        and not sheets
        and service.can_draw_from_pictures
        and faces.can_find_faces()
    ):
        _render_offer_of_sheets(character)
    if portrait is not None and st.button(
        "Open as a doodle",
        key=f"open_as_doodle_{character.id}",
        width="stretch",
        icon=":material/open_in_new:",
        help=(
            "Prints, saves and colours their portrait like "
            "any other doodle. Draws nothing new."
        ),
    ):
        open_character_portrait_as_doodle(character)
    if service.can_draw_from_pictures:
        _render_caricature(character)
    _render_delete(character)
    with st.expander("Edit"):
        render_character_edit(character, sheets, service)


def _render_offer_of_sheets(character: Character) -> None:
    st.caption(
        "Drawn before Doodle made character sheets, so "
        "pictures of them are only as good as this portrait."
    )
    if st.button(
        "Draw their character sheets",
        key=f"draw_sheets_{character.id}",
        width="stretch",
        icon=":material/recent_actors:",
        help=(
            "Draws their head from four sides and with six "
            "expressions, from the photos on file, and new "
            "portraits to choose from. "
            f"{cost_of(2 + portrait_choice_count())}. "
            "Nothing changes until you pick one."
        ),
    ):
        redraw_character(character)


def _render_caricature(character: Character) -> None:
    busy_key = f"busy_caricature_{character.id}"
    if st.button(
        "Draw a caricature",
        key=f"caricature_character_{character.id}",
        width="stretch",
        icon=":material/sentiment_very_satisfied:",
        help=(
            "Draws a fun, exaggerated caricature from their "
            "photos as a new doodle. Costs one generation. "
            "Their portrait stays as it is."
        ),
    ) and not drawing_already_in_flight(busy_key):
        try:
            with mark_in_flight(busy_key):
                draw_character_caricature_as_doodle(character)
        except GeneratorError as exc:
            show_guidance(exc.code, detail=str(exc))


def _render_delete(character: Character) -> None:
    if st.session_state.pending_character_delete != character.id:
        if st.button(
            "Delete",
            key=f"delete_character_{character.id}",
            width="stretch",
            icon=":material/delete:",
        ):
            st.session_state.pending_character_delete = character.id
            st.rerun()
        return

    # Deleting a character removes the only copy of their picture, so the
    # second click is the one that does it.
    st.warning("Delete this character? This cannot be undone.")
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        confirmed = st.button(
            "Delete for good",
            key=f"confirm_delete_character_{character.id}",
            width="stretch",
            icon=":material/delete_forever:",
        )
    with cancel_col:
        cancelled = st.button(
            "Keep them",
            key=f"cancel_delete_character_{character.id}",
            width="stretch",
        )
    if confirmed:
        delete_character(character.id)
        st.session_state.chosen_characters = [
            chosen
            for chosen in st.session_state.chosen_characters
            if chosen != character.id
        ]
    if confirmed or cancelled:
        st.session_state.pending_character_delete = ""
        st.rerun()
