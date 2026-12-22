"""The screen showing a finished word search."""

from __future__ import annotations

import html

import streamlit as st

from colouring_factory.providers import get_provider
from colouring_factory.storage import (
    change_settings,
    is_favourite_id,
    load_settings,
    set_favourite,
)
from interface.artwork import current_doodle_id, slug
from interface.page import use_style
from interface.printing import render_export_row, render_print_help
from interface.problems import because, render_new_problems
from interface.services import active_provider_id, model_line
from interface.top_bar import render_top_bar
from interface.word_search import (
    ORIENTATIONS,
    make_another_word_search,
    set_out_word_sheet,
    word_search_orientation,
)


def _choose_word_search_orientation() -> None:
    chosen = st.session_state.ws_orientation
    # Tapping the chosen half again clears a segmented control. A page always
    # has a shape, so the saved one stands and is drawn back in on this run.
    if chosen:
        change_settings({"wordsearch_orientation": chosen})


def _choose_word_search_answers() -> None:
    change_settings(
        {"wordsearch_print_answers": bool(st.session_state.ws_print_answers)}
    )


def render_word_search_result() -> None:
    use_style("result", WIDTH="800px")
    current_doodle_id()
    render_top_bar(where="wordsearch")

    sheet = st.session_state.get("ws_sheet")
    if not sheet:
        st.error("That word search is not ready yet. Make it again.")
        return

    st.markdown(
        '<div class="happy-title">Your word search is ready</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="happy-idea">{html.escape(sheet["title"])}</div>',
        unsafe_allow_html=True,
    )
    left_out = [
        *sheet["left_out"],
        *((s.word, s.reason) for s in sheet["puzzle"].skipped),
    ]
    if left_out:
        st.warning(
            "Left out: " + ", ".join(f"{word} ({why})" for word, why in left_out),
            icon=":material/info:",
        )
    if sheet["pictures_failed"]:
        st.warning(
            "The pictures could not be drawn, so the sheet has the words only."
            + because("pictures"),
            icon=":material/info:",
        )
    elif sheet["pictures"] and sheet["meanings"] is None:
        st.warning(
            "Doodle could not check what the words mean together, so a word with "
            "two meanings may have the wrong picture. Make another to try again."
            + because("meanings"),
            icon=":material/info:",
        )
    render_new_problems(
        already_said=("pictures", "meanings")
        if sheet["pictures_failed"]
        else ("meanings",)
    )
    orientation = word_search_orientation(load_settings())
    if sheet["orientation"] != orientation:
        set_out_word_sheet(sheet, orientation)
    st.session_state.ws_orientation = orientation
    # Above the preview, because the two shapes differ in height and a control
    # beneath would jump away from the finger that just tapped it.
    st.segmented_control(
        "Orientation",
        ORIENTATIONS,
        key="ws_orientation",
        on_change=_choose_word_search_orientation,
        help="Landscape puts the words beside the grid, so the page fits a car "
        "tray the right way up. Portrait puts them underneath.",
    )
    st.image(sheet["preview"], width="stretch")
    if sheet["pictures"]:
        drawn_with = model_line(
            get_provider(active_provider_id()).label, sheet["model"]
        )
        if drawn_with:
            st.caption(drawn_with)
    with st.expander("Answers"):
        st.image(sheet["answers"], width="stretch")

    again_col, love_col = st.columns(2)
    with again_col:
        if st.button(
            "Make another",
            width="stretch",
            icon=":material/refresh:",
            key="ws_make_another",
        ):
            make_another_word_search()
    with love_col:
        doodle_id = current_doodle_id()
        if doodle_id and is_favourite_id(doodle_id):
            if st.button(
                "Remove from favourites",
                width="stretch",
                icon=":material/heart_minus:",
                key="ws_unfavourite",
            ):
                set_favourite(doodle_id, False)
                st.rerun()
        elif st.button(
            "Add to favourites",
            width="stretch",
            icon=":material/favorite:",
            key="ws_favourite",
        ):
            set_favourite(doodle_id, True)
            st.rerun()
    # Off unless asked for: printed double-sided, the answers end up on the
    # back of the puzzle, and Ollie's daughters learned to turn it over.
    st.session_state.ws_print_answers = bool(
        load_settings().get("wordsearch_print_answers", False)
    )
    st.toggle(
        "Print the answer page too",
        key="ws_print_answers",
        on_change=_choose_word_search_answers,
        help="Off: one page, the puzzle only. The answers are still on screen "
        "under Answers above.",
    )
    printed = (
        sheet["pdf"]
        if st.session_state.ws_print_answers
        else sheet.get("pdf_puzzle_only", sheet["pdf"])
    )
    file_name = f"{slug(sheet['title'], 'word-search')}-word-search.pdf"
    render_export_row(
        printed,
        file_name=file_name,
        key="wordsearch",
        label="Print this word search",
    )
    render_print_help(printed, file_name=file_name, key="wordsearch")
