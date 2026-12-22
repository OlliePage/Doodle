"""Back and Forward, in step with the browser's own buttons."""

from __future__ import annotations

from urllib.parse import parse_qs

import streamlit as st

from colouring_factory.browser_history import LISTENER_JS, step_script
from colouring_factory.navigation import DETOURS, Trail, place_from_address
from interface.artwork import current_doodle_id
from interface.drawing import stop_drawing
from interface.library import open_doodle

# Back and Forward. How this fits together, and why it is not built on
# Streamlit's own pages (each move there writes two browser-history entries, so
# the browser's Back needed pressing twice), is in
# docs/superpowers/specs/2026-09-12-history-favourites-navigation-design.md.


def _place_now() -> tuple[str, str]:
    screen = str(st.session_state.screen)
    return screen, (
        current_doodle_id() if screen in {"result", "wordsearch_result"} else ""
    )


def _address(search: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(search.lstrip("?")).items()}


def _show_stop(trail: Trail) -> Trail:
    """Put the app where the trail's current stop says it was.

    Returns the trail, with that stop rewritten when it cannot be shown.
    """

    stop = trail.here
    if stop.screen in {
        "result",
        "wordsearch_result",
    } and stop.doodle != st.session_state.get("current_doodle_id"):
        # Going back to a doodle that is no longer the one in memory, most
        # often after New doodle emptied the screen: it comes back from
        # History. Deleted since, there is nothing to show, so the homepage,
        # written into that stop rather than added as a new one (see
        # Trail.replace_here): a new stop dropped the way forward, and the
        # browser then stepped back onto a step the trail had forgotten.
        if not stop.doodle or not open_doodle(stop.doodle):
            st.session_state.screen = "home"
            return trail.replace_here("home")
        # open_doodle chose the screen: a word search reopens on its own.
        st.session_state.connection_error = None
        return trail
    st.session_state.screen = stop.screen
    st.session_state.connection_error = None
    return trail


def _queue_browser_step(direction: str) -> None:
    st.session_state.nav_count = int(st.session_state.nav_count) + 1
    st.session_state.nav_script = step_script(
        direction, f"{st.session_state.nav_session}.{st.session_state.nav_count}"
    )


def _stop_drawing_for_back() -> bool:
    """Leaving the drawing screen by any Back is exactly Stop.

    True when pictures were already drawn: Stop lands on them, because they
    were paid for. Back used to walk away from them instead, back to where the
    drawing was asked from, keeping only the first in History.
    """

    drawn = bool(st.session_state.get("generation_collected"))
    stop_drawing()
    return drawn


def _step_back() -> None:
    trail = st.session_state.nav_trail
    if st.session_state.screen == "generate" and _stop_drawing_for_back():
        return
    if st.session_state.screen in DETOURS:
        # The drawing and connection screens are not stops of their own, so
        # Back returns to the stop they were reached from. The browser's
        # address never left it, so the browser is not asked to move.
        st.session_state.nav_trail = _show_stop(trail)
        return
    if not trail.can_go_back:
        return
    st.session_state.nav_trail = _show_stop(trail.back())
    _queue_browser_step("back")


def _step_forward() -> None:
    trail = st.session_state.nav_trail
    if st.session_state.screen in DETOURS or not trail.can_go_forward:
        return
    st.session_state.nav_trail = _show_stop(trail.forward())
    _queue_browser_step("forward")


def render_nav_arrows(*, where: str) -> None:
    """Back and Forward, the same pair at the top of every screen.

    Back buttons used to be dotted about, one per screen and each with its
    own idea of where it led, while the browser's own Back did nothing. These
    and the browser's buttons now walk the same trail.
    """

    trail = st.session_state.get("nav_trail")
    on_detour = st.session_state.screen in DETOURS
    with st.container(horizontal=True, key=f"doodle-nav-{where}"):
        st.button(
            "Back",
            key=f"nav_back_{where}",
            icon=":material/arrow_back:",
            type="tertiary",
            disabled=not (on_detour or (trail is not None and trail.can_go_back)),
            on_click=_step_back,
        )
        st.button(
            "Forward",
            key=f"nav_forward_{where}",
            icon=":material/arrow_forward:",
            type="tertiary",
            disabled=on_detour or trail is None or not trail.can_go_forward,
            on_click=_step_forward,
        )


def sync_navigation() -> None:
    """Keep the trail, the screen and the browser's address in step, once a run."""

    trail = st.session_state.nav_trail
    if trail is None:
        address = st.query_params.to_dict()
        # A fresh page load, from a refresh or a bookmark, arrives with only
        # the address to go on. A test or a restored session that already put
        # the app somewhere keeps that.
        if st.session_state.screen == "home" and "screen" in address:
            screen, doodle = place_from_address(address)
            _show_stop(
                Trail.start(screen, doodle, session=st.session_state.nav_session)
            )
        screen, doodle = _place_now()
        if screen in DETOURS:
            screen, doodle = "home", ""
        trail = Trail.start(
            screen,
            doodle,
            session=st.session_state.nav_session,
            token=address.get("step", ""),
        )

    # Registered on every run, which Streamlit accepts silently because the
    # definition never changes. Registered once, when this file is first read,
    # it would belong to whichever server or test happened to read it.
    browser_history = st.components.v2.component(
        "doodle_browser_history", js=LISTENER_JS
    )
    moved = browser_history(
        key="doodle_browser_history", on_moved_change=lambda: None
    ).moved
    if moved is not None:
        # The browser's own Back or Forward. The trail follows the browser
        # either way; leaving a drawing is Stop, the same as the arrow's Back,
        # and pictures already drawn stay on screen and become a new stop
        # below, after wherever the browser now is.
        trail = trail.arrive(_address(moved))
        if not (st.session_state.screen == "generate" and _stop_drawing_for_back()):
            trail = _show_stop(trail)

    screen, doodle = _place_now()
    if screen not in DETOURS and (screen, doodle) != (
        trail.here.screen,
        trail.here.doodle,
    ):
        trail = trail.go(screen, doodle)
        st.query_params.from_dict(trail.address())
    st.session_state.nav_trail = trail

    if st.session_state.nav_script:
        st.html(st.session_state.nav_script, unsafe_allow_javascript=True)
        st.session_state.nav_script = None
