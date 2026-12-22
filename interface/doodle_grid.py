"""The grid of kept doodles, shared by History, Favourites and Studio."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from colouring_factory.storage import (
    delete_library_item,
    is_favourite,
    list_library_items,
    set_favourite,
)
from interface.artwork import clear_current_doodle
from interface.library import open_doodle

_MORE = 24


def render_doodle_grid(*, favourites_only: bool, key_prefix: str) -> None:
    """One picture, one screen: opening a doodle always lands on the result
    screen, ready to print, the same as a freshly drawn one."""

    items = list_library_items(favourites_only=favourites_only)
    if not items:
        st.info(
            "No favourites yet. Press Add to favourites on a doodle to keep it here."
            if favourites_only
            else "Nothing here yet. Every doodle you make will appear here."
        )
        return

    # Favourites are chosen by hand, so there are never too many to show.
    limit = len(items) if favourites_only else st.session_state.history_shown
    columns = st.columns(3)
    for index, item in enumerate(items[:limit]):
        with columns[index % 3], st.container(border=True):
            _render_doodle(item, key_prefix)

    if len(items) > limit and st.button(
        "Show more", key=f"{key_prefix}_show_more", width="stretch"
    ):
        st.session_state.history_shown += _MORE
        st.rerun()


def _render_doodle(item: dict, key_prefix: str) -> None:
    st.image(item["processed_path"], width="stretch")
    st.markdown(f"**{item.get('title', 'Untitled doodle')}**")
    st.caption(_when(item.get("created_at", "")))
    metadata = item.get("metadata", {})
    source = f"Source: {metadata.get('source', 'Unknown source')}"
    model = metadata.get("model", "")
    st.caption(f"{source} · {model}" if model else source)

    if st.session_state.get(f"{key_prefix}_pending_delete") == item["id"]:
        _render_delete_question(item, key_prefix)
    else:
        _render_buttons(item, key_prefix)


def _when(created: str) -> str:
    try:
        return datetime.fromisoformat(created).strftime("%d %b %Y, %H:%M")
    except ValueError:
        return created


def _render_delete_question(item: dict, key_prefix: str) -> None:
    # Deleting a doodle removes the only copy, so the second click is the one
    # that does it.
    st.warning("Delete this doodle? This cannot be undone.")
    if is_favourite(item):
        st.caption("It is one of your favourites.")
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        confirmed = st.button(
            "Delete for good",
            key=f"{key_prefix}_confirm_delete_{item['id']}",
            width="stretch",
            icon=":material/delete_forever:",
        )
    with cancel_col:
        cancelled = st.button(
            "Keep it",
            key=f"{key_prefix}_cancel_delete_{item['id']}",
            width="stretch",
        )
    if confirmed:
        delete_library_item(item["id"])
        if item["id"] == st.session_state.current_doodle_id:
            clear_current_doodle()
    if confirmed or cancelled:
        st.session_state[f"{key_prefix}_pending_delete"] = ""
        st.rerun()


def _render_buttons(item: dict, key_prefix: str) -> None:
    open_col, favourite_col, delete_col = st.columns(3)
    with open_col:
        # A callback rather than code after the button: open_doodle sets
        # generation_idea, and in Studio a widget with that key has already
        # been drawn by then. A callback runs first, while the key is free.
        st.button(
            "Open",
            key=f"{key_prefix}_open_{item['id']}",
            width="stretch",
            icon=":material/open_in_new:",
            on_click=open_doodle,
            args=(item["id"],),
        )
    with favourite_col:
        kept = is_favourite(item)
        # Shorter than the result screen's wording: a third of a tile cut
        # "Remove from favourites" down to "Remove fr…".
        if st.button(
            "Unfavourite" if kept else "Favourite",
            key=f"{key_prefix}_favourite_{item['id']}",
            width="stretch",
            icon=":material/heart_minus:" if kept else ":material/favorite:",
        ):
            set_favourite(item["id"], not kept)
            st.rerun()
    with delete_col:
        if st.button(
            "Delete",
            key=f"{key_prefix}_delete_{item['id']}",
            width="stretch",
            icon=":material/delete:",
        ):
            st.session_state[f"{key_prefix}_pending_delete"] = item["id"]
            st.rerun()
