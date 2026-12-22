"""The screen showing a finished doodle."""

from __future__ import annotations

import html

import streamlit as st

from colouring_factory import faces
from colouring_factory.characters import load_character_sheets
from colouring_factory.storage import (
    change_settings,
    load_settings,
)
from interface.artwork import (
    current_doodle_id,
    slug,
)
from interface.badge import render_badge_strip
from interface.cast import recorded_cast, saved_characters
from interface.colours import render_doodle_with_colours
from interface.library import render_favourite_button
from interface.page import use_style
from interface.photos import photos_or_drawing
from interface.printing import render_print_help, send_to_printer
from interface.problems import forget_shown_problems, render_new_problems
from interface.refine import render_refine_controls
from interface.result_choices import (
    render_alternatives,
    render_scenes,
    scenes_with_grown_up_versions,
)
from interface.services import (
    active_provider_id,
    model_for,
    model_line,
    models_for,
    open_connect_screen,
    service_in_use,
)
from interface.top_bar import render_top_bar


def render_result() -> None:
    scenes = scenes_with_grown_up_versions()
    # Wider only when there are two sheets to stand beside each other. A single
    # doodle reads better in a column narrow enough to take in at a glance.
    wide = bool(scenes or st.session_state.pair_processed)
    use_style("result", WIDTH="1360px" if wide else "800px")
    # Recorded before the bar reads its counts, so History and Favourites
    # already have it on this same run.
    current_doodle_id()
    render_top_bar(where="result")

    if st.session_state.generation_notice:
        st.warning(st.session_state.generation_notice, icon=":material/info:")
        st.session_state.generation_notice = ""
    render_new_problems()
    if not st.session_state.quick_processed:
        # Reaching here with nothing prepared is a routing mistake rather than
        # a user error, so say so plainly instead of dying on a None.
        st.error("That doodle is not ready yet. Draw it again.")
        return

    ready = f"Your {len(scenes)} scenes are ready" if scenes else "Your Doodle is ready"
    st.markdown(f'<div class="happy-title">{ready}</div>', unsafe_allow_html=True)
    title = html.escape(str(st.session_state.current_title))
    st.markdown(f'<div class="happy-idea">{title}</div>', unsafe_allow_html=True)
    if scenes:
        render_scenes(scenes)
    _render_pictures()
    _render_how_it_was_drawn()
    if not scenes:
        render_alternatives()

    _render_actions()
    _render_redraw_with_model()
    render_print_help(st.session_state.quick_pdf, file_name=_pdf_name(), key="result")
    _render_grown_up_sheet()
    _render_likeness_help()
    render_refine_controls(key_prefix="result")
    # Below changing the picture, not above it: the badge is an extra errand,
    # and its full-width circle pushed the change box off a laptop's screen.
    render_badge_strip()
    _render_other_options()


def _pdf_name(kind: str = "a4") -> str:
    return f"{slug(st.session_state.current_title)}-{kind}.pdf"


def _render_pictures() -> None:
    children, grown_up = (
        st.session_state.quick_processed,
        st.session_state.pair_processed,
    )
    if not grown_up:
        render_doodle_with_colours(children, key_prefix="result")
        return
    # Side by side, because the point of a pair is comparing them.
    theirs, yours = st.columns(2, gap="large")
    with theirs:
        st.caption("Theirs")
        render_doodle_with_colours(children, key_prefix="result")
    with yours:
        st.caption("Yours")
        render_doodle_with_colours(grown_up, key_prefix="grown_up", detailed=True)


def _render_how_it_was_drawn() -> None:
    metadata = st.session_state.current_metadata
    for line in (
        _how_long_that_took(),
        model_line(str(metadata.get("source", "")), str(metadata.get("model", ""))),
    ):
        if line:
            st.caption(line)


def _render_actions() -> None:
    again_col, love_col, print_col, file_col = st.columns([1, 1, 1.2, 1.1])
    with again_col:
        if st.button(
            "Draw this idea again", width="stretch", icon=":material/refresh:"
        ):
            _draw_again()
            st.rerun()
    with love_col:
        render_favourite_button(current_doodle_id())
    with print_col:
        if st.button(
            "Print this doodle",
            type="primary",
            width="stretch",
            icon=":material/print:",
        ):
            send_to_printer(st.session_state.quick_pdf)
    with file_col:
        # Beside printing rather than inside "nothing happened when I pressed
        # print": wanting the file is as ordinary as wanting the printer.
        st.download_button(
            "Save as a PDF",
            data=st.session_state.quick_pdf,
            file_name=_pdf_name(),
            mime="application/pdf",
            width="stretch",
            icon=":material/download:",
            key="save_pdf_result",
        )


