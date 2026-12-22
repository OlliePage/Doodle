"""The History and Favourites screens."""

from __future__ import annotations

import streamlit as st

from colouring_factory.storage import (
    clear_history_keep_favourites,
    data_root,
    has_doodle,
    list_library_items,
)
from interface.artwork import clear_current_doodle
from interface.doodle_grid import render_doodle_grid
from interface.top_bar import render_top_bar


def render_history() -> None:
    render_top_bar(where="history")
    st.header("History")
    st.caption(
        f"Every doodle you have made, newest first, kept on this computer in {data_root()}."
    )

    render_doodle_grid(favourites_only=False, key_prefix="history")

    if not list_library_items():
        return

    st.divider()
    if st.session_state.get("pending_clear_history"):
        st.warning("Clear every doodle that is not a favourite? This cannot be undone.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button(
                "Clear history",
                width="stretch",
                icon=":material/delete_sweep:",
            ):
                clear_history_keep_favourites()
                if not has_doodle(str(st.session_state.get("current_doodle_id", ""))):
                    clear_current_doodle()
                st.session_state.pending_clear_history = False
                st.rerun()
        with cancel_col:
            if st.button("Keep them", width="stretch"):
                st.session_state.pending_clear_history = False
                st.rerun()
    elif st.button(
        "Clear history, keep favourites",
        icon=":material/delete_sweep:",
    ):
        st.session_state.pending_clear_history = True
        st.rerun()


def render_favourites() -> None:
    render_top_bar(where="favourites")
    st.header("Favourites")
    st.caption("The doodles you have kept, on this computer.")

    render_doodle_grid(favourites_only=True, key_prefix="favourites")
