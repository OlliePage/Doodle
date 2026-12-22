"""The picture on screen: how it is cleaned, kept and made printable."""

from __future__ import annotations

import re
from collections.abc import Sequence

import streamlit as st

from colouring_factory import history
from colouring_factory.image_processing import (
    normalise_line_art,
    tidy_shaded_art,
    tidy_traced_art,
)
from colouring_factory.models import (
    FullPageConfig,
    GeneratedArtwork,
    ProcessingOptions,
)
from colouring_factory.pdf_export import create_full_page_pdf
from colouring_factory.prompts import DEFAULT_STYLE, STYLE_PRESETS
from colouring_factory.storage import attach_pair, has_doodle, record_doodle


def clear_current_doodle() -> None:
    """Forget the doodle on screen, and everything built from it.

    Shared by New doodle and by deleting the doodle on screen from History: a
    deleted doodle left in memory came straight back, recorded again, the next
    time the result screen was shown.
    """

    st.session_state.candidates = []
    st.session_state.current_raw = None
    st.session_state.current_metadata = {}
    st.session_state.current_title = ""
    st.session_state.current_doodle_id = ""
    st.session_state.pdf_bytes = None
    st.session_state.pdf_summary = ""
    st.session_state.pdf_signature = ""
    st.session_state.ws_sheet = None
    st.session_state.quick_processed = None
    st.session_state.quick_pdf = None
    st.session_state.pair_raw = None
    st.session_state.pair_processed = None
    st.session_state.pair_pdf = None
    # A chain left behind points the change box at the previous picture, so a
    # refinement quietly edits a doodle that is no longer on screen.
    st.session_state.doodle_versions = ()
    st.session_state.current_version = 0


@st.cache_data(show_spinner=False)
def cached_process(raw: bytes, options: ProcessingOptions) -> bytes:
    return normalise_line_art(raw, options)


@st.cache_data(show_spinner=False)
def _cached_shaded(raw: bytes) -> bytes:
    return tidy_shaded_art(raw)


@st.cache_data(show_spinner=False)
def _cached_traced(raw: bytes) -> bytes:
    return tidy_traced_art(raw)


def _drawn_style(metadata: dict | None) -> str:
    """The style a doodle was drawn in, or nothing for one drawn before the
    style was recorded, or never drawn by Doodle at all."""

    return str(((metadata or {}).get("generation") or {}).get("style") or "")


def is_shaded(metadata: dict | None) -> bool:
    """Whether the greys in a doodle are the drawing, not something to clean."""

    preset = STYLE_PRESETS.get(_drawn_style(metadata))
    return preset is not None and preset.shaded


def is_traced(metadata: dict | None) -> bool:
    """Whether a doodle was traced from pencil, so its faces hang on fine lines."""

    return bool(((metadata or {}).get("generation") or {}).get("traced"))


def _is_pair_traced(metadata: dict | None) -> bool:
    """The same for the grown-up sheet beside it, which a change leaves alone."""

    generation = (metadata or {}).get("generation") or {}
    return bool(generation.get("pair_traced", generation.get("traced")))


def with_tracing(metadata: dict, *, traced: bool) -> dict:
    """The metadata for another version of the same doodle."""

    return {
        **metadata,
        "generation": {
            **(metadata.get("generation") or {}),
            "traced": traced,
            "pair_traced": _is_pair_traced(metadata),
        },
    }


def style_for_change(saved_style: str) -> str:
    """The style to redraw the current doodle in: its own, whatever the
    homepage is set to now. An outline page must not come back shaded because
    the last thing drawn was a pencil picture, or the other way about."""

    drawn = _drawn_style(st.session_state.get("current_metadata"))
    if drawn in STYLE_PRESETS:
        return drawn
    return DEFAULT_STYLE if STYLE_PRESETS[saved_style].shaded else saved_style


def set_current_artwork(
    raw: bytes, *, title: str, metadata: dict, doodle_id: str | None = None
) -> None:
    st.session_state.current_raw = raw
    st.session_state.current_title = title
    st.session_state.current_metadata = metadata
    st.session_state.pdf_bytes = None
    st.session_state.pdf_summary = ""
    # Every route that puts a picture on screen passes through here, so this
    # is the one place that needs to record it. Reopening an entry passes its
    # id straight in, so reopening never writes a duplicate; every other
    # caller leaves it unset and gets a fresh (or reused, by raw bytes) entry.
    if doodle_id is None:
        doodle_id = record_doodle(
            raw_image=raw,
            processed_image=clean_picture(raw, metadata),
            title=title or "Doodle",
            metadata=metadata,
        )
    st.session_state.current_doodle_id = doodle_id


