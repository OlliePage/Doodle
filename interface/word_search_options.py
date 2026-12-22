"""The homepage's difficulty panel for word searches."""

from __future__ import annotations

import streamlit as st

from colouring_factory.storage import change_settings, load_settings, save_settings
from colouring_factory.wordsearch import PRESETS as WORD_SEARCH_PRESETS
from colouring_factory.wordsearch import WordSearchSettings
from interface.word_search_settings import (
    WORD_DIRECTIONS,
    custom_word_search_from_state,
    default_word_search_level,
    word_search_difficulty,
    word_search_favourites,
)


def _choose_word_search_difficulty() -> None:
    change_settings({"wordsearch_difficulty": st.session_state.ws_difficulty_pick})


def _custom_word_search_changed() -> None:
    change_settings(
        {
            "wordsearch_custom": custom_word_search_from_state(),
            "wordsearch_difficulty": "custom",
        }
    )
    st.session_state.ws_difficulty_pick = "custom"


def _save_word_search_favourite() -> None:
    name = " ".join(str(st.session_state.get("ws_fav_name", "")).split())
    if not name:
        st.session_state.ws_fav_note = "Give the preset a name first."
        return
    if name in WORD_SEARCH_PRESETS:
        st.session_state.ws_fav_note = (
            f"{name} is already one of the choices. Pick another name."
        )
        return
    kept = [f for f in word_search_favourites(load_settings()) if f["name"] != name]
    kept.append({"name": name, "settings": custom_word_search_from_state()})
    change_settings(
        {"wordsearch_favourites": kept, "wordsearch_difficulty": f"fav:{name}"}
    )
    st.session_state.ws_difficulty_pick = f"fav:{name}"
    st.session_state.ws_fav_name = ""
    st.session_state.ws_fav_note = f"Saved {name}."


def _delete_word_search_favourite(name: str) -> None:
    settings = load_settings()
    settings["wordsearch_favourites"] = [
        f for f in word_search_favourites(settings) if f["name"] != name
    ]
    if settings.get("wordsearch_difficulty") == f"fav:{name}":
        settings["wordsearch_difficulty"] = default_word_search_level(settings)
        st.session_state.ws_difficulty_pick = settings["wordsearch_difficulty"]
    save_settings(settings)


def _choose_word_search_pictures() -> None:
    change_settings({"wordsearch_pictures": bool(st.session_state.ws_pictures)})


def render_word_search_difficulty(settings: dict) -> None:
    value, label, chosen = word_search_difficulty(settings)
    favourites = word_search_favourites(settings)

    # The widgets' own state is seeded from the saved settings before they are
    # drawn, which Streamlit allows; changing it afterwards happens only in the
    # callbacks above.
    base = (
        settings.get("wordsearch_custom")
        or WORD_SEARCH_PRESETS[default_word_search_level(settings)].to_dict()
    )
    try:
        seed = WordSearchSettings.from_dict(base)
    except (KeyError, TypeError, ValueError):
        seed = WORD_SEARCH_PRESETS[default_word_search_level(settings)]
    st.session_state.setdefault("ws_custom_size", seed.rows)
    st.session_state.setdefault("ws_custom_words", seed.word_count)
    st.session_state.setdefault("ws_custom_maxlen", seed.max_len)
    st.session_state.setdefault(
        "ws_custom_dirs", [d for d in WORD_DIRECTIONS if d in seed.directions]
    )
    st.session_state.setdefault("ws_custom_caps", seed.uppercase)
    st.session_state.ws_difficulty_pick = value
    st.session_state.ws_pictures = bool(settings.get("wordsearch_pictures", True))

    options = [
        *WORD_SEARCH_PRESETS,
        *[f"fav:{f['name']}" for f in favourites],
        "custom",
    ]

    def name_of(option: str) -> str:
        if option.startswith("fav:"):
            return option[4:]
        return "Custom" if option == "custom" else option

    with st.popover(label, type="tertiary", icon=":material/tune:"):
        choose_tab, own_tab = st.tabs(["Choose", "Make your own"])
        with choose_tab:
            st.radio(
                "Difficulty",
                options,
                key="ws_difficulty_pick",
                format_func=name_of,
                on_change=_choose_word_search_difficulty,
            )
            st.caption(
                f"{chosen.rows} × {chosen.cols} grid, {chosen.word_count} words, "
                f"longest word {chosen.max_len} letters."
            )
            st.toggle(
                "Pictures beside the words",
                key="ws_pictures",
                on_change=_choose_word_search_pictures,
                help="A small colourable drawing beside every word, for children who cannot read it yet.",
            )
            for entry in favourites:
                st.button(
                    f"Delete {entry['name']}",
                    key=f"ws_fav_delete_{entry['name']}",
                    icon=":material/delete:",
                    on_click=_delete_word_search_favourite,
                    args=(entry["name"],),
                    type="tertiary",
                )
        with own_tab:
            _render_own_word_search_settings()


def _render_own_word_search_settings() -> None:
    st.caption(
        "Set it up the way you want, then save it as a preset to pick it in "
        "one tap next time."
    )
    name_col, save_col = st.columns([3, 2], vertical_alignment="bottom")
    with name_col:
        st.text_input("Name for this preset", key="ws_fav_name", placeholder="Zara")
    with save_col:
        st.button(
            "Save as a preset",
            key="ws_fav_save",
            icon=":material/bookmark_add:",
            on_click=_save_word_search_favourite,
            width="stretch",
        )
    note = st.session_state.get("ws_fav_note")
    if note:
        st.caption(note)
    st.slider(
        "Grid size",
        5,
        15,
        key="ws_custom_size",
        on_change=_custom_word_search_changed,
    )
    st.slider(
        "Number of words",
        3,
        15,
        key="ws_custom_words",
        on_change=_custom_word_search_changed,
        help="How many words Doodle picks for a topic. Words you type yourself are all used.",
    )
    st.slider(
        "Longest word",
        3,
        15,
        key="ws_custom_maxlen",
        on_change=_custom_word_search_changed,
        help="In letters. Never more than the grid is wide.",
    )
    st.multiselect(
        "Directions",
        list(WORD_DIRECTIONS),
        key="ws_custom_dirs",
        format_func=str.capitalize,
        on_change=_custom_word_search_changed,
    )
    st.toggle(
        "Capital letters",
        key="ws_custom_caps",
        on_change=_custom_word_search_changed,
    )
