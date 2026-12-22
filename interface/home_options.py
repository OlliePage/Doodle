"""The line of settings under the homepage's button."""

from __future__ import annotations

import streamlit as st

from colouring_factory.characters import toggle_chosen
from colouring_factory.demo import assets_directory
from colouring_factory.prompts import PENCIL_STYLE, STYLE_PRESETS
from colouring_factory.providers import get_provider
from colouring_factory.storage import (
    GROWN_UP_LEVEL,
    QUICK_AGE_CHOICES,
    QUICK_ALTERNATIVE_CHOICES,
    QUICK_STYLE_CHOICES,
    change_settings,
    load_settings,
    quick_drawing_options,
)
from interface.artwork import slug
from interface.cast import character_portrait, saved_characters
from interface.dropped_picture import the_dropped_picture
from interface.models_menu import render_home_model_picker
from interface.services import active_provider_id
from interface.word_search import WORD_SEARCH_MODE, home_mode
from interface.word_search_options import render_word_search_difficulty


def _remember_chosen(character_id: str) -> None:
    """Widget keys vanish when their widget is not rendered, so the answer
    lives in a plain key and each box is told its value on the way in.

    toggle_chosen (colouring_factory.characters) is the pure add-or-remove
    logic; this is only the session-state read and write around it.
    """

    ticked = bool(st.session_state.get(f"character_pick_{character_id}"))
    st.session_state.chosen_characters = toggle_chosen(
        st.session_state.get("chosen_characters", []), character_id, ticked=ticked
    )


# What each style gives you, in one line, shown under its name. The example
# pictures beside them were drawn by Doodle itself at that setting, so a parent
# is looking at the real answer rather than a schematic of it.
# Not a STYLE_PRESETS entry and never written to settings.json. It is a mode
# with a session-scoped prerequisite — the dropped picture — dressed as a
# style, so keeping it out of the persisted list is what stops the app booting
# tomorrow into a caricature with nothing to caricature.
CARICATURE_STYLE = "A caricature"


STYLE_BLURBS = {
    "A scene": "The subject doing something, somewhere.",
    "Just the things": "One to three big objects, nothing behind them.",
    PENCIL_STYLE: "Fully shaded and true to life. One to keep, not to colour.",
    CARICATURE_STYLE: "Your picture drawn the way a seaside artist would.",
}


STYLE_EXAMPLES = {
    "A scene": "style_a_scene.png",
    "Just the things": "style_just_the_things.png",
    PENCIL_STYLE: "style_lifelike_pencil.png",
    CARICATURE_STYLE: "style_a_caricature.png",
}


@st.cache_data(show_spinner=False)
def _style_example(filename: str) -> bytes | None:
    """The committed example drawing for a style, or nothing if it is missing.

    Missing is survivable on purpose: the picker still lists the style by name
    with its sentence, so a lost or not-yet-drawn example costs the illustration
    and not the control.
    """

    path = assets_directory() / filename
    try:
        return path.read_bytes()
    except OSError:
        return None


def _render_style_picker(current: str, *, caricature: bool) -> str:
    """One row per style: an example drawing, its name, and what it gives you.

    `caricature` is the only style that cannot be chosen ahead of time, because
    it needs a picture to work from. It is offered only while one is attached
    and is never written to the settings file — a style saved to disk would
    bring the app back tomorrow set to caricature with nothing to caricature.
    """

    offered = [*QUICK_STYLE_CHOICES]
    if caricature:
        offered.append(CARICATURE_STYLE)

    chosen = current if current in offered else QUICK_STYLE_CHOICES[0]
    if st.session_state.get("home_style") in offered:
        chosen = str(st.session_state["home_style"])

    st.caption("Drawing style")
    for name in offered:
        example = _style_example(STYLE_EXAMPLES.get(name, ""))
        picture_col, words_col = st.columns([1, 3], vertical_alignment="center")
        with picture_col:
            if example is not None:
                st.image(example, width=76)
        with words_col:
            picked = name == chosen
            if st.button(
                name,
                key=f"home_style_pick_{slug(name)}",
                type="primary" if picked else "tertiary",
                width="stretch",
                disabled=picked,
            ):
                st.session_state.home_style = name
                st.rerun()
            st.caption(STYLE_BLURBS.get(name, ""))
    return chosen


