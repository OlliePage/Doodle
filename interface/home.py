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
from interface.word_search import (
    COLOURING_MODE,
    WORD_SEARCH_MODE,
    choose_home_mode,
    grid_name,
    grow_word_search_grid,
    home_mode,
    submit_word_search,
)


def _submit_home_prompt() -> None:
    prompt = str(st.session_state.get("home_prompt", "")).strip()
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
    saved_count = saved_doodle_count()
    if saved_count:
        favourite_count = len(list_library_items(favourites_only=True))
        with st.container(
            key="doodle-home-corner", horizontal=True, horizontal_alignment="right"
        ):
            if st.button(
                "History",
                type="tertiary",
                key="home_history_link",
            ):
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

    st.markdown(logo_html("hero", centred=True), unsafe_allow_html=True)
    # A form, not on_change: a bare text input commits when it loses focus as
    # well as on Enter, so clicking away from a half-typed prompt jumped
    # straight to the next screen. A form commits only on Enter or the button.
    saved_mode = home_mode()
    with st.container(key="doodle-home-mode"):
        st.segmented_control(
            "What to make",
            [COLOURING_MODE, WORD_SEARCH_MODE],
            default=saved_mode,
            key="home_mode",
            on_change=choose_home_mode,
            label_visibility="collapsed",
        )
    word_search_mode = home_mode() == WORD_SEARCH_MODE
    dropped = None if word_search_mode else the_dropped_picture()
    with st.form("home_prompt_form", border=False, clear_on_submit=False):
        # Inside the bar rather than above or below it. The homepage holds one
        # full-width element and the button that acts on it, and nothing on it
        # opens in place, so a picture announcing itself in a new row would
        # push the whole page down the moment one was dropped.
        if dropped:
            with st.container(key="doodle-home-thumb"):
                st.image(drop_thumbnail(dropped), width=32)
        st.text_input(
            "Describe a picture to colour",
            key="home_prompt",
            placeholder=(
                "A topic, or your own words: cat, dog, hen"
                if word_search_mode
                else "What shall we draw with it?"
                if dropped
                else "What shall we draw?"
            ),
            label_visibility="collapsed",
        )
        home_submitted = st.form_submit_button(
            "Make the word search" if word_search_mode else "Draw it",
            type="primary",
            width="stretch",
        )
        # A second submit button rather than an st.button, which Streamlit
        # refuses inside a form. Rendered only when there is a picture to
        # remove, so a homepage that has never seen one still offers exactly
        # the two buttons the interface tests pin.
        home_cleared = False
        if dropped:
            with st.container(key="doodle-home-clear"):
                home_cleared = st.form_submit_button(
                    "Remove picture", type="tertiary", icon=":material/close:"
                )
    if home_cleared:
        clear_dropped_picture()
        st.rerun()
    if home_submitted:
        if word_search_mode:
            submit_word_search()
        else:
            _submit_home_prompt()
        if st.session_state.screen != "home":
            st.rerun()
    # Outside the form on purpose: a form batches its widgets and commits only
    # on submit, so a drop landing inside one would sit in the browser until
    # "Draw it" was pressed.
    render_drop_well()
    if st.session_state.get("home_error"):
        code = str(st.session_state.get("home_error_code") or "")
        if code:
            # A code carries the named control that owns the fix, not just
            # the bare failure message: "Untick some characters and draw
            # again," rather than a sentence naming no provider at all.
            show_guidance(code, detail=st.session_state.home_error)
        else:
            st.error(st.session_state.home_error)
        fit_size = int(st.session_state.get("ws_fit_size") or 0)
        if fit_size and home_mode() == WORD_SEARCH_MODE:
            st.button(
                f"Make it on {grid_name(fit_size)}",
                key="ws_fit_grow",
                icon=":material/open_in_full:",
                on_click=grow_word_search_grid,
                args=(fit_size,),
            )
    render_new_problems()

    render_home_options()
    render_model_notice()