def current_doodle_id() -> str:
    """The id every favourite control acts on.

    A test or a restored session can plant current_raw in session state
    directly, without ever going through set_current_artwork, leaving no id
    behind; and the folder behind a good id can be removed outside the app,
    which once made the heart crash writing to a folder that had gone.
    Recording it here, the moment something needs it, keeps both gaps in one
    place rather than in every caller.
    """

    if st.session_state.current_raw is None:
        return ""
    if not has_doodle(str(st.session_state.get("current_doodle_id", ""))):
        set_current_artwork(
            st.session_state.current_raw,
            title=st.session_state.current_title,
            metadata=st.session_state.current_metadata,
        )
    return str(st.session_state.current_doodle_id)


def slug(text: str, fallback: str = "doodle") -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return value[:64] or fallback


def start_version_chain(artwork) -> None:
    st.session_state.doodle_versions = history.start(artwork)
    st.session_state.current_version = 0


def adopt_artwork(
    artwork: GeneratedArtwork, idea: str, *, characters: Sequence[str] = ()
) -> None:
    """Make one generated picture the current doodle, starting its history.

    `characters` is who the picture was actually drawn with, stamped here
    rather than trusted to already be on artwork.metadata: this is the one
    function every adoption path shares, so it is the one place a cast
    cannot be silently dropped by a caller that forgets to carry it
    forward. A badge redraw used to lose the cast this way on its very
    first press, because the fresh artwork it adopted carried the
    provider's own metadata, not the characters key the previous picture
    had recorded.
    """

    set_current_artwork(
        artwork.image_bytes,
        title=idea,
        metadata={
            "source": artwork.provider,
            "concept": idea,
            "prompt": artwork.prompt,
            "model": artwork.model,
            "generation": {**artwork.metadata, "characters": list(characters)},
        },
    )
    start_version_chain(artwork)


def clean_picture(raw: bytes, metadata: dict | None) -> bytes:
    """The same cleaning pass the result screen shows, cached by content.

    Shared with recording: a newly recorded entry's processed.png is this
    same call, so drawing one costs nothing extra and reopening it later
    shows exactly what the result screen showed at the time.
    """

    if is_shaded(metadata):
        return _cached_shaded(raw)
    if is_traced(metadata):
        return _cached_traced(raw)
    # Only what differs from the tuned defaults. A copied number here once
    # undid the threshold set everywhere else.
    return cached_process(raw, ProcessingOptions(despeckle_size=3))


A4_SHEET = FullPageConfig(
    page_width_mm=210.0,
    page_height_mm=297.0,
    margin_mm=12.0,
    caption="",
    caption_font_size_pt=17.0,
    caption_area_mm=27.0,
)


def prepare_outputs() -> None:
    """Clean the current picture and build its A4 PDF."""

    processed = clean_picture(
        st.session_state.current_raw, st.session_state.current_metadata
    )
    st.session_state.quick_processed = processed
    st.session_state.quick_pdf = create_full_page_pdf(processed, A4_SHEET)


def prepare_pair_outputs() -> None:
    """Clean the grown-up sheet, gently, and build its A4 PDF.

    The despeckle pass that tidies stray pixels out of a toddler drawing eats
    the fine pattern work a grown-up sheet exists for, and thickening lines
    closes its smallest regions up altogether. Both are turned down here.
    """

    raw = st.session_state.get("pair_raw")
    if not raw:
        st.session_state.pair_processed = None
        st.session_state.pair_pdf = None
        return

    processed = (
        _cached_traced(raw)
        if _is_pair_traced(st.session_state.current_metadata)
        else cached_process(raw, ProcessingOptions(despeckle_size=1))
    )
    st.session_state.pair_processed = processed
    st.session_state.pair_pdf = create_full_page_pdf(processed, A4_SHEET)

    doodle_id = current_doodle_id()
    if doodle_id:
        attach_pair(doodle_id, raw_image=raw, processed_image=processed)
