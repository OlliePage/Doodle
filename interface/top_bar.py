"""The bar at the top of every screen except the homepage."""

from __future__ import annotations

import streamlit as st

from colouring_factory.storage import list_library_items
from interface.artwork import clear_current_doodle
from interface.dropped_picture import clear_dropped_picture
from interface.library import saved_doodle_count
from interface.navigation import render_nav_arrows
from interface.page import logo_html, use_style
from interface.planning import clear_plan
from interface.problems import forget_shown_problems


def _start_new_doodle() -> None:
    forget_shown_problems()
    st.session_state.screen = "home"
    st.session_state.home_prompt = ""
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.generation_idea = ""
    clear_current_doodle()
    # badge_previews is deliberately left alone, the same rule colour_previews
    # already follows: both are content-addressed caches, so an entry for a
    # picture no longer on screen is just unused, never wrong.
    st.session_state.showing_colours_result = False
    st.session_state.showing_colours_grown_up = False
    st.session_state.connection_error = None
    st.session_state.quick_mode = "ai"
    st.session_state.generation_nonce = 0
    clear_plan()
    # Cleared, unlike chosen_characters below. A cast is an answer to "who do I
    # draw for", which stays true; a dropped picture is one picture, and
    # leaving it attached would put it into the next unrelated drawing and
    # charge for it again with nothing on screen saying so.
    clear_dropped_picture()
    # chosen_characters is deliberately left alone: a parent drawing for the
    # same children wants the same cast next time, the same reasoning the
    # homepage settings already follow.
    st.rerun()


def render_brand_home(where: str, *, centred: bool = False) -> None:
    """The wordmark, and it goes home when pressed.

    Every app with a logo in the corner has taught people that pressing it
    goes home. Streamlit cannot make a markdown block clickable and an anchor
    cannot be clicked in a test, so a real button is laid over the wordmark:
    it carries the label a screen reader announces, and the styling below
    makes it invisible.

    This is a function rather than four copies because it was three copies,
    and the two screens that drew the wordmark on their own — the saved
    doodles and the connection screen — each drew a dead one. Any screen
    wanting the wordmark now gets the route with it.
    """

    # The one place besides the homepage where injected styling is needed, and
    # for the same reason recorded there: the defect lives inside Streamlit's
    # own chrome and no native API reaches it. Nothing here changes what the
    # button does, only whether the parent sees a button or the wordmark.
    use_style("wordmark")
    with st.container(key=f"doodle-brand-{where}"):
        st.markdown(logo_html("compact", centred=centred), unsafe_allow_html=True)
        if st.button(
            "Doodle, back to the homepage",
            key=f"top_brand_{where}",
            type="tertiary",
        ):
            _start_new_doodle()


def render_top_bar(*, where: str) -> None:
    """Back and Forward, the logo, and the routes that must never be more
    than one click away.

    Starting a fresh doodle used to mean scrolling past the change box to a
    button at the very bottom, and reaching a saved doodle meant finding
    Doodle Studio first.
    """

    render_nav_arrows(where=where)
    brand, history_col, favourites_col, fresh = st.columns([2.4, 1.4, 1.7, 1.3])
    with brand:
        render_brand_home(where)
    with history_col:
        history_count = saved_doodle_count()
        if st.button(
            "History",
            width="stretch",
            icon=":material/history:",
            key=f"top_history_{where}",
            disabled=not history_count,
            help="Every doodle you have made, kept on this computer."
            if history_count
            else "Nothing here yet.",
        ):
            st.session_state.screen = "history"
            st.rerun()
    with favourites_col:
        favourite_count = len(list_library_items(favourites_only=True))
        if st.button(
            f"Favourites ({favourite_count})" if favourite_count else "Favourites",
            width="stretch",
            icon=":material/favorite:",
            key=f"top_favourites_{where}",
            disabled=not favourite_count,
            help="The doodles you have kept, on this computer."
            if favourite_count
            else "No favourites yet.",
        ):
            st.session_state.screen = "favourites"
            st.rerun()
    with fresh:
        if st.button(
            "New doodle",
            width="stretch",
            icon=":material/add:",
            key=f"top_new_{where}",
        ):
            _start_new_doodle()
