"""What one visit to Doodle remembers, and the guard on paid buttons."""

from __future__ import annotations

import uuid
from contextlib import contextmanager

import streamlit as st

from colouring_factory import model_watch
from colouring_factory.providers import DEFAULT_PROVIDER


def drawing_already_in_flight(flag_key: str) -> bool:
    """Whether a paid call under this key is already running.

    Streamlit can queue a click made while that same control's previous
    press is still blocked in a network call, and replay it the moment the
    call returns — which used to buy a second picture from one press.
    Callers check this before starting work and skip the click outright
    when it is already true.
    """

    return bool(st.session_state.get(flag_key))


@contextmanager
def mark_in_flight(flag_key: str):
    """Flags a paid call as running for the width of the call.

    Always cleared on the way out, success or exception, so a call that
    fails leaves its control pressable again rather than wedged shut for
    the rest of the session.
    """

    st.session_state[flag_key] = True
    try:
        yield
    finally:
        st.session_state[flag_key] = False


def initialise_state() -> None:
    defaults = {
        "screen": "home",
        "home_prompt": "",
        "home_error": "",
        "home_error_code": "",
        "generation_idea": "",
        "candidates": [],
        "current_raw": None,
        "current_metadata": {},
        "current_title": "",
        "current_doodle_id": "",
        "pdf_bytes": None,
        "pdf_filename": "doodle.pdf",
        "pdf_summary": "",
        "pdf_signature": "",
        "ws_sheet": None,
        "character_notice": "",
        "character_duplicate_notice": "",
        "history_shown": 24,
        "pending_clear_history": False,
        # The picker's ticks live here rather than in per-character widget keys.
        # Streamlit garbage-collects a widget key the moment its widget is not
        # rendered, so ticking someone, visiting this screen and coming back
        # would silently lose every tick.
        "chosen_characters": [],
        "pending_character_delete": "",
        "quick_processed": None,
        "quick_pdf": None,
        "pair_raw": None,
        "pair_processed": None,
        "pair_pdf": None,
        "badge_previews": {},
        "colour_previews": {},
        # One per sheet since 2026-08-31 — showing_colours_result and
        # showing_colours_grown_up — so a pair can be looked at one sheet
        # coloured and the other in outline. Declared here as the default
        # both derive from.
        "showing_colours_result": False,
        "showing_colours_grown_up": False,
        "session_provider_keys": {},
        "provider_choice": DEFAULT_PROVIDER,
        "connect_return": "generate",
        "connect_replace": False,
        "connection_error": None,
        "pending_remember_key": True,
        "pending_provider": "",
        "quick_mode": "ai",
        "generation_nonce": 0,
        # A batch in progress on the generate screen: which pictures remain
        # to be drawn, and what has been drawn of them so far. Reset to
        # empty whenever a batch finishes, is stopped, or fails — see
        # clear_plan — so a fresh visit never continues a stale
        # one left over from an earlier idea.
        "generation_jobs": [],
        "generation_collected": [],
        "generation_uses_references": False,
        "generation_references": (),
        "generation_chosen_ids": [],
        "generation_pairing": False,
        "generation_random_seed_base": 0,
        "generation_stop_requested": False,
        # Read and cleared at the top of the result screen: a failure that
        # still kept what had already been drawn (unlike a stop, which the
        # parent already knows they pressed) needs to say what happened.
        "generation_notice": "",
        "doodle_versions": (),
        "current_version": 0,
        # A picture dragged onto the page. It holds prepared bytes, the sha256
        # of the upload it came from so the same file is adopted once rather
        # than on every rerun, and the one-line description a vision model
        # drafted from it. The nonce is in the uploader's own key: Streamlit
        # refuses an assignment to a widget key from the script body once the
        # widget exists, so emptying the well means giving it a new key.
        "dropped_picture": None,
        "dropped_picture_hash": "",
        "dropped_picture_appearance": "",
        "dropped_picture_name": "",
        # False between a drop and the run that asks what is in the picture,
        # which is one run later so the thumbnail appears without waiting on a
        # network call. True once asked, whether or not the asking worked.
        "dropped_picture_described": False,
        "drop_well_nonce": 0,
        # Back and Forward: the trail of places visited this session (see
        # colouring_factory/navigation.py), the one-shot script the bar's
        # arrows queue for the browser, and a stamp for this session so the
        # tab, which outlives a session, never mistakes an earlier session's
        # steps for this one's.
        "nav_trail": None,
        "nav_script": None,
        "nav_count": 0,
        "nav_session": uuid.uuid4().hex[:6],
        # Faults from this moment on belong to what is on screen now; see
        # _new_problems. Moved on each time something new is started.
        "problems_from": model_watch.now(),
        "models_checked": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # Upgrade sessions created by the earlier boolean-based prototype.
    if st.session_state.get("studio_open") and st.session_state.get("screen") == "home":
        st.session_state.screen = "studio"


def open_finished_artwork_in_studio() -> None:
    """Artwork already in a new session, put there by a test or a restored
    session, opens in Doodle Studio.

    Only on a session's first run: after that a doodle in memory is simply the
    one being worked on, and Back to the homepage has to show the homepage.
    """

    if (
        st.session_state.nav_trail is None
        and st.session_state.current_raw is not None
        and st.session_state.screen == "home"
        and not st.session_state.home_prompt
    ):
        st.session_state.screen = "studio"
