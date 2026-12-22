"""The screen where people and toys join the cast."""

from __future__ import annotations

import streamlit as st

from interface.cast import saved_characters
from interface.character_add import render_add_character
from interface.character_tile import render_character_tile
from interface.portraits import render_portrait_choices
from interface.services import service_in_use
from interface.top_bar import render_top_bar


def render_characters() -> None:
    """Add a face to the cast, and see who is already in it.

    Adding someone and getting a printable cartoon of their photograph are two
    different things a parent can want, so this screen stays put once somebody
    is drawn, and every tile has its own way to open the portrait as a doodle.
    """

    render_top_bar(where="characters")
    st.header("Your characters")
    _render_notices()
    if render_portrait_choices():
        return

    service = service_in_use()
    characters = saved_characters()
    if not characters:
        st.info("No characters yet. Add your first one below.")
    columns = st.columns(3) if characters else []
    for index, character in enumerate(characters):
        with columns[index % 3], st.container(border=True):
            render_character_tile(character, service)

    st.divider()
    render_add_character(characters, service)


def _render_notices() -> None:
    """What the last thing pressed did, said once."""

    if st.session_state.character_notice:
        st.success(st.session_state.character_notice, icon=":material/check:")
        st.session_state.character_notice = ""
    if st.session_state.character_duplicate_notice:
        st.info(st.session_state.character_duplicate_notice, icon=":material/info:")
        st.session_state.character_duplicate_notice = ""