def render_home_options() -> None:
    """The questions the homepage asks before it draws anything.

    Pressing Enter used to draw one picture on fixed settings, with the only
    controls for them buried in Doodle Studio, behind the drawing that had
    already been paid for. Answering them in a panel below the bar turned the
    page into a stack of boxes, so the answers are a line of small grey text
    instead, and each one opens its choices in a floating panel rather than
    pushing the page around. Who is in the picture joins the same line, once
    there is a saved cast to put in it.
    """

    settings = load_settings()
    if home_mode() == WORD_SEARCH_MODE:
        # Difficulty replaces the picture count, style and characters, none of
        # which a word search has. The model stays: it draws the clue pictures.
        with st.container(
            key="doodle-home-settings",
            horizontal=True,
            horizontal_alignment="center",
            vertical_alignment="center",
            gap="small",
        ):
            render_word_search_difficulty(settings)
            render_home_model_picker()
        return
    options = quick_drawing_options(settings)
    dropped = the_dropped_picture()

    # Read the widgets' own state for the labels. The saved settings are one
    # rerun behind the control the user has just moved, so a label built from
    # them would describe the previous choice.
    shown_alternatives = (
        st.session_state.get("home_alternatives") or options["alternatives"]
    )
    shown_age = st.session_state.get("home_age_profile") or options["age_profile"]
    shown_style = st.session_state.get("home_style") or options["style"]
    plural = "" if int(shown_alternatives) == 1 else "s"

    pairing = bool(st.session_state.get("home_pair_grown_up", options["pair_grown_up"]))
    can_pair = get_provider(active_provider_id()).max_reference_images >= 1
    pairing = pairing and can_pair and shown_age != GROWN_UP_LEVEL
    # How detailed a page should be for whoever colours it means nothing for a
    # drawing nobody colours, so the question goes away with it.
    shaded = shown_style in STYLE_PRESETS and STYLE_PRESETS[shown_style].shaded
    pairing = pairing and not shaded
    age_label = f"{shown_age} + grown-up" if pairing else str(shown_age)

    # Read-through against the current cast, the same discipline
    # quick_drawing_options applies to the saved settings: an id left over
    # from a character who has since been deleted must not be counted.
    chosen_ids = set(st.session_state.get("chosen_characters", []))
    cast = saved_characters()
    active_spec = get_provider(active_provider_id())

    with st.container(
        key="doodle-home-settings",
        horizontal=True,
        horizontal_alignment="center",
        vertical_alignment="center",
        gap="small",
    ):
        # The count that costs money is the one to show: each scene is drawn
        # twice when a grown-up version is wanted too.
        how_many = f"{shown_alternatives} picture{plural}"
        if pairing:
            how_many = (
                f"{shown_alternatives} scene{plural}, "
                f"{2 * int(shown_alternatives)} pictures"
            )
        with st.popover(how_many, type="tertiary"):
            alternatives = st.segmented_control(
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
        age_profile = options["age_profile"]
        pair_grown_up = bool(settings.get("quick_pair_grown_up", False))
        if not shaded:
            with st.popover(age_label, type="tertiary"):
                age_profile = st.segmented_control(
                    "Who it is for",
                    list(QUICK_AGE_CHOICES),
                    default=options["age_profile"],
                    key="home_age_profile",
                    help="Grown-up draws the intricate kind of page an adult colours to unwind.",
                )
                # Offered only where it means something. Asking a grown-up sheet to
                # be paired with a grown-up sheet would draw the same thing twice.
                if (
                    can_pair
                    and (age_profile or options["age_profile"]) != GROWN_UP_LEVEL
                ):
                    pair_grown_up = st.checkbox(
                        "Also draw a grown-up version of each scene",
                        value=options["pair_grown_up"],
                        key="home_pair_grown_up",
                        help=(
                            "Draws each scene twice: the sheet above for the children "
                            "and an intricate one for you, so you can all colour the "
                            "same picture. Three scenes make six pictures."
                        ),
                    )
                else:
                    pair_grown_up = False
        with st.popover(str(shown_style).lower(), type="tertiary"):
            # A name and an example, not a name alone. "Simple objects" and
            # "Badge portrait" told a parent nothing about what they would get,
            # so the only way to find out was to buy a drawing and look at it.
            # Each row is the picture Doodle actually returns at that setting.
            style = _render_style_picker(options["style"], caricature=bool(dropped))
        # Rendered from the first run, unlike History and Favourites in the
        # corner: hiding this until a cast existed left no control anywhere
        # that reached the characters screen, so a parent could never add
        # their first character. Hidden only when the active service cannot
        # look at a reference picture at all, in which case nothing here
        # could work regardless of what is saved.
        if active_spec.max_reference_images >= 1:
            cast_ids = {character.id for character in cast}
            count = len(chosen_ids & cast_ids)
            # A dropped picture takes one of the service's reference slots, so
            # the cap here has to give one back. Gemini looks at four pictures;
            # with one dropped, three characters is what still fits. Without
            # this a parent could tick four, drop a picture, and only find out
            # when refine_with_provider refused the batch halfway through.
            limit = active_spec.max_reference_images - (
                1 if the_dropped_picture() else 0
            )
            # A face rather than a word, because this item answers "who" while
            # its three neighbours answer "how", and the icon says so at a
            # glance without spending any of the line's width. The count sits
            # beside it when there is one; alone, the face reads as nobody yet.
            label = "" if not count else str(count)
            # The trigger label stays a count, never a list of names: the
            # settings line it sits on cannot shrink or ellipsise. The portrait
            # is what tells two same-named characters apart (a girl and her
            # teddy both called Ida), so it lives inside the panel instead.
            with st.popover(label, type="tertiary", icon=":material/face:"):
                if cast:
                    caption = (
                        "Doodle draws these characters into the picture. "
                        f"{active_spec.label} looks at up to {limit} at once."
                    )
                    if the_dropped_picture():
                        caption += " The picture you dropped takes one of its places."
                    st.caption(caption)
                    for character in cast:
                        ticked = character.id in chosen_ids
                        portrait_col, tick_col = st.columns(
                            [1, 4], vertical_alignment="center"
                        )
                        with portrait_col:
                            portrait = character_portrait(character.id)
                            if portrait is not None:
                                st.image(portrait, width=36)
                            else:
                                st.markdown(":material/broken_image:")
                        with tick_col:
                            st.checkbox(
                                character.name,
                                key=f"character_pick_{character.id}",
                                value=ticked,
                                on_change=_remember_chosen,
                                args=(character.id,),
                                # Ticking past what the connected service will
                                # look at builds a request that cannot
                                # succeed, so the box is disabled once the cap
                                # is reached rather than left to fail later.
                                # An already-ticked box stays enabled, so
                                # unticking back under the cap is possible.
                                disabled=not ticked and count >= limit,
                            )
                else:
                    st.caption(
                        "Save a person, toy or character once, then put them "
                        "in any picture Doodle draws."
                    )
                if st.button("Add a character", width="stretch"):
                    st.session_state.screen = "characters"
                    st.rerun()
        else:
            st.caption(
                f"{active_spec.label} cannot draw from a picture of someone. "
                "Connect OpenAI or Google Gemini to add characters."
            )
        render_home_model_picker()

    # A segmented control returns None when its selection is cleared, which
    # would otherwise write a null into the settings file.
    chosen = {
        "quick_alternatives": int(alternatives or options["alternatives"]),
        "quick_age_profile": str(age_profile or options["age_profile"]),
        # The caricature is deliberately excluded, so choosing it keeps
        # whatever was saved before. It needs a dropped picture to mean
        # anything, and a picture lives only in this session — saving it would
        # bring the app back tomorrow set to a style it cannot honour, with
        # the badge redraw and Studio's own profile list inheriting it too.
        "quick_style": str(
            options["style"]
            if style == CARICATURE_STYLE
            else (style or options["style"])
        ),
        "quick_pair_grown_up": bool(pair_grown_up),
    }
    if any(settings.get(key) != value for key, value in chosen.items()):
        change_settings(chosen)
