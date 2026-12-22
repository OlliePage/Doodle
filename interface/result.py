"""The screen showing a finished doodle."""

from __future__ import annotations

import html

import streamlit as st

from colouring_factory import faces
from colouring_factory.characters import load_character_sheets
from colouring_factory.models import GeneratedArtwork
from colouring_factory.storage import (
    change_settings,
    is_favourite_id,
    load_settings,
    set_favourite,
)
from interface.artwork import (
    adopt_artwork,
    current_doodle_id,
    prepare_outputs,
    prepare_pair_outputs,
    slug,
)
from interface.badge import render_badge_strip
from interface.cast import recorded_cast, saved_characters
from interface.colours import render_doodle_with_colours
from interface.page import use_style
from interface.photos import photos_or_drawing
from interface.printing import render_print_help, send_to_printer
from interface.problems import forget_shown_problems, render_new_problems
from interface.refine import render_refine_controls
from interface.services import (
    active_provider_id,
    model_for,
    model_line,
    models_for,
    open_connect_screen,
    service_in_use,
)
from interface.top_bar import render_top_bar


def _scenes_with_grown_up_versions() -> list[GeneratedArtwork]:
    """Every scene just drawn, when there are several and each was to have a
    grown-up version. Those are laid out as scenes rather than alternatives."""

    candidates = st.session_state.get("candidates") or []
    paired = any(scene.grown_up for scene in candidates)
    return candidates if len(candidates) > 1 and paired else []


def _use_candidate(candidate: GeneratedArtwork) -> None:
    adopt_artwork(
        candidate,
        st.session_state.current_metadata.get("concept", "Doodle"),
        characters=candidate.metadata.get("characters", []),
    )
    # Its own grown-up sheet or none, never the one from the scene before.
    st.session_state.pair_raw = candidate.grown_up
    prepare_outputs()
    prepare_pair_outputs()


def _render_scenes(scenes: list[GeneratedArtwork]) -> None:
    """Every scene, each beside its own grown-up version.

    Above the open scene rather than below it. Underneath, three scenes looked
    like one with some leftovers at the bottom of the page.
    """

    st.caption(
        "Each scene has a page for the children and a grown-up version of it. "
        "Open a scene to print it, colour it in or change it. History keeps the "
        "scenes you open."
    )
    for index, (column, scene) in enumerate(zip(st.columns(len(scenes)), scenes)):
        with column.container(border=True):
            st.markdown(f"**Scene {index + 1}**")
            theirs, yours = st.columns(2)
            theirs.image(scene.image_bytes, caption="Theirs", width="stretch")
            if scene.grown_up:
                yours.image(scene.grown_up, caption="Yours", width="stretch")
            else:
                yours.caption("The grown-up version was not drawn.")
            is_open = scene.image_bytes == st.session_state.get("current_raw")
            st.button(
                "Open below" if is_open else "Open this scene",
                key=f"quick_candidate_{index}",
                width="stretch",
                disabled=is_open,
                on_click=_use_candidate,
                args=(scene,),
            )
    _render_how_these_differ(scenes, "Scene")


def _render_alternatives_picker() -> None:
    """The other readings of the same idea, when more than one was drawn."""

    candidates = st.session_state.get("candidates") or []
    if len(candidates) < 2:
        return

    st.caption("Doodle drew these from the same idea. Tap one to work on it instead.")
    columns = st.columns(len(candidates))
    for index, candidate in enumerate(candidates):
        with columns[index]:
            st.image(candidate.image_bytes, width="stretch")
            chosen = candidate.image_bytes == st.session_state.get("current_raw")
            if st.button(
                "Showing" if chosen else "Use this one",
                key=f"quick_candidate_{index}",
                width="stretch",
                disabled=chosen,
            ):
                _use_candidate(candidate)
                st.rerun()

    _render_how_these_differ(candidates, "Picture")


def _render_how_these_differ(candidates: list[GeneratedArtwork], called: str) -> None:
    with st.expander("How these differ"):
        for index, candidate in enumerate(candidates, start=1):
            st.markdown(f"**{called} {index}**")
            st.caption(
                candidate.metadata.get("brief") or "Drawn from the idea as written."
            )
            if candidate.metadata.get("faces"):
                st.caption(f"Faces: {candidate.metadata['faces']}")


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

    pdf_bytes = st.session_state.get("pair_pdf")
    processed = st.session_state.get("pair_processed")
    if not pdf_bytes or not processed:
        return

    with st.container(border=True):
        st.markdown("**Your sheet**")
        st.caption(
            "The same scene drawn for a grown-up, so you can colour along with "
            "them. Print both and share the pencils."
        )
        # The picture itself is up beside the children's one now; this panel
        # keeps what is only ever about this sheet — printing it, and saving
        # its own file.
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
            file_name=f"{slug(st.session_state.current_title)}-grown-up-a4.pdf",
            key="grown_up",
            scale_note=False,
        )


def _redraw_with_chosen_model(provider_id: str) -> None:
    # A callback rather than code after the button, so the screen change is in
    # place before the rerun rather than one click late.
    change_settings({f"{provider_id}_model": st.session_state.redraw_model})
    forget_shown_problems()
    st.session_state.generation_nonce = (
        int(st.session_state.get("generation_nonce", 0)) + 1
    )
    st.session_state.screen = "generate"


