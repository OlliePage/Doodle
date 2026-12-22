"""The doodles kept on this computer, and putting one back on screen."""

from __future__ import annotations

import streamlit as st

from colouring_factory.models import GeneratedArtwork
from colouring_factory.storage import (
    is_favourite_id,
    list_library_items,
    load_doodle,
    set_favourite,
)
from interface.artwork import (
    is_traced,
    prepare_outputs,
    prepare_pair_outputs,
    set_current_artwork,
    start_version_chain,
)
from interface.problems import forget_shown_problems
from interface.word_search import open_word_search


def saved_doodle_count() -> int:
    return len(list_library_items())


def render_favourite_button(doodle_id: str, *, key_prefix: str = "") -> None:
    """Keep the doodle on screen, or stop keeping it."""

    kept = bool(doodle_id) and is_favourite_id(doodle_id)
    action = "unfavourite" if kept else "favourite"
    if st.button(
        "Remove from favourites" if kept else "Add to favourites",
        width="stretch",
        icon=":material/heart_minus:" if kept else ":material/favorite:",
        key=f"{key_prefix}_{action}" if key_prefix else None,
    ):
        set_favourite(doodle_id, not kept)
        st.rerun()


def open_doodle(item_id: str) -> bool:
    """Reopen a doodle from History or Favourites, on the result screen,
    ready to print — exactly where a freshly drawn one lands.

    Replaces the inline load the grid used to do itself, which opened the
    processed picture as though it were the raw one and left whatever
    version chain and pair the previous doodle had standing behind it.
    """

    forget_shown_problems()
    loaded = load_doodle(item_id)
    if loaded is None:
        return False

    metadata = loaded.get("metadata", {})
    if metadata.get("kind") == "wordsearch":
        return open_word_search(item_id, loaded)
    title = str(loaded.get("title", "Doodle"))
    set_current_artwork(
        loaded["raw"], title=title, metadata=metadata, doodle_id=item_id
    )
    # A portrait or an old hand-saved entry has no scene idea behind it, but
    # "Draw this idea again" on the result screen always reads
    # generation_idea, so it falls back to the title rather than being left
    # empty (see FB-01 in tests/test_app_characters.py).
    st.session_state.generation_idea = metadata.get("concept") or title
    start_version_chain(
        GeneratedArtwork(
            image_bytes=loaded["raw"],
            prompt=metadata.get("prompt", ""),
            provider=metadata.get("source", "Doodle"),
            model=metadata.get("model", ""),
            metadata={"traced": is_traced(metadata)},
        )
    )
    st.session_state.candidates = []
    st.session_state.pair_raw = loaded["pair_raw"]
    prepare_outputs()
    prepare_pair_outputs()
    st.session_state.screen = "result"
    return True
