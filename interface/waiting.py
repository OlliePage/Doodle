"""The screen shown while a picture is being drawn."""

from __future__ import annotations

import html

import streamlit as st

from colouring_factory import model_watch
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import get_provider
from colouring_factory.storage import load_settings, quick_drawing_options
from colouring_factory.timings import (
    BUCKET_COUNT,
    BUCKET_SECONDS,
    TRACED_BUCKET_SECONDS,
    bar_heights,
    histogram,
    load_timings,
    recent_durations,
)
from interface.drawing import (
    draw_next_picture,
    draw_sample,
    finish_drawing,
    keep_partial_batch_progress,
    route_generation_failure,
    route_generation_value_error,
    stop_drawing,
)
from interface.navigation import render_nav_arrows
from interface.page import logo_html, stylesheet, use_style
from interface.planning import (
    clear_plan,
    idea_being_drawn,
    pictures_wanted,
    plan_drawing,
    wants_grown_up_versions,
)
from interface.services import active_provider_id, model_for

# The things on a craft table, drawn the way Doodle draws: black outlines on
# white, nothing filled in. The shapes they replaced were circles, triangles
# and squares, which moved but meant nothing here.
#
# Drawn rather than typed because most of these have no character to type. A
# pencil and a pair of scissors exist as text symbols, but a sharpener, an
# eraser and a ruler do not, and the emoji that come closest sit in the range
# tests/test_ui_conventions.py refuses. Line art also matches the pages this
# app makes, which a font glyph would not.
_CRAFT_TOOLS = (
    (
        "a pencil",
        '<path d="M12 52l3-11L41 15l8 8-26 26z"/>'
        '<path d="M15 41l8 8"/><path d="M35 21l8 8"/>',
    ),
    (
        "a pencil sharpener",
        '<rect x="22" y="24" width="28" height="18" rx="3"/>'
        '<path d="M22 28l-10 6 10 6"/><path d="M36 24v18"/>',
    ),
    (
        "a ruler",
        '<rect x="8" y="25" width="48" height="16" rx="2"/>'
        '<path d="M18 25v6M28 25v4M38 25v6M48 25v4"/>',
    ),
    (
        "an eraser",
        '<path d="M16 45l8-20h22l-8 20z"/><path d="M21 33h22"/>',
    ),
    (
        "a sheet of paper",
        '<path d="M18 10h20l10 10v34H18z"/><path d="M38 10v10h10"/>'
        '<path d="M25 30h14M25 38h14M25 46h9"/>',
    ),
    (
        "a pair of scissors",
        '<path d="M18 12l22 30"/><path d="M46 12L24 42"/>'
        '<circle cx="20" cy="48" r="6"/><circle cx="44" cy="48" r="6"/>',
    ),
)


def _craft_tools_html() -> str:
    """The six tools as one block, each taking its turn."""

    drawings = "".join(
        f'<svg viewBox="0 0 64 64" role="img" aria-label="{label}">{paths}</svg>'
        for label, paths in _CRAFT_TOOLS
    )
    return f'<div class="drawing-reel" aria-hidden="true">{drawings}</div>'


