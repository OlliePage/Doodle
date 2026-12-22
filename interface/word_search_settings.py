"""What the homepage is set to make, and how hard its word searches are."""

from __future__ import annotations

import streamlit as st

from colouring_factory.storage import change_settings, load_settings
from colouring_factory.wordsearch import PRESETS as WORD_SEARCH_PRESETS
from colouring_factory.wordsearch import WordSearchSettings

COLOURING_MODE = "Colouring page"
WORD_SEARCH_MODE = "Word search"
WORD_DIRECTIONS = ("across", "down", "diagonal", "backwards")
ORIENTATIONS = ("Landscape", "Portrait")


def home_mode() -> str:
    chosen = st.session_state.get("home_mode") or load_settings().get("home_mode")
    return WORD_SEARCH_MODE if chosen == WORD_SEARCH_MODE else COLOURING_MODE


def choose_home_mode() -> None:
    chosen = st.session_state.get("home_mode")
    # A segmented control returns None when its selection is cleared, which
    # must not overwrite the saved mode with a null.
    if chosen:
        change_settings({"home_mode": chosen})


def word_search_favourites(settings: dict) -> list[dict]:
    kept = []
    for entry in settings.get("wordsearch_favourites") or []:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and isinstance(entry.get("settings"), dict)
        ):
            kept.append(entry)
    return kept


def default_word_search_level(settings: dict) -> str:
    level = str(settings.get("quick_age_profile") or "")
    return level if level in WORD_SEARCH_PRESETS else next(iter(WORD_SEARCH_PRESETS))


def word_search_difficulty(settings: dict) -> tuple[str, str, WordSearchSettings]:
    """The chosen difficulty as (stored value, label, settings)."""

    default = default_word_search_level(settings)
    value = str(settings.get("wordsearch_difficulty") or default)
    if value in WORD_SEARCH_PRESETS:
        return value, value, WORD_SEARCH_PRESETS[value]
    try:
        if value.startswith("fav:"):
            for entry in word_search_favourites(settings):
                if entry["name"] == value[4:]:
                    return (
                        value,
                        entry["name"],
                        WordSearchSettings.from_dict(entry["settings"]),
                    )
        elif value == "custom":
            return (
                value,
                "Custom",
                WordSearchSettings.from_dict(
                    settings.get("wordsearch_custom")
                    or WORD_SEARCH_PRESETS[default].to_dict()
                ),
            )
    except (KeyError, TypeError, ValueError):
        pass
    return default, default, WORD_SEARCH_PRESETS[default]


def custom_word_search_from_state() -> dict:
    size = int(st.session_state.ws_custom_size)
    chosen = [d for d in WORD_DIRECTIONS if d in st.session_state.ws_custom_dirs]
    longest = min(int(st.session_state.ws_custom_maxlen), size)
    return WordSearchSettings(
        rows=size,
        cols=size,
        word_count=int(st.session_state.ws_custom_words),
        min_len=min(3, longest),
        max_len=longest,
        directions=frozenset(chosen or ["across"]),
        uppercase=bool(st.session_state.ws_custom_caps),
    ).to_dict()


def word_search_orientation(settings: dict) -> str:
    # Landscape unless told otherwise: the word searches are done on a car
    # tray, which is wider than it is deep.
    saved = settings.get("wordsearch_orientation")
    return saved if saved in ORIENTATIONS else ORIENTATIONS[0]


def grid_name(size: int) -> str:
    # "An 8 × 8 grid", "an 11 × 11 grid": the article follows the sound.
    article = "an" if size in (8, 11) else "a"
    return f"{article} {size} × {size} grid"