def _render_redraw_with_model() -> None:
    """Draw the same idea on another model, for comparing them while iterating.

    The choice becomes the new default: it writes the same setting as the
    Studio's Image model picker, so the two can never disagree about which
    model the next picture will use.
    """

    if st.session_state.get("quick_mode") == "demo":
        return
    if not st.session_state.get("generation_idea"):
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

    seconds = [
        float(value) for value in st.session_state.get("generation_seconds") or []
    ]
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


def render_result() -> None:
    # Wider only when there are two sheets to stand beside each other. A single
    # doodle reads better in a column narrow enough to take in at a glance;
    # a pair pinned to 800px was the long scroll being complained about.
    scenes = _scenes_with_grown_up_versions()
    wide = bool(scenes or st.session_state.get("pair_processed"))
    use_style("result", WIDTH="1360px" if wide else "800px")
    # A test or a restored session can land here with current_raw set but no
    # doodle_id yet; recording it before the bar above reads its counts means
    # History and Favourites already see it on this same run.
    current_doodle_id()
    render_top_bar(where="result")

    if st.session_state.get("generation_notice"):
        st.warning(st.session_state.generation_notice, icon=":material/info:")
        st.session_state.generation_notice = ""
    render_new_problems()

    processed = st.session_state.get("quick_processed")
    if not processed:
        # Reaching here with nothing prepared is a routing mistake rather than
        # a user error, so say so plainly instead of dying on a None.
        st.error("That doodle is not ready yet. Draw it again.")
        return

    ready = f"Your {len(scenes)} scenes are ready" if scenes else "Your Doodle is ready"
    st.markdown(f'<div class="happy-title">{ready}</div>', unsafe_allow_html=True)
    safe_title = html.escape(str(st.session_state.get("current_title", "")))
    st.markdown(f'<div class="happy-idea">{safe_title}</div>', unsafe_allow_html=True)
    if scenes:
        _render_scenes(scenes)
        for number, scene in enumerate(scenes, start=1):
            if scene.image_bytes == st.session_state.get("current_raw"):
                st.subheader(f"Scene {number}")
    # Side by side when there are two of them. One under the other made a pair
    # a long scroll, and the whole point of a pair is comparing them.
    pair_processed = st.session_state.get("pair_processed")
    if pair_processed:
        theirs, yours = st.columns(2, gap="large")
        with theirs:
            st.caption("Theirs")
            render_doodle_with_colours(processed, key_prefix="result")
        with yours:
            st.caption("Yours")
            render_doodle_with_colours(
                pair_processed, key_prefix="grown_up", detailed=True
            )
    else:
        render_doodle_with_colours(processed, key_prefix="result")
    took = _how_long_that_took()
    if took:
        st.caption(took)
    current_metadata = st.session_state.get("current_metadata") or {}
    drawn_with = model_line(
        str(current_metadata.get("source", "")), str(current_metadata.get("model", ""))
    )
    if drawn_with:
        st.caption(drawn_with)
    if not scenes:
        _render_alternatives_picker()

    again_col, love_col, print_col, file_col = st.columns([1, 1, 1.2, 1.1])
    with again_col:
        if st.button(
            "Draw this idea again", width="stretch", icon=":material/refresh:"
        ):
            forget_shown_problems()
            st.session_state.generation_nonce = (
                int(st.session_state.get("generation_nonce", 0)) + 1
            )
            st.session_state.screen = "generate"
            st.rerun()
    with love_col:
        doodle_id = current_doodle_id()
        favourited = bool(doodle_id) and is_favourite_id(doodle_id)
        if favourited:
            if st.button(
                "Remove from favourites",
                width="stretch",
                icon=":material/heart_minus:",
            ):
                set_favourite(doodle_id, False)
                st.rerun()
        elif st.button(
            "Add to favourites", width="stretch", icon=":material/favorite:"
        ):
            set_favourite(doodle_id, True)
            st.rerun()
    with print_col:
        if st.button(
            "Print this doodle",
            type="primary",
            width="stretch",
            icon=":material/print:",
        ):
            send_to_printer(st.session_state.quick_pdf)
    with file_col:
        # Beside printing rather than inside the "nothing happened when I
        # pressed print" panel, where it had been sitting as the consolation
        # prize for a browser that refuses a print dialogue. Wanting the file
        # is as ordinary as wanting the printer.
        st.download_button(
            "Save as a PDF",
            data=st.session_state.quick_pdf,
            file_name=f"{slug(st.session_state.current_title)}-a4.pdf",
            mime="application/pdf",
            width="stretch",
            icon=":material/download:",
            key="save_pdf_result",
        )

    _render_redraw_with_model()

    render_print_help(
        st.session_state.quick_pdf,
        file_name=f"{slug(st.session_state.current_title)}-a4.pdf",
        key="result",
    )

    _render_grown_up_sheet()

    # This box used to rewrite the original idea and draw a new picture from
    # scratch. Since alternatives started coming back genuinely different, that
    # no longer returned anything like what was on screen; it now changes the
    # picture itself.
    _render_likeness_help()
    render_refine_controls(key_prefix="result")

    # Below changing the picture, not above it. Changing what is on screen is
    # the thing a parent reaches for next; the badge is an extra errand, and
    # a full-width circle between the sheet and the change box pushed that box
    # off the screen on a laptop.
    render_badge_strip()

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