def _waiting_chart_html(job_index: int) -> str:
    """Past drawings as a distribution, with a marker that walks along it.

    Every bit of movement here is CSS. While a picture is being drawn the
    script is inside a network call and sends the browser nothing at all, so a
    bar that lights every five seconds has to be a keyframe with a delay per
    bar; anything that asks Python for the time would sit frozen with the rest
    of the page. A bar ahead of the marker is an empty outline, the way a shape
    on an uncoloured page is, and fills in as the marker reaches it.

    Every keyframe name carries the picture's index. The markup is otherwise
    identical between pictures of a batch, so the browser would reuse the old
    animation timeline and picture two would open with its chart already
    coloured in and its "taking a while" note already showing.
    """

    # Drawn in pencil and then traced, a page of a real person takes twice as
    # long, so it is measured against its own kind on an axis twice the length.
    traced = bool(st.session_state.get("generation_people"))
    step = TRACED_BUCKET_SECONDS if traced else BUCKET_SECONDS
    durations = recent_durations(load_timings(), traced=traced)
    counts = histogram(durations, bucket_seconds=step)
    heights = bar_heights(counts, tallest_px=104, floor_px=10)
    # Drawn even with nothing recorded: an empty axis with the marker walking
    # along it says more about whether anything is happening than a sentence
    # explaining that Doodle cannot say.
    slowest = max(durations) if durations else step * BUCKET_COUNT

    bars = "".join(
        f'<i style="--i:{index};height:{height}px"></i>'
        for index, height in enumerate(heights)
    )
    if not durations and traced:
        caption = (
            "Doodle draws real people in pencil first, then traces that into your "
            "page, so this takes two to three minutes."
        )
    elif not durations:
        caption = "Nothing drawn yet, so this one puts the first mark on the chart."
    elif len(durations) == 1:
        caption = (
            f"One drawing so far, which took {round(durations[0])} seconds, "
            "and where this one has got to."
        )
    else:
        caption = (
            f"Your last {len(durations)} drawings{' of real people' if traced else ''}, "
            "and where this one has got to."
        )

    css = stylesheet(
        "waiting_chart",
        I=job_index,
        SLOWEST=f"{slowest:.0f}",
        STEP=step,
        AXIS=step * BUCKET_COUNT,
    )
    halfway, end = (
        ("a minute and a half", "three minutes")
        if traced
        else ("45 seconds", "a minute and a half")
    )
    return (
        f"<style>{css}</style>"
        f'<div class="wait-hist" aria-hidden="true">'
        f'<div class="wait-hist__bars">{bars}</div>'
        f'<div class="wait-hist__rail"><div class="wait-hist__spark">\u2726</div></div>'
        f'<div class="wait-hist__axis"><span>straight away</span>'
        f"<span>{halfway}</span><span>{end}</span></div>"
        f"</div>"
        f'<div class="wait-hist__cap">{html.escape(caption)}</div>'
        f'<div class="wait-note wait-note--slow">This one is taking longer than '
        f"any of those. It is still going, and the screen will move on by "
        f"itself.</div>"
        f'<div class="wait-note wait-note--stuck">Doodle allows four minutes for '
        f"each attempt and then tries again, up to three attempts in all. It "
        f"will say what happened rather than sitting here.</div>"
    )


