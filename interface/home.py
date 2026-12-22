"""The homepage."""

from __future__ import annotations

import streamlit as st

from colouring_factory.storage import list_library_items
from interface.dropped_picture import (
    clear_dropped_picture,
    drop_thumbnail,
    dropped_picture_idea,
    render_drop_well,
    the_dropped_picture,
)
from interface.home_options import render_home_options
from interface.library import saved_doodle_count
from interface.models_menu import render_model_notice
from interface.navigation import render_nav_arrows
from interface.page import logo_html, use_style
from interface.planning import clear_plan
from interface.problems import forget_shown_problems, render_new_problems, show_guidance
from interface.services import open_connect_screen, service_in_use
from interface.word_search import grow_word_search_grid, submit_word_search
from interface.word_search_settings import (
    COLOURING_MODE,
    WORD_SEARCH_MODE,
    choose_home_mode,
    grid_name,
    home_mode,
)


def _submit_idea() -> None:
    prompt = st.session_state.home_prompt.strip()
    # A picture on its own is an idea. Without this the homepage's own contract
    # — a blank box does nothing — would swallow the whole point of dropping
    # one, and the two tests pinning that contract still hold for a blank box
    # with no picture behind it.
    if not prompt and the_dropped_picture():
        prompt = dropped_picture_idea()
    if not prompt:
        return
    forget_shown_problems()
    st.session_state.generation_idea = prompt
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.quick_mode = "ai"
    st.session_state.generation_nonce = 0
    # A batch left behind by a stopped or finished earlier drawing must not
    # be picked back up as though it belonged to this new idea.
    clear_plan()
    if service_in_use().key:
        st.session_state.screen = "generate"
    else:
        open_connect_screen("generate")


def render_home() -> None:
    use_style("home")
    render_nav_arrows(where="home")
    # Offered only once there is something to open, so a first-time homepage
    # is a logo, a bar and a button and nothing else.
    if saved_doodle_count():
        _render_corner_links()
    st.markdown(logo_html("hero", centred=True), unsafe_allow_html=True)
    with st.container(key="doodle-home-mode"):
        st.segmented_control(
            "What to make",
            [COLOURING_MODE, WORD_SEARCH_MODE],
            default=home_mode(),
            required=True,
            key="home_mode",
            on_change=choose_home_mode,
            label_visibility="collapsed",
        )
    _render_idea_bar()
    # Outside the bar's form on purpose: a form commits only on submit, so a
    # drop landing inside one would sit in the browser until "Draw it" was
    # pressed.
    render_drop_well()
    if st.session_state.home_error:
        _render_what_went_wrong()
    render_new_problems()
    render_home_options()
    render_model_notice()


def _render_corner_links() -> None:
    favourite_count = len(list_library_items(favourites_only=True))
    with st.container(
        key="doodle-home-corner", horizontal=True, horizontal_alignment="right"
    ):
        if st.button("History", type="tertiary", key="home_history_link"):
            st.session_state.screen = "history"
            st.rerun()
        if st.button(
            f"Favourites ({favourite_count})" if favourite_count else "Favourites",
            type="tertiary",
            key="home_favourites_link",
            disabled=not favourite_count,
        ):
            st.session_state.screen = "favourites"
            st.rerun()


def _render_idea_bar() -> None:
    word_search = home_mode() == WORD_SEARCH_MODE
    dropped = None if word_search else the_dropped_picture()
    # A form, because a bare text input commits when it loses focus as well as
    # on Enter, so clicking away from a half-typed idea went straight to the
    # next screen.
    with st.form("home_prompt_form", border=False, clear_on_submit=False):
        # Inside the bar rather than above or below it, where a picture
        # announcing itself in a new row pushed the whole page down.
        if dropped:
            with st.container(key="doodle-home-thumb"):
                st.image(drop_thumbnail(dropped), width=32)
        st.text_input(
            "Describe a picture to colour",
            key="home_prompt",
            # So that Back brings the idea back too.
            persist_state="session",
            placeholder=(
                "A topic, or your own words: cat, dog, hen"
                if word_search
                else "What shall we draw with it?"
                if dropped
                else "What shall we draw?"
            ),
            label_visibility="collapsed",
        )
        submitted = st.form_submit_button(
            "Make the word search" if word_search else "Draw it",
            type="primary",
            width="stretch",
        )
        # A second submit button, because Streamlit refuses any other kind
        # inside a form.
        cleared = False
        if dropped:
            with st.container(key="doodle-home-clear"):
                cleared = st.form_submit_button(
                    "Remove picture", type="tertiary", icon=":material/close:"
                )
    if cleared:
        clear_dropped_picture()
        st.rerun()
    if submitted:
        if word_search:
            submit_word_search()
        else:
            _submit_idea()
        if st.session_state.screen != "home":
            st.rerun()


def _render_what_went_wrong() -> None:
    code = st.session_state.home_error_code
    if code:
        # A code names the control that owns the fix, as well as the failure.
        show_guidance(code, detail=st.session_state.home_error)
    else:
        st.error(st.session_state.home_error)
    grid_size = int(st.session_state.get("ws_fit_size") or 0)
    if grid_size and home_mode() == WORD_SEARCH_MODE:
        st.button(
            f"Make it on {grid_name(grid_size)}",
            key="ws_fit_grow",
            icon=":material/open_in_full:",
            on_click=grow_word_search_grid,
            args=(grid_size,),
        )
