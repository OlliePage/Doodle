"""The line of settings under the homepage's button."""

from __future__ import annotations

import streamlit as st

from colouring_factory.prompts import STYLE_PRESETS
from colouring_factory.storage import (
    GROWN_UP_LEVEL,
    QUICK_AGE_CHOICES,
    QUICK_ALTERNATIVE_CHOICES,
    change_settings,
    load_settings,
    quick_drawing_options,
)
from interface.dropped_picture import the_dropped_picture
from interface.home_cast import render_cast_picker
from interface.home_styles import CARICATURE_STYLE, render_style_picker
from interface.models_menu import render_home_model_picker
from interface.services import service_in_use
from interface.word_search_options import render_word_search_difficulty
from interface.word_search_settings import WORD_SEARCH_MODE, home_mode


def render_home_options() -> None:
    """The questions the homepage asks before it draws anything.

    A line of small grey text, each word of it opening its choices in a floating
    panel. Set out as a panel below the bar instead, they turned the page into a
    stack of boxes.
    """

    with st.container(
        key="doodle-home-settings",
        horizontal=True,
        horizontal_alignment="center",
        vertical_alignment="center",
        gap="small",
    ):
        # Difficulty replaces the picture count, style and characters, none of
        # which a word search has. The model stays: it draws the clue pictures.
        if home_mode() == WORD_SEARCH_MODE:
            render_word_search_difficulty(load_settings())
        else:
            _render_drawing_options()
        render_home_model_picker()


def _render_drawing_options() -> None:
    settings = load_settings()
    options = quick_drawing_options(settings)

    # The labels come from the controls themselves. The saved settings are one
    # rerun behind the one just moved, so a label made from them would describe
    # the choice before.
    shown = st.session_state
    scenes = int(shown.get("home_alternatives") or options["alternatives"])
    age = str(shown.get("home_age_profile") or options["age_profile"])
    style = str(shown.get("home_style") or options["style"])
    # How detailed a page should be for whoever colours it means nothing for a
    # drawing nobody colours, so the question goes away with it.
    shaded = style in STYLE_PRESETS and STYLE_PRESETS[style].shaded
    can_pair = service_in_use().spec.max_reference_images >= 1
    pairing = (
        bool(shown.get("home_pair_grown_up", options["pair_grown_up"]))
        and can_pair
        and age != GROWN_UP_LEVEL
        and not shaded
    )

    chosen = {
        "quick_alternatives": _render_how_many(options, scenes, pairing=pairing),
        "quick_age_profile": options["age_profile"],
        "quick_pair_grown_up": bool(settings.get("quick_pair_grown_up", False)),
    }
    if not shaded:
        chosen["quick_age_profile"], chosen["quick_pair_grown_up"] = _render_who_for(
            options, f"{age} + grown-up" if pairing else age, can_pair=can_pair
        )
    with st.popover(style.lower(), type="tertiary"):
        style = render_style_picker(
            options["style"], caricature=bool(the_dropped_picture())
        )
    # Choosing the caricature leaves whatever was saved before. It needs a
    # dropped picture, which lasts only as long as this visit.
    if style != CARICATURE_STYLE:
        chosen["quick_style"] = style
    render_cast_picker()

    if any(settings.get(key) != value for key, value in chosen.items()):
        change_settings(chosen)


def _render_how_many(options: dict, scenes: int, *, pairing: bool) -> int:
    plural = "" if scenes == 1 else "s"
    # The count that costs money is the one to show: each scene is drawn twice
    # when a grown-up version is wanted too.
    label = (
        f"{scenes} scene{plural}, {2 * scenes} pictures"
        if pairing
        else f"{scenes} picture{plural}"
    )
    with st.popover(label, type="tertiary"):
        chosen = st.segmented_control(
            "How many to draw",
            list(QUICK_ALTERNATIVE_CHOICES),
            default=options["alternatives"],
            key="home_alternatives",
            help=(
                "Each one is drawn separately, from its own reading of your "
                "idea, and costs one generation, or two with a grown-up "
                "version. A page to colour with a real person in it is drawn "
                "in pencil first, which costs one more."
            ),
        )
    # A segmented control returns None when its selection is cleared, which
    # would otherwise write a null into the settings file.
    return int(chosen or options["alternatives"])


def _render_who_for(options: dict, label: str, *, can_pair: bool) -> tuple[str, bool]:
    """Who the page is for, and whether to draw a grown-up version as well."""

    with st.popover(label, type="tertiary"):
        level = (
            st.segmented_control(
                "Who it is for",
                list(QUICK_AGE_CHOICES),
                default=options["age_profile"],
                key="home_age_profile",
                help="Grown-up draws the intricate kind of page an adult colours to unwind.",
            )
            or options["age_profile"]
        )
        # A grown-up version of a grown-up sheet would be the same thing twice.
        if not can_pair or level == GROWN_UP_LEVEL:
            return level, False
        return level, st.checkbox(
            "Also draw a grown-up version of each scene",
            value=options["pair_grown_up"],
            key="home_pair_grown_up",
            help=(
                "Draws each scene twice: the sheet above for the children "
                "and an intricate one for you, so you can all colour the "
                "same picture. Three scenes make six pictures."
            ),
        )