def render_waiting() -> None:
    use_style("waiting")
    render_nav_arrows(where="generate")
    st.markdown(logo_html("compact", centred=True), unsafe_allow_html=True)
    st.markdown(
        '<div class="drawing-title">Drawing your Doodle…</div>', unsafe_allow_html=True
    )
    st.markdown(_craft_tools_html(), unsafe_allow_html=True)
    safe_idea = html.escape(str(st.session_state.get("generation_idea", "")))
    st.markdown('<div class="drawing-label">Now drawing</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="drawing-idea">{safe_idea}</div>', unsafe_allow_html=True)

    is_demo = st.session_state.get("quick_mode") == "demo"

    if not is_demo:
        # Drawn one picture per script run rather than the whole batch in one
        # blocking call, so the page comes back to life between pictures with
        # a live count and a way to stop the rest — see plan_drawing
        # and draw_next_picture.
        jobs = st.session_state.get("generation_jobs") or []
        done = len(st.session_state.get("generation_collected") or [])
        total = len(jobs) if jobs else pictures_wanted()
        now = min(done + 1, total)
        progress = f"Drawing {now} of {total}"
        if (
            st.session_state.get("generation_pairing")
            if jobs
            else wants_grown_up_versions(quick_drawing_options(load_settings()))
        ):
            whose = "the children’s page" if now % 2 else "its grown-up version"
            progress += f": scene {(now + 1) // 2}, {whose}"
        st.markdown(
            f'<div class="drawing-progress">{progress}</div>',
            unsafe_allow_html=True,
        )
        # Held empty until the picture call is about to start. The chart's
        # clock runs in the browser from the moment it appears, and the times
        # it compares against cover the picture call alone; drawn here, it
        # also counted the first picture's planning call, which once took a
        # minute and sent the chart off its end on a normal drawing.
        chart_slot = st.empty()
        waiting_provider_id = active_provider_id()
        waiting_spec = get_provider(waiting_provider_id)
        waiting_model = model_for(waiting_provider_id, waiting_spec, load_settings())
        st.caption(f"Drawing with {waiting_spec.label} · {waiting_model}")
        # Tucked behind a question mark rather than printed. It answers a
        # question a parent asks once and then knows the answer to for good,
        # and until they ask it, it is four lines of grey between the child's
        # own sentence and the button.
        with st.popover("", type="tertiary", icon=":material/help:", width="content"):
            st.markdown(
                "**If you stop now**\n\nA picture already sent to be drawn "
                "finishes and is charged regardless. Stopping only cancels the "
                "ones after it, and takes you straight to whatever is already "
                "drawn."
            )
        if st.button(
            "Stop drawing",
            key="stop_drawing",
            width="stretch",
            icon=":material/stop_circle:",
        ):
            st.session_state.generation_stop_requested = True
        # A plain flag rather than reading the button's own return value a
        # run later: a request already sent for the picture in flight keeps
        # running to completion regardless, so the moment that matters is
        # checked here, before the next one is ever started, not only on
        # the one run that happens to see the click itself.
        if st.session_state.get("generation_stop_requested"):
            stop_drawing()
            st.rerun()
            return

    try:
        idea = idea_being_drawn()
        if is_demo:
            # No elapsed clock: this reads a picture off the disk.
            with st.spinner("Opening the sample picture…"):
                draw_sample(idea)
            st.session_state.screen = "result"
        else:
            if not st.session_state.get("generation_jobs"):
                # Its own spinner because planning several alternatives makes a
                # text-model call of its own, and it happens before the drawing
                # spinner exists — so the first thing a parent waited through
                # was the only part of the screen with nothing moving on it.
                with st.spinner("Working out what to draw…", show_time=True):
                    plan_drawing(idea)
            jobs = st.session_state.generation_jobs
            job_index = len(st.session_state.generation_collected)
            chart_slot.markdown(_waiting_chart_html(job_index), unsafe_allow_html=True)
            # show_time is Streamlit's own elapsed counter, driven by the
            # browser's clock rather than by Python, so it keeps ticking for
            # the whole blocked call. The screen rebuilds between pictures, so
            # it reads this picture rather than the batch.
            try:
                with st.spinner("Drawing the lines…", show_time=True):
                    artwork = draw_next_picture(job_index)
            except (GeneratorError, ValueError) as exc:
                if not jobs[job_index].get("pair_partner"):
                    raise
                # Its scene is already drawn, and the scenes after it do not
                # depend on it, so one refusal must not cost the rest.
                artwork = None
                model_watch.record_problem(
                    "grown-up",
                    f"The grown-up version of scene {job_index // 2 + 1} could not "
                    "be drawn.",
                    exc,
                    active_provider_id(),
                )
            st.session_state.generation_collected = [
                *st.session_state.generation_collected,
                artwork,
            ]
            if len(st.session_state.generation_collected) >= len(jobs):
                finish_drawing()
    except GeneratorError as exc:
        if not is_demo and keep_partial_batch_progress(str(exc)):
            st.rerun()
            return
        if not is_demo:
            clear_plan()
        route_generation_failure(exc)
        st.rerun()
        return
    except ValueError as exc:
        if not is_demo and keep_partial_batch_progress(str(exc)):
            st.rerun()
            return
        if not is_demo:
            clear_plan()
        route_generation_value_error(exc)
        st.rerun()
        return
    st.rerun()
