"""Every screen Doodle has, by the name the address bar uses."""

from __future__ import annotations

import streamlit as st

from interface.characters import render_characters
from interface.connect import render_connect
from interface.history import render_favourites, render_history
from interface.home import render_home
from interface.result import render_result
from interface.studio import render_studio
from interface.waiting import render_waiting
from interface.word_search_result import render_word_search_result

SCREENS = {
    "home": render_home,
    "connect": render_connect,
    "generate": render_waiting,
    "result": render_result,
    "wordsearch_result": render_word_search_result,
    "characters": render_characters,
    "history": render_history,
    "favourites": render_favourites,
    "studio": render_studio,
}


def show_current_screen() -> None:
    screen = st.session_state.screen
    SCREENS[screen]()
    # When a run ends by itself, Streamlit forgets how every control that is not
    # showing was set. Stopping it keeps them, for when that screen comes back.
    # Studio's own start afresh each visit.
    if screen != "studio":
        st.stop()