def _render_other_options() -> None:
    with st.expander("Other sizes & advanced options"):
        st.caption(
            "Badges, exact millimetre sizes, captions, saved artwork and printer calibration live in Doodle Studio."
        )
        studio_col, provider_col = st.columns(2)
        with studio_col:
            if st.button("Open Doodle Studio", width="stretch"):
                st.session_state.screen = "studio"
                st.rerun()
        with provider_col:
            if st.button("Change image provider", width="stretch"):
                open_connect_screen("result", show=active_provider_id())
                st.rerun()


def _render_likeness_help() -> None:
    """Under a picture of real people: if one of them looks wrong, is it the
    photos or the drawing?"""

    drawn = {member.id for member in recorded_cast()}
    people = [
        character
        for character in saved_characters()
        if character.id in drawn and character.kind == "person"
    ]
    if not people or not faces.can_find_faces():
        return
    with st.expander("Doesn't look like them?"):
        for character in people:
            if not load_character_sheets(character.id):
                st.markdown(
                    f"**{character.name} has no character sheets yet.** Draw them on "
                    "the characters screen first: until then the likeness can only "
                    "be rough."
                )
            elif character.photos:
                st.markdown(
                    photos_or_drawing(
                        character.name,
                        good=character.photos == "good",
                        advice=character.photo_advice,
                    )
                )


def _render_grown_up_sheet() -> None:
    """The matching intricate sheet, when one was drawn.

    Everything above it acts on the children's sheet, which is the one being
    changed, coloured in and saved. This is the second print, and it is left
    exactly as it was drawn.
    """

    pdf_bytes = st.session_state.pair_pdf
    if not pdf_bytes:
        return

    with st.container(border=True):
        st.markdown("**Your sheet**")
        st.caption(
            "The same scene drawn for a grown-up, so you can colour along with "
            "them. Print both and share the pencils."
        )
        if st.button(
            "Print your sheet",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_grown_up",
        ):
            send_to_printer(pdf_bytes)
        render_print_help(
            pdf_bytes,
            file_name=_pdf_name("grown-up-a4"),
            key="grown_up",
            scale_note=False,
        )


def _draw_again() -> None:
    forget_shown_problems()
    st.session_state.generation_nonce += 1
    st.session_state.screen = "generate"


def _redraw_with_chosen_model(provider_id: str) -> None:
    # A callback rather than code after the button, so the screen change is in
    # place before the rerun rather than one click late.
    change_settings({f"{provider_id}_model": st.session_state.redraw_model})
    _draw_again()


def _render_redraw_with_model() -> None:
    """Draw the same idea on another model, for comparing them while iterating.

    The choice becomes the new default: it writes the same setting as the
    Studio's Image model picker, so the two can never disagree about which
    model the next picture will use.
    """

    if st.session_state.quick_mode == "demo" or not st.session_state.generation_idea:
        return
    provider_id, spec, api_key = service_in_use()
    models = models_for(provider_id, spec, load_settings())
    if not api_key or len(models) < 2:
        return
    current = model_for(provider_id, spec, load_settings())
    pick_col, go_col = st.columns([2, 1], vertical_alignment="bottom")
    with pick_col:
        st.selectbox(
            f"Try another {spec.label} model",
            models,
            index=models.index(current),
            key="redraw_model",
        )
    with go_col:
        st.button(
            "Draw with this model",
            width="stretch",
            icon=":material/swap_horiz:",
            key="redraw_with_model",
            on_click=_redraw_with_chosen_model,
            args=(provider_id,),
        )


def _how_long_that_took() -> str:
    """Confirm the number the parent just watched climb, rather than let it
    vanish the moment the picture appears. It is also the same figure that
    joins the chart on the next drawing, which is what gives the wait a small
    payoff."""

    seconds = st.session_state.generation_seconds
    if not seconds:
        return ""
    if len(seconds) == 1:
        return f"That took {round(seconds[0])} seconds."

    total = round(sum(seconds))
    minutes, remainder = divmod(total, 60)
    if minutes:
        spell = f"{minutes} minute{'' if minutes == 1 else 's'}"
        if remainder:
            spell += f" and {remainder} second{'' if remainder == 1 else 's'}"
    else:
        spell = f"{total} seconds"
    return f"Those {len(seconds)} took {spell} altogether."
