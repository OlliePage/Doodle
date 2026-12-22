from __future__ import annotations

import html
import hashlib
import json
import random
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import date, datetime
from io import BytesIO
from typing import NamedTuple
from urllib.parse import parse_qs

import streamlit as st
from PIL import Image, ImageOps

from colouring_factory.appearance import (
    describe_appearance,
    locate_faces,
    whats_in_the_way,
)
from colouring_factory.badge_preview import render_badge_preview
from colouring_factory.browser_drop import (
    DROP_EXTENSIONS,
    drop_overlay_html,
)
from colouring_factory.browser_history import LISTENER_JS, step_script
from colouring_factory.browser_print import print_trigger_html
from colouring_factory.calibration import profile_from_measurements
from colouring_factory.characters import (
    CHARACTER_KINDS,
    DETAIL_FIELDS,
    MAX_PHOTOS,
    Character,
    character_portrait_mtime,
    character_brief,
    characters_signature,
    compose_brief,
    delete_character,
    list_characters,
    load_character_image,
    load_character_faces,
    load_character_photos,
    load_character_portrait,
    load_character_sheets,
    note_photo_check,
    resolve_cast,
    save_character,
    toggle_chosen,
    update_character,
    update_character_photos,
    update_character_portrait,
)
from colouring_factory.demo import assets_directory, list_demo_artwork
from colouring_factory.credentials import (
    delete_provider_key,
    mask_key,
    resolve_provider_key,
    save_provider_key,
)
from colouring_factory.generators import (
    GeneratorError,
    check_provider_connection,
    generate_with_provider,
    list_image_models,
    refine_with_provider,
)
from colouring_factory import history, model_watch
from colouring_factory.navigation import DETOURS, Trail, place_from_address
from colouring_factory.guidance import guidance_for
from colouring_factory.wordsearch import (
    PRESETS as WORD_SEARCH_PRESETS,
    WordSearchSettings,
    build_puzzle,
    parse_word_input,
    seed_that_fits,
    smallest_grid_that_fits,
)
from colouring_factory.wordsearch_clues import clue_pictures
from colouring_factory.wordsearch_pdf import create_wordsearch_pdf, preview_png
from colouring_factory.wordsearch_words import (
    meanings_for_sheet,
    title_for_sheet,
    words_for_topic,
)
from colouring_factory.timings import (
    BUCKET_COUNT,
    BUCKET_SECONDS,
    TRACED_BUCKET_SECONDS,
    bar_heights,
    histogram,
    load_timings,
    recent_durations,
    record_timing,
    settings_key,
)
from colouring_factory.sheets import cut_heads
from colouring_factory.version import build_label
from colouring_factory.faces import can_find_faces
from colouring_factory.photo_check import (
    GREAT,
    NO_HELP,
    USABLE,
    PhotoCheck,
    SetCheck,
    best_first,
    check_set,
    read_photo,
    with_a_look,
)
from colouring_factory.image_processing import (
    analyse_line_art,
    normalise_line_art,
    tidy_shaded_art,
    tidy_traced_art,
)
from colouring_factory.layouts import (
    compute_circle_sheet_plan,
    largest_margin_that_fits,
)
from colouring_factory.models import (
    CalibrationProfile,
    CircleSheetConfig,
    CustomPageConfig,
    FullPageConfig,
    GeneratedArtwork,
    ProcessingOptions,
)
from colouring_factory.pdf_export import (
    create_calibration_pdf,
    create_circle_sheet_pdf,
    create_custom_page_pdf,
    create_full_page_pdf,
)
from colouring_factory.photos import (
    MAX_ARTWORK_EDGE_PX,
    MAX_PHOTO_EDGE_PX,
    SMALL_PHOTO_EDGE_PX,
    face_close_up,
    photo_size,
    prepare_photo,
)
from colouring_factory.preview import render_pdf_preview
from colouring_factory.providers import (
    DEFAULT_PROVIDER,
    PROVIDERS,
    ProviderSpec,
    get_provider,
    provider_id_from_label,
)
from colouring_factory.prompts import (
    DEFAULT_STYLE,
    PENCIL_STYLE,
    STYLE_PRESETS,
    build_caricature_prompt,
    DEFAULT_PORTRAIT_EXPRESSION,
    PORTRAIT_EXPRESSIONS,
    build_angle_sheet_prompt,
    build_character_portrait_prompt,
    build_expression_sheet_prompt,
    build_paired_sheet_prompt,
    build_traced_page_prompt,
    build_traced_portrait_prompt,
    build_character_scene_prompt,
    build_colouring_prompt,
    build_colour_suggestion_prompt,
    build_refinement_prompt,
)
from colouring_factory.variations import (
    build_variation_briefs,
    split_pairing_results,
    stage_scenes,
)
from colouring_factory.storage import (
    GROWN_UP_LEVEL,
    QUICK_AGE_CHOICES,
    QUICK_ALTERNATIVE_CHOICES,
    QUICK_STYLE_CHOICES,
    attach_pair,
    clear_history_keep_favourites,
    data_root,
    delete_library_item,
    has_doodle,
    is_favourite,
    is_favourite_id,
    list_library_items,
    load_doodle,
    load_settings,
    quick_drawing_options,
    record_doodle,
    save_settings,
    set_favourite,
    update_doodle,
)

# Low quality renders fine detail such as a hat brim in pale grey that the
# black/white pass then breaks into a dotted line. Medium produces fewer of
# those strokes in the first place.
DEFAULT_QUALITY = "medium"
PORTRAIT_QUALITY = "high"
# Scenes with saved characters too: at medium the faces came back as a
# stock cartoon child (Ollie, 2 December 2026).
CAST_SCENE_QUALITY = "high"


def _drawing_already_in_flight(flag_key: str) -> bool:
    """Whether a paid call under this key is already running.

    Streamlit can queue a click made while that same control's previous
    press is still blocked in a network call, and replay it the moment the
    call returns — which used to buy a second picture from one press.
    Callers check this before starting work and skip the click outright
    when it is already true.
    """

    return bool(st.session_state.get(flag_key))


@contextmanager
def _mark_in_flight(flag_key: str):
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


st.set_page_config(
    page_title="Doodle",
    page_icon="✏️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      :root {
        --doodle-ink: #171717;
        --doodle-muted: #676b70;
        --doodle-line: #e1e4e8;
        --doodle-soft: #f7f7f8;
        --doodle-primary: #4f46e5;
      }

      #MainMenu, footer {visibility: hidden;}
      [data-testid="stDecoration"] {display: none;}
      .block-container,
      [data-testid="stMainBlockContainer"] {
        /* Wide enough to stand a children's sheet beside a grown-up one at a
           size worth looking at. The page config has always said layout="wide";
           this was the rule quietly narrowing it back to one long column. */
        max-width: 1520px;
        padding-top: 5rem;
        padding-bottom: 3rem;
        overflow: visible;
      }
      [data-testid="stSidebar"] .block-container {padding-top: 2rem;}
      .small-muted {color: var(--doodle-muted); font-size: 0.88rem;}
      .step-label {
        font-weight: 760;
        letter-spacing: .055em;
        text-transform: uppercase;
        font-size: .73rem;
        color: #73777d;
        margin-top: .6rem;
      }
      .geometry-box {
        border: 1px solid var(--doodle-line);
        border-radius: 1rem;
        padding: .9rem 1rem;
        margin-top: .6rem;
        background: #fff;
      }
      .studio-subtitle {
        color: var(--doodle-muted);
        font-size: .98rem;
        margin: .1rem 0 1.25rem;
      }
      .doodle-logo {
        position: relative;
        display: table;
        overflow: visible;
        color: var(--doodle-ink);
        font-family: "Arial Rounded MT Bold", "Trebuchet MS", "Avenir Next", sans-serif;
        font-weight: 900;
        line-height: 1.08;
        letter-spacing: -.105em;
        white-space: nowrap;
        user-select: none;
        padding: .12em .04em .08em 0;
      }
      .doodle-logo--hero {
        margin: 0 auto 2.35rem;
        font-size: clamp(4.9rem, 12vw, 8.15rem);
        padding-right: .16em;
      }
      .doodle-logo--compact {
        margin: 0 0 .25rem;
        font-size: 2.35rem;
        padding-right: .16em;
      }
      .doodle-logo--centred {
        margin-left: auto;
        margin-right: auto;
      }
      .doodle-letter {
        position: relative;
        display: inline-block;
        -webkit-text-stroke: .012em rgba(20, 20, 20, .13);
        text-shadow: 0 .035em 0 rgba(20, 20, 20, .08);
      }
      .doodle-letter--1 {color: #4f46e5; transform: rotate(-4deg) translateY(.01em);}
      .doodle-letter--2 {color: #f45b69; transform: rotate(3deg) translateY(-.025em);}
      .doodle-letter--3 {color: #f5a623; transform: rotate(-2deg) translateY(.018em);}
      .doodle-letter--4 {color: #16a085; transform: rotate(3deg) translateY(-.005em);}
      .doodle-letter--5 {color: #8b5cf6; transform: rotate(-3deg) translateY(.025em);}
      .doodle-letter--6 {color: #0ea5e9; transform: rotate(2deg) translateY(-.018em);}
      .doodle-logo__spark {
        position: absolute;
        right: -.08em;
        top: -.12em;
        color: #f5a623;
        font-family: Georgia, serif;
        font-size: .22em;
        letter-spacing: 0;
        transform: rotate(12deg);
      }
      .doodle-logo--hero::after {
        content: "";
        display: block;
        width: 73%;
        height: .11em;
        margin: .1em auto 0;
        border-top: .055em solid #202124;
        border-radius: 50%;
        transform: rotate(-1.5deg);
      }
      div[data-testid="stButton"] > button,
      div[data-testid="stDownloadButton"] > button,
      div[data-testid="stLinkButton"] > a {
        min-height: 2.75rem;
        border-radius: 999px;
      }
      div[data-testid="stButton"] > button:focus-visible,
      div[data-testid="stDownloadButton"] > button:focus-visible,
      div[data-testid="stLinkButton"] > a:focus-visible {
        outline: 3px solid rgba(79, 70, 229, .24);
        outline-offset: 2px;
      }
      .stTabs [data-baseweb="tab-list"] {gap: .35rem;}
      .stTabs [data-baseweb="tab"] {border-radius: 999px; padding-left: 1rem; padding-right: 1rem;}
      .stTabs [aria-selected="true"] {background: var(--doodle-soft);}
      @media (max-width: 640px) {
        .block-container, [data-testid="stMainBlockContainer"] {
          padding-top: 2rem;
          padding-left: 1rem;
          padding-right: 1rem;
        }
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# Rendered here rather than at the end of the script: three st.stop() calls
# below mean the end is often never reached. Fixed positioning makes the
# element's place in the document irrelevant to where it appears.
st.html(
    f"""
    <style>
      /* Selectable on purpose. The badge exists so two people can confirm
         they are running the same code, which means reading it out is not
         enough — it has to be copyable. One click takes the whole label. */
      .doodle-build {{
        position: fixed;
        right: .4rem;
        bottom: .15rem;
        z-index: 1000;
        padding: .35rem .5rem;
        font-size: .7rem;
        font-variant-numeric: tabular-nums;
        color: var(--doodle-muted, #676b70);
        opacity: .55;
        cursor: text;
        -webkit-user-select: all;
        user-select: all;
        transition: opacity .15s ease;
      }}
      .doodle-build:hover {{
        opacity: 1;
      }}
    </style>
    <div class="doodle-build">{build_label()}</div>
    """
)

# The whole-page drop target, rendered once for the same reason the build badge
# is: the st.stop() calls below mean the end of the script is often never
# reached, and the overlay is fixed-position so where it appears in the
# document does not matter.
#
# This payload never varies. Streamlit reuses the DOM node for an unchanged
# st.html block and never re-inserts the script, so exactly one overlay and one
# set of window listeners exist for the life of the page. Passing anything
# per-screen, per-provider or per-session in here would remount the block on
# every rerun and stack them up.
st.html(drop_overlay_html(), unsafe_allow_javascript=True)


def _doodle_logo(mode: str = "compact", *, centred: bool = False) -> str:
    centred_class = " doodle-logo--centred" if centred else ""
    return f"""
    <div class="doodle-logo doodle-logo--{mode}{centred_class}" aria-label="Doodle">
      <span class="doodle-letter doodle-letter--1">D</span>
      <span class="doodle-letter doodle-letter--2">o</span>
      <span class="doodle-letter doodle-letter--3">o</span>
      <span class="doodle-letter doodle-letter--4">d</span>
      <span class="doodle-letter doodle-letter--5">l</span>
      <span class="doodle-letter doodle-letter--6">e</span>
      <span class="doodle-logo__spark">✦</span>
    </div>
    """


def _initialise_state() -> None:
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
        # _clear_generation_plan — so a fresh visit never continues a stale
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


_initialise_state()


def _active_provider_id() -> str:
    configured = str(load_settings().get("image_provider", DEFAULT_PROVIDER)).lower()
    return configured if configured in PROVIDERS else DEFAULT_PROVIDER


def _set_active_provider(provider_id: str) -> None:
    provider = provider_id if provider_id in PROVIDERS else DEFAULT_PROVIDER
    settings = load_settings()
    settings["image_provider"] = provider
    save_settings(settings)
    st.session_state.provider_choice = provider


def _provider_key(provider_id: str | None = None) -> tuple[str, str]:
    provider = provider_id or _active_provider_id()
    session_keys = st.session_state.get("session_provider_keys", {})
    return resolve_provider_key(provider, session_keys)


def _model_for(provider_id: str, spec, settings: dict) -> str:
    """Resolve the saved model choice, falling back when it is unset or stale.

    Was three copies of the same two lines, each of which a fourth generation
    site would otherwise have repeated a fourth time.
    """

    model = str(settings.get(f"{provider_id}_model", spec.default_model))
    return (
        model
        if model in _models_for(provider_id, spec, settings)
        else spec.default_model
    )


def _models_for(provider_id: str, spec, settings: dict) -> list[str]:
    """The models Doodle ships with, then any the parent has added by name.

    Added ones live in settings rather than in the code, so a model released
    after this version of Doodle can be used the day it appears.
    """

    added = [str(name) for name in settings.get(f"{provider_id}_added_models", [])]
    return list(dict.fromkeys([*spec.models, *added]))


def _add_model(provider_id: str, name: str) -> None:
    name = name.strip()
    if not name:
        return
    settings = load_settings()
    added = [str(item) for item in settings.get(f"{provider_id}_added_models", [])]
    if name not in get_provider(provider_id).models and name not in added:
        added.append(name)
    settings[f"{provider_id}_added_models"] = added
    settings[f"{provider_id}_model"] = name
    save_settings(settings)
    # The home page's model menu keeps its own value between reruns; dropping
    # it lets the menu pick up the model just added instead.
    st.session_state.pop(f"home_model_{provider_id}", None)


def _add_typed_model(provider_id: str) -> None:
    _add_model(provider_id, str(st.session_state.get("new_model_name", "")))
    # Clearing a widget's value is allowed here, in its own callback, and
    # refused anywhere after the widget has been drawn.
    st.session_state.new_model_name = ""


def _remove_added_model(provider_id: str, name: str) -> None:
    settings = load_settings()
    settings[f"{provider_id}_added_models"] = [
        str(item)
        for item in settings.get(f"{provider_id}_added_models", [])
        if str(item) != name
    ]
    if settings.get(f"{provider_id}_model") == name:
        settings[f"{provider_id}_model"] = get_provider(provider_id).default_model
    save_settings(settings)
    st.session_state.pop(f"home_model_{provider_id}", None)


def _choose_home_provider() -> None:
    _set_active_provider(provider_id_from_label(st.session_state.home_provider))


def _choose_home_model(provider_id: str) -> None:
    settings = load_settings()
    settings[f"{provider_id}_model"] = st.session_state[f"home_model_{provider_id}"]
    save_settings(settings)


def _render_home_model_picker() -> None:
    """The image model, named on the homepage's own line of settings.

    Providers retire models every few months, and the only place to see or
    change the model used to be the Studio sidebar, which this page hides.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    settings = load_settings()
    models = _models_for(provider_id, spec, settings)
    model = _model_for(provider_id, spec, settings)
    api_key, _source = _provider_key(provider_id)
    with st.popover(model, type="tertiary", icon=":material/brush:"):
        st.selectbox(
            "Image provider",
            [item.label for item in PROVIDERS.values()],
            index=list(PROVIDERS).index(provider_id),
            key="home_provider",
            on_change=_choose_home_provider,
        )
        st.selectbox(
            "Image model",
            models,
            index=models.index(model),
            key=f"home_model_{provider_id}",
            on_change=_choose_home_model,
            args=(provider_id,),
        )
        if not api_key:
            st.caption(
                f"{spec.label} is not connected yet. Open Doodle Studio to connect it."
            )
        _render_model_manager(provider_id, spec, api_key, model, boxed=False)


def _forget_shown_problems() -> None:
    st.session_state.problems_from = model_watch.now()


def _new_problems() -> list[dict[str, str]]:
    """What went wrong while making the thing now on screen, once each."""

    found = model_watch.problems(since=st.session_state.problems_from)
    return list({(p["what"], p["why"]): p for p in found}.values())


def _because(feature: str) -> str:
    """The reason to end a screen's own warning with, when one is known."""

    reasons = [p["why"] for p in _new_problems() if p["feature"] == feature]
    return f" {reasons[-1]}" if reasons else ""


def _render_new_problems(*, already_said: tuple[str, ...] = ()) -> None:
    lines = [
        f"{p['what']} {p['why']}"
        for p in _new_problems()
        if p["feature"] not in already_said
    ]
    if lines:
        st.warning("\n\n".join(lines), icon=":material/info:")


def _in_words(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _render_model_notice() -> None:
    """Say when a model Doodle uses is going, or has gone.

    Drawn last, because once a day it asks the provider first, and everything
    above is already on screen and usable by then.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    if not api_key:
        return
    if st.session_state.models_checked != (provider_id, date.today()):
        st.session_state.models_checked = (provider_id, date.today())
        model_watch.refresh(provider_id, api_key)

    settings = load_settings()
    model = _model_for(provider_id, spec, settings)
    drawing = model_watch.standing(provider_id, model)
    if drawing.gone or drawing.ends:
        if drawing.gone:
            said = (
                f"{spec.label} has withdrawn {model}, so Doodle cannot draw until "
                "you choose another model."
            )
        else:
            left = {0: "today", 1: "tomorrow"}.get(
                drawing.days_left, f"{drawing.days_left} days from now"
            )
            said = (
                f"{spec.label} will switch off {model}, which draws your pictures, "
                f"on {_in_words(drawing.ends)}, {left}. Choose a newer one and "
                "Doodle will use it from your next picture."
            )
        st.warning(said, icon=":material/event_busy:")
        newer = model_watch.replacements(provider_id, model)
        for column, name in zip(st.columns(max(len(newer), 1)), newer):
            column.button(
                f"Draw with {name}",
                key=f"model_switch_{name}",
                on_click=_add_model,
                args=(provider_id, name),
                width="stretch",
            )

    writer = spec.text_model
    if not writer:
        return
    in_use = model_watch.text_model_in_use(spec)
    writing = model_watch.standing(provider_id, writer)
    if model_watch.standing(provider_id, in_use).gone:
        st.warning(
            f"{spec.label} has withdrawn every model Doodle writes with. Titles, word "
            "lists and descriptions will be plain until Doodle is updated.",
            icon=":material/event_busy:",
        )
    elif in_use != writer and settings.get("text_backup_noted") != in_use:
        st.info(
            f"{spec.label} has withdrawn {writer}, which wrote titles, word lists and "
            f"descriptions. Doodle now uses {in_use} for them.",
            icon=":material/swap_horiz:",
        )
        st.button(
            "Hide this message",
            key="model_text_noted",
            on_click=_note_text_backup,
            args=(in_use,),
        )
    elif writing.ends and not writing.gone:
        st.info(
            f"{spec.label} will switch off {writer}, which writes titles, word lists "
            f"and descriptions, on {_in_words(writing.ends)}. Doodle will change to "
            f"{spec.text_backups[0]} by itself."
            if spec.text_backups
            else f"{spec.label} will switch off {writer}, which writes titles, word "
            f"lists and descriptions, on {_in_words(writing.ends)}.",
            icon=":material/event_busy:",
        )


def _note_text_backup(model: str) -> None:
    settings = load_settings()
    settings["text_backup_noted"] = model
    save_settings(settings)


def _render_problem_record(provider_id: str, spec) -> None:
    """The look-back: what Doodle did without, newest first."""

    with st.expander("Recent problems"):
        kept = model_watch.problems()[-10:]
        if not kept:
            st.caption("Nothing has gone wrong yet.")
        for problem in reversed(kept):
            when = datetime.fromisoformat(problem["at"]).astimezone()
            st.markdown(f"{problem['what']} {problem['why']}")
            st.caption(f"{_in_words(when.date())}, {when:%H:%M}")
        checked = model_watch.checked_on(provider_id)
        if checked:
            st.caption(
                f"{spec.label}'s end dates were last read on {_in_words(checked)}."
            )


def _find_new_models(provider_id: str, api_key: str) -> None:
    st.session_state.model_lookup_error = ""
    st.session_state.found_models = []
    try:
        listed = list_image_models(provider_id, api_key)
    except GeneratorError as exc:
        st.session_state.model_lookup_error = str(exc)
        return
    known = set(_models_for(provider_id, get_provider(provider_id), load_settings()))
    st.session_state.found_models = [name for name in listed if name not in known]
    st.session_state.found_models_checked = True


def _render_model_manager(
    provider_id: str, spec, api_key: str, model: str, *, boxed: bool = True
) -> None:
    """Bring in a model Doodle does not know about yet, without a code change."""

    settings = load_settings()
    added = [str(item) for item in settings.get(f"{provider_id}_added_models", [])]
    wrapper = st.expander("Use a newer model") if boxed else st.container()
    with wrapper:
        if not boxed:
            st.markdown("**Use a newer model**")
        st.caption(
            "Providers release new image models and retire old ones every few "
            "months. Add one by the name in its documentation and it becomes "
            "the model Doodle draws with."
        )
        st.link_button(
            f"Open {spec.label}'s model list",
            spec.docs_url,
            icon=":material/open_in_new:",
            width="stretch",
        )
        st.text_input("Model name", key="new_model_name", placeholder=model)
        st.button(
            "Add this model",
            key="add_model",
            width="stretch",
            on_click=_add_typed_model,
            args=(provider_id,),
        )
        if api_key and provider_id in {"openai", "google"}:
            st.button(
                f"Ask {spec.label} for new models",
                key="find_models",
                width="stretch",
                icon=":material/travel_explore:",
                on_click=_find_new_models,
                args=(provider_id, api_key),
            )
            if st.session_state.get("model_lookup_error"):
                st.error(st.session_state.model_lookup_error)
            found = st.session_state.get("found_models") or []
            for name in found:
                st.button(
                    f"Add {name}",
                    key=f"add_found_{name}",
                    width="stretch",
                    on_click=_add_model,
                    args=(provider_id, name),
                )
            if st.session_state.get("found_models_checked") and not found:
                st.caption("Doodle already lists every image model your key can use.")
        if model in added:
            st.button(
                f"Remove {model} from the list",
                key="remove_model",
                width="stretch",
                icon=":material/delete:",
                on_click=_remove_added_model,
                args=(provider_id, model),
            )


def _model_line(provider_label: str, model: str) -> str:
    """Which model drew this picture, so a parent can keep track of it as the
    providers retire one model for the next. Blank for the sample pictures and
    portraits, which no image model drew."""

    if not model or provider_label not in {spec.label for spec in PROVIDERS.values()}:
        return ""
    return f"Drawn with {provider_label} · {model}"


def _dropped_picture() -> bytes | None:
    """The prepared bytes of a picture dragged onto the page, if there is one."""

    return st.session_state.get("dropped_picture")


def _clear_dropped_picture() -> None:
    """Forget the dropped picture and empty the well that took it.

    The nonce is what empties the widget. Assigning to a file uploader's own
    session key from the script body raises once the widget has been
    instantiated, which it always has by the time a click is handled, so the
    well is given a fresh key instead and Streamlit builds an empty one.
    """

    st.session_state.dropped_picture = None
    st.session_state.dropped_picture_hash = ""
    st.session_state.dropped_picture_appearance = ""
    st.session_state.dropped_picture_name = ""
    st.session_state.dropped_picture_described = False
    st.session_state.drop_well_nonce = (
        int(st.session_state.get("drop_well_nonce", 0)) + 1
    )


@st.cache_data(show_spinner=False)
def _drop_thumbnail(raw: bytes) -> bytes:
    """A 64-pixel square of the dropped picture, for the prompt bar.

    Cached on the bytes themselves, the same content-addressed discipline
    _character_portrait already follows. Without it a 1536-pixel PNG would be
    re-encoded on every rerun to be drawn at 32 points.
    """

    with Image.open(BytesIO(raw)) as opened:
        square = ImageOps.fit(opened.convert("RGB"), (64, 64), Image.LANCZOS)
        buffer = BytesIO()
        square.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def _render_drop_well() -> None:
    """The hidden uploader a dragged picture is handed to.

    Injected JavaScript catches the drag anywhere on the page and forwards the
    file into this widget's own file input, so the bytes travel over
    Streamlit's upload endpoint and inherit the 200 MB ceiling in
    .streamlit/config.toml. Sending them back from a custom component instead
    would cap at the 25 MB Streamlit allows a widget to return, which is less
    than a phone photograph.

    It must not be rendered inside a form. A form holds its widgets back until
    its button is pressed, and a drop landing inside one stays invisible to
    Python until then; measured on 2026-08-31, eight seconds of polling saw
    nothing until the submit button was clicked.
    """

    with st.container(key="doodle-drop-well"):
        uploaded = st.file_uploader(
            "Drop a picture",
            type=list(DROP_EXTENSIONS),
            accept_multiple_files=False,
            key=f"drop_well_{int(st.session_state.get('drop_well_nonce', 0))}",
            label_visibility="collapsed",
        )
    if uploaded is not None:
        _adopt_dropped_picture(uploaded)
    # On the run after a drop, with the thumbnail already painted above.
    _describe_dropped_picture()


def _adopt_dropped_picture(uploaded) -> None:
    """Take a dropped file into the session, once per distinct picture.

    Streamlit reruns the whole script on every interaction and the well still
    holds the file, so without the hash this would re-prepare the picture and
    buy another description on every keystroke — the same guard the characters
    screen puts in front of its own appearance call.
    """

    raw = uploaded.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    if digest == st.session_state.get("dropped_picture_hash"):
        return

    spec = get_provider(_active_provider_id())
    if spec.max_reference_images < 1:
        # Refused here rather than in the browser: the injected script is
        # deliberately blind to which service is connected, because a payload
        # that varies by provider would be re-inserted on every rerun. Python
        # knows, and can name the control that fixes it.
        st.session_state.home_error = f"{spec.label} cannot draw from a picture."
        st.session_state.home_error_code = "no_reference_support"
        _clear_dropped_picture()
        st.rerun()

    try:
        prepared = prepare_photo(raw)
    except ValueError as error:
        st.session_state.home_error = str(error)
        st.session_state.home_error_code = ""
        _clear_dropped_picture()
        st.rerun()

    st.session_state.dropped_picture = prepared
    st.session_state.dropped_picture_hash = digest
    st.session_state.dropped_picture_name = str(getattr(uploaded, "name", ""))
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    # A drop while the demo artwork is selected would otherwise be discarded
    # without a word: _quick_generate_demo reads a picture off disk and never
    # looks at references.
    st.session_state.quick_mode = "ai"
    # Deliberately not described here. Asking the service what is in the
    # picture takes a second or two, and doing it in this run would hold the
    # whole page still while a parent waits for the thumbnail they have just
    # dropped to appear at all. This run ends now, the picture is in the bar
    # immediately, and _describe_dropped_picture does the asking on the next
    # one with something on screen to say so.
    st.session_state.dropped_picture_described = False
    st.rerun()


def _describe_dropped_picture() -> None:
    """Ask the service what is in the dropped picture. One call, once.

    A two-tone line drawing throws away colour and tone, and words are the only
    channel left for them, which is why the characters screen buys the same
    sentence for a saved character. It earns its keep twice more here: it is
    what the generating screen shows when a picture was dropped with nothing
    typed, and it is what the variation planner reads to pull several drawings
    of one picture apart from each other.

    Failure is swallowed to an empty string. The picture is the point and the
    sentence is a bonus, so a service having a bad minute must not cost a
    parent the drop.
    """

    if not _dropped_picture() or st.session_state.get("dropped_picture_described"):
        return

    api_key, _source = _provider_key()
    if not api_key:
        # Left unasked, and the flag left False so the next visit to a screen
        # with a well tries again. A first-time parent drops a photograph
        # before connecting anything; marking it described here would mean the
        # drawing was planned from the placeholder phrase for ever, because
        # connecting sends them straight to the generating screen and they
        # never pass a drop well again.
        return

    with st.spinner("Looking at your picture…"):
        try:
            described = describe_appearance(
                _dropped_picture(),
                provider_id=_active_provider_id(),
                api_key=api_key,
            )
        except (GeneratorError, ValueError) as exc:
            described = ""
            model_watch.record_problem(
                "picture",
                "Your picture was not described to the artist, only attached.",
                exc,
                _active_provider_id(),
            )
        # Written inside the spinner, before its context closes. Streamlit
        # raises a queued rerun at the next element call, and the parent has
        # had the thumbnail and the Draw it button in front of them for the
        # whole of this call — pressing Enter during it would otherwise throw
        # away work already paid for.
        st.session_state.dropped_picture_appearance = described
        st.session_state.dropped_picture_described = True
    st.rerun()


# What a drawing made from a picture and no words is called before anyone has
# asked what the picture shows. Named rather than repeated, because
# _build_generation_plan has to recognise it to replace it.
DROPPED_PICTURE_IDEA = "the picture you dropped"


def _dropped_picture_idea() -> str:
    """What to show a parent while a picture with no words is being drawn.

    The generating screen renders this as the largest words on the page and the
    connection screen shows it on the "your idea is waiting" card, so an empty
    string would leave a parent staring at a blank wait with no sign their
    picture was still held.

    Shown, not sent. It used to be both, and the scene the model was given was
    this same sentence — a description of hair colour, eye colour and skin
    tone, written to travel alongside the photograph rather than to be drawn
    from. Handed over as the scene it was drawn literally: "fine hair pulled
    back with wispy flyaways" came back as thousands of separate strokes.
    It also reached the model twice, once here and once in the character
    introduction, which doubled the weight of exactly the wrong words.
    _dropped_picture_scene is what is sent now.
    """

    described = str(st.session_state.get("dropped_picture_appearance", "")).strip()
    return described or DROPPED_PICTURE_IDEA


def _dropped_picture_scene(idea: str) -> str:
    """The Scene line for a drawing made from a picture and no typed words.

    The photograph itself is attached to the request, and the introduction
    already reads the description out. What the scene slot needs is the errand,
    not a second copy of the appearance: draw the thing in the picture.
    """

    return (
        idea
        if idea and idea != _dropped_picture_idea()
        else "the subject of the attached picture, drawn as it is"
    )


def _submit_home_prompt() -> None:
    prompt = str(st.session_state.get("home_prompt", "")).strip()
    # A picture on its own is an idea. Without this the homepage's own contract
    # — a blank box does nothing — would swallow the whole point of dropping
    # one, and the two tests pinning that contract still hold for a blank box
    # with no picture behind it.
    if not prompt and _dropped_picture():
        prompt = _dropped_picture_idea()
    if not prompt:
        return
    _forget_shown_problems()
    st.session_state.generation_idea = prompt
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.connection_error = None
    st.session_state.connect_return = "generate"
    st.session_state.connect_replace = False
    st.session_state.quick_mode = "ai"
    st.session_state.generation_nonce = 0
    # A batch left behind by a stopped or finished earlier drawing must not
    # be picked back up as though it belonged to this new idea.
    _clear_generation_plan()
    api_key, _source = _provider_key()
    st.session_state.screen = "generate" if api_key else "connect"


def _clear_current_doodle() -> None:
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


def _start_new_doodle() -> None:
    _forget_shown_problems()
    st.session_state.screen = "home"
    st.session_state.home_prompt = ""
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.generation_idea = ""
    _clear_current_doodle()
    # badge_previews is deliberately left alone, the same rule colour_previews
    # already follows: both are content-addressed caches, so an entry for a
    # picture no longer on screen is just unused, never wrong.
    st.session_state.showing_colours_result = False
    st.session_state.showing_colours_grown_up = False
    st.session_state.connection_error = None
    st.session_state.quick_mode = "ai"
    st.session_state.generation_nonce = 0
    _clear_generation_plan()
    # Cleared, unlike chosen_characters below. A cast is an answer to "who do I
    # draw for", which stays true; a dropped picture is one picture, and
    # leaving it attached would put it into the next unrelated drawing and
    # charge for it again with nothing on screen saying so.
    _clear_dropped_picture()
    # chosen_characters is deliberately left alone: a parent drawing for the
    # same children wants the same cast next time, the same reasoning the
    # homepage settings already follow.
    st.rerun()


# ---------------------------------------------------------------------------
# Word searches. A switch on the homepage turns the idea box into a topic or a
# list of words, and the sheet that comes back is a PDF rather than a drawing.
# The pieces that build it live in colouring_factory/wordsearch*.py; this is
# only the screens and the settings that choose between them.
# ---------------------------------------------------------------------------

COLOURING_MODE = "Colouring page"
WORD_SEARCH_MODE = "Word search"
_WORD_DIRECTIONS = ("across", "down", "diagonal", "backwards")
_ORIENTATIONS = ("Landscape", "Portrait")


def _home_mode() -> str:
    chosen = st.session_state.get("home_mode") or load_settings().get("home_mode")
    return WORD_SEARCH_MODE if chosen == WORD_SEARCH_MODE else COLOURING_MODE


def _choose_home_mode() -> None:
    chosen = st.session_state.get("home_mode")
    # A segmented control returns None when its selection is cleared, which
    # must not overwrite the saved mode with a null.
    if chosen:
        settings = load_settings()
        settings["home_mode"] = chosen
        save_settings(settings)


def _word_search_favourites(settings: dict) -> list[dict]:
    kept = []
    for entry in settings.get("wordsearch_favourites") or []:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and isinstance(entry.get("settings"), dict)
        ):
            kept.append(entry)
    return kept


def _default_word_search_level(settings: dict) -> str:
    level = str(settings.get("quick_age_profile") or "")
    return level if level in WORD_SEARCH_PRESETS else next(iter(WORD_SEARCH_PRESETS))


def _word_search_difficulty(settings: dict) -> tuple[str, str, WordSearchSettings]:
    """The chosen difficulty as (stored value, label, settings)."""

    default = _default_word_search_level(settings)
    value = str(settings.get("wordsearch_difficulty") or default)
    if value in WORD_SEARCH_PRESETS:
        return value, value, WORD_SEARCH_PRESETS[value]
    try:
        if value.startswith("fav:"):
            for entry in _word_search_favourites(settings):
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


def _custom_word_search_from_state() -> dict:
    size = int(st.session_state.ws_custom_size)
    chosen = [d for d in _WORD_DIRECTIONS if d in st.session_state.ws_custom_dirs]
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


def _choose_word_search_difficulty() -> None:
    settings = load_settings()
    settings["wordsearch_difficulty"] = st.session_state.ws_difficulty_pick
    save_settings(settings)


def _custom_word_search_changed() -> None:
    settings = load_settings()
    settings["wordsearch_custom"] = _custom_word_search_from_state()
    settings["wordsearch_difficulty"] = "custom"
    save_settings(settings)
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
    settings = load_settings()
    kept = [f for f in _word_search_favourites(settings) if f["name"] != name]
    kept.append({"name": name, "settings": _custom_word_search_from_state()})
    settings["wordsearch_favourites"] = kept
    settings["wordsearch_difficulty"] = f"fav:{name}"
    save_settings(settings)
    st.session_state.ws_difficulty_pick = f"fav:{name}"
    st.session_state.ws_fav_name = ""
    st.session_state.ws_fav_note = f"Saved {name}."


def _delete_word_search_favourite(name: str) -> None:
    settings = load_settings()
    settings["wordsearch_favourites"] = [
        f for f in _word_search_favourites(settings) if f["name"] != name
    ]
    if settings.get("wordsearch_difficulty") == f"fav:{name}":
        settings["wordsearch_difficulty"] = _default_word_search_level(settings)
        st.session_state.ws_difficulty_pick = settings["wordsearch_difficulty"]
    save_settings(settings)


def _choose_word_search_pictures() -> None:
    settings = load_settings()
    settings["wordsearch_pictures"] = bool(st.session_state.ws_pictures)
    save_settings(settings)


def _render_word_search_difficulty(settings: dict) -> None:
    value, label, chosen = _word_search_difficulty(settings)
    favourites = _word_search_favourites(settings)

    # The widgets' own state is seeded from the saved settings before they are
    # drawn, which Streamlit allows; changing it afterwards happens only in the
    # callbacks above.
    base = (
        settings.get("wordsearch_custom")
        or WORD_SEARCH_PRESETS[_default_word_search_level(settings)].to_dict()
    )
    try:
        seed = WordSearchSettings.from_dict(base)
    except (KeyError, TypeError, ValueError):
        seed = WORD_SEARCH_PRESETS[_default_word_search_level(settings)]
    st.session_state.setdefault("ws_custom_size", seed.rows)
    st.session_state.setdefault("ws_custom_words", seed.word_count)
    st.session_state.setdefault("ws_custom_maxlen", seed.max_len)
    st.session_state.setdefault(
        "ws_custom_dirs", [d for d in _WORD_DIRECTIONS if d in seed.directions]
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
        list(_WORD_DIRECTIONS),
        key="ws_custom_dirs",
        format_func=str.capitalize,
        on_change=_custom_word_search_changed,
    )
    st.toggle(
        "Capital letters",
        key="ws_custom_caps",
        on_change=_custom_word_search_changed,
    )


def _word_search_orientation(settings: dict) -> str:
    # Landscape unless told otherwise: the word searches are done on a car
    # tray, which is wider than it is deep.
    saved = settings.get("wordsearch_orientation")
    return saved if saved in _ORIENTATIONS else _ORIENTATIONS[0]


def _set_out_word_sheet(sheet: dict, orientation: str) -> None:
    """Put the sheet's puzzle on the page, replacing any earlier layout.

    Separate from making the puzzle, so that turning the page keeps the same
    grid and the same pictures.
    """

    def laid_out(*, answers: bool) -> bytes:
        return create_wordsearch_pdf(
            sheet["puzzle"],
            title=sheet["title"],
            clues=sheet["clues"],
            show_pictures=sheet["pictures"],
            answers=answers,
            landscape=orientation == "Landscape",
        )

    pdf = laid_out(answers=True)
    sheet.update(
        orientation=orientation,
        pdf=pdf,
        pdf_puzzle_only=laid_out(answers=False),
        preview=preview_png(pdf),
        answers=preview_png(pdf, page=1),
    )


def _word_meanings(words: list[tuple[str, str]], topic: str) -> dict[str, str] | None:
    """What each word means on this sheet, or None if that is not known."""

    provider_id = _active_provider_id()
    api_key, _source = _provider_key(provider_id)
    shown = [display for display, _letters in words]
    # Only the characters on this sheet: a child's description has no business
    # in a question about pyramids.
    on_the_sheet = {word.strip().lower() for word in shown}
    return meanings_for_sheet(
        shown,
        topic=topic,
        people=[
            f"{c.name} ({c.kind}). {c.appearance} {character_brief(c)}".strip()
            for c in list_characters()
            if c.name.strip().lower() in on_the_sheet
        ],
        provider_id=provider_id,
        api_key=api_key,
    )


def _build_word_sheet(
    words: list[tuple[str, str]],
    settings_dict: dict,
    seed: int,
    title: str,
    pictures: bool,
    left_out: list[tuple[str, str]],
    meanings: dict[str, str] | None,
) -> dict:
    """Everything the result screen shows, built from its ingredients.

    Free of Streamlit calls so that both a fresh sheet and one reopened from
    History come through here; the pictures come back from the disk cache.
    """

    settings = WordSearchSettings.from_dict(settings_dict)
    puzzle = build_puzzle(words, settings, seed)
    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    saved = load_settings()
    model = _model_for(provider_id, spec, saved)
    api_key, _source = _provider_key(provider_id)
    clues: dict[str, bytes | None] = {}
    if pictures and puzzle.placements:
        clues = clue_pictures(
            [p.word for p in puzzle.placements],
            meanings=meanings,
            provider_id=provider_id,
            model=model,
            api_key=api_key,
        )
    sheet = {
        "words": [tuple(w) for w in words],
        "settings": settings.to_dict(),
        "seed": seed,
        "title": title,
        "pictures": pictures,
        "meanings": meanings,
        "model": model,
        "puzzle": puzzle,
        "clues": clues,
        "left_out": list(left_out),
        "pictures_failed": bool(
            pictures and puzzle.placements and not any(clues.values())
        ),
    }
    _set_out_word_sheet(sheet, _word_search_orientation(saved))
    return sheet


def _word_sheet_metadata(sheet: dict) -> dict:
    metadata = {
        "kind": "wordsearch",
        "source": "Word search",
        "model": sheet["model"] if sheet["pictures"] else "",
        "concept": sheet["title"],
        "words": [list(w) for w in sheet["words"]],
        "settings": sheet["settings"],
        "seed": sheet["seed"],
        "pictures": sheet["pictures"],
    }
    # Left out when unknown, so that opening the sheet later asks again.
    if sheet["meanings"] is not None:
        metadata["meanings"] = sheet["meanings"]
    return metadata


def _adopt_word_sheet(sheet: dict) -> None:
    _clear_current_doodle()
    st.session_state.ws_sheet = sheet
    metadata = _word_sheet_metadata(sheet)
    doodle_id = record_doodle(
        raw_image=sheet["preview"],
        processed_image=sheet["preview"],
        title=sheet["title"],
        metadata=metadata,
    )
    _set_current_artwork(
        sheet["preview"], title=sheet["title"], metadata=metadata, doodle_id=doodle_id
    )
    st.session_state.generation_idea = sheet["title"]
    st.session_state.screen = "wordsearch_result"


def _open_word_search(item_id: str, loaded: dict) -> bool:
    metadata = loaded.get("metadata", {})
    title = str(loaded.get("title", "Find these words"))
    try:
        words = [tuple(w) for w in metadata["words"]]
        pictures = bool(metadata.get("pictures", True))
        meanings = metadata.get("meanings")
        # Sheets made before 21 December 2026 have pictures drawn from the word
        # alone, so they are put right, once, when they are next opened.
        newly_known = False
        if pictures and meanings is None:
            with st.spinner("Checking what the words mean..."):
                meanings = _word_meanings(words, title)
            newly_known = meanings is not None
        with st.spinner("Setting out the word search..."):
            sheet = _build_word_sheet(
                words,
                metadata["settings"],
                int(metadata["seed"]),
                title,
                pictures,
                [],
                meanings,
            )
    except (KeyError, TypeError, ValueError, GeneratorError):
        return False
    page = loaded["raw"]
    if newly_known:
        metadata = {**metadata, "meanings": meanings, "old_page": True}
    # The old page stands until every picture is there, and opening it again has
    # another go. The meanings are kept meanwhile: asked for again they come back
    # worded differently, and pictures already paid for would not match.
    if metadata.get("old_page") and all(sheet["clues"].values()):
        page = sheet["preview"]
        metadata = {k: v for k, v in metadata.items() if k != "old_page"}
        update_doodle(item_id, raw_image=page, processed_image=page, metadata=metadata)
    elif newly_known:
        update_doodle(item_id, metadata=metadata)
    _clear_current_doodle()
    st.session_state.ws_sheet = sheet
    _set_current_artwork(
        page,
        title=str(loaded.get("title", "")),
        metadata=metadata,
        doodle_id=item_id,
    )
    st.session_state.generation_idea = str(loaded.get("title", ""))
    st.session_state.candidates = []
    st.session_state.screen = "wordsearch_result"
    return True


def _submit_word_search() -> None:
    prompt = str(st.session_state.get("home_prompt", "")).strip()
    if not prompt:
        return
    _forget_shown_problems()
    st.session_state.generation_idea = prompt
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.ws_fit_size = 0

    settings = load_settings()
    _value, _label, level = _word_search_difficulty(settings)
    pictures = bool(settings.get("wordsearch_pictures", True))
    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    model = _model_for(provider_id, spec, settings)
    api_key, _source = _provider_key(provider_id)
    if pictures and not api_key:
        # The pictures are drawn by the connected image model, so say what to
        # do rather than sending the sheet off to draw nothing.
        st.session_state.home_error = (
            f"{spec.label} is not connected yet, and the pictures beside the "
            "words need it. Connect it from the model setting, or switch off "
            "Pictures beside the words in the difficulty setting."
        )
        return

    parsed = parse_word_input(prompt)
    words: list[tuple[str, str]] = []
    left_out: list[tuple[str, str]] = []
    try:
        if parsed.kind == "topic":
            with st.spinner("Thinking of words..."):
                shown = words_for_topic(
                    parsed.topic,
                    word_count=level.word_count,
                    min_len=level.min_len,
                    max_len=level.max_len,
                    provider_id=provider_id,
                    api_key=api_key,
                )
            seen: set[str] = set()
            for display in shown:
                letters = re.sub(r"[^A-Z]", "", display.upper())
                if letters and letters not in seen:
                    seen.add(letters)
                    words.append((display, letters))
            words = words[: level.word_count]
        else:
            # Words a parent typed are the ones they chose on purpose, so the
            # preset's word count and lengths, which exist to pick from a
            # topic, do not apply. Only a word the grid cannot hold is left
            # out, and build_puzzle names it.
            words = list(parsed.words)
        if not words:
            skipped = ", ".join(f"{w} ({why})" for w, why in left_out)
            st.session_state.home_error = (
                "None of those words fit this difficulty."
                + (f" Left out: {skipped}." if skipped else "")
                + " Try other words, or pick a bigger setting."
            )
            return
        # Checked before any picture is paid for: a list that cannot all fit
        # is reported with the smallest grid that would hold it.
        seed = seed_that_fits(words, level, random.SystemRandom().randrange(1, 2**31))
        if seed is None and parsed.kind == "words":
            size = smallest_grid_that_fits(words, level)
            if size:
                st.session_state.home_error = (
                    f"Those {len(words)} words will not all fit on a "
                    f"{level.rows} × {level.cols} grid. {_grid_name(size).capitalize()} "
                    "holds every one."
                )
                st.session_state.ws_fit_size = size
            else:
                st.session_state.home_error = (
                    f"Those {len(words)} words will not fit even on the biggest "
                    "grid, 15 × 15. Take some out and try again."
                )
            return
        if seed is None:
            # A topic's words are interchangeable, so a word that will not fit
            # is simply left out and named on the result.
            seed = random.SystemRandom().randrange(1, 2**31)
        topic = parsed.topic if parsed.kind == "topic" else ""
        # Two questions to the same model, neither needing the other's answer.
        with (
            st.spinner("Thinking about the words..."),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            naming = pool.submit(
                title_for_sheet,
                topic=topic,
                words=[display for display, _letters in words],
                provider_id=provider_id,
                api_key=api_key,
            )
            meanings = _word_meanings(words, topic) if pictures else None
            title = naming.result()
        spinner_text = (
            f"Drawing picture clues with {model}..."
            if pictures
            else "Making your word search..."
        )
        with st.spinner(spinner_text):
            sheet = _build_word_sheet(
                words,
                level.to_dict(),
                seed,
                title,
                pictures,
                left_out,
                meanings,
            )
    except GeneratorError as exc:
        st.session_state.home_error = str(exc)
        st.session_state.home_error_code = exc.code
        return
    except ValueError as exc:
        st.session_state.home_error = (
            f"That word search could not be prepared for printing: {exc}"
        )
        return
    _adopt_word_sheet(sheet)


def _grid_name(size: int) -> str:
    # "An 8 × 8 grid", "an 11 × 11 grid": the article follows the sound.
    article = "an" if size in (8, 11) else "a"
    return f"{article} {size} × {size} grid"


def _grow_word_search_grid(size: int) -> None:
    """Move to a grid big enough for the typed words, and make the sheet."""

    settings = load_settings()
    _value, _label, level = _word_search_difficulty(settings)
    grown = WordSearchSettings(
        rows=size,
        cols=size,
        word_count=level.word_count,
        min_len=level.min_len,
        max_len=max(level.max_len, size),
        directions=level.directions,
        uppercase=level.uppercase,
    )
    settings["wordsearch_custom"] = grown.to_dict()
    settings["wordsearch_difficulty"] = "custom"
    save_settings(settings)
    st.session_state.ws_custom_size = size
    st.session_state.ws_custom_maxlen = grown.max_len
    _submit_word_search()


def _make_another_word_search() -> None:
    _forget_shown_problems()
    sheet = st.session_state.ws_sheet
    seed = sheet["seed"]
    while seed == sheet["seed"]:
        seed = random.SystemRandom().randrange(1, 2**31)
    try:
        with st.spinner("Making another grid..."):
            meanings = sheet["meanings"]
            if sheet["pictures"] and meanings is None:
                meanings = _word_meanings(sheet["words"], sheet["title"])
            fresh = _build_word_sheet(
                sheet["words"],
                sheet["settings"],
                seed,
                sheet["title"],
                sheet["pictures"],
                sheet["left_out"],
                meanings,
            )
    except (GeneratorError, ValueError) as exc:
        st.error(f"That word search could not be made: {exc}")
        return
    _adopt_word_sheet(fresh)
    st.rerun()


def _choose_word_search_orientation() -> None:
    chosen = st.session_state.ws_orientation
    # Tapping the chosen half again clears a segmented control. A page always
    # has a shape, so the saved one stands and is drawn back in on this run.
    if chosen:
        settings = load_settings()
        settings["wordsearch_orientation"] = chosen
        save_settings(settings)


def _choose_word_search_answers() -> None:
    settings = load_settings()
    settings["wordsearch_print_answers"] = bool(st.session_state.ws_print_answers)
    save_settings(settings)


def _render_word_search_result() -> None:
    st.markdown(
        """
        <style>
          [data-testid="stHeader"], [data-testid="stToolbar"],
          [data-testid="stSidebar"], [data-testid="collapsedControl"] {display:none!important;}
          .block-container,[data-testid="stMainBlockContainer"] {max-width:800px!important;padding:2.5rem 1.15rem 4rem!important;overflow:visible!important;}
          .happy-title{text-align:center;font-size:1.1rem;font-weight:720;color:#34373b;margin:.5rem 0 .15rem;}
          .happy-idea{text-align:center;font-size:.94rem;color:#777b81;margin:0 0 1.15rem;}
          [data-testid="stImage"] img{border:1px solid #e5e7eb;border-radius:1rem;background:#fff;box-shadow:0 10px 30px rgba(20,20,20,.06);}
        </style>
        """,
        unsafe_allow_html=True,
    )
    _current_doodle_id()
    _render_top_bar(where="wordsearch")

    sheet = st.session_state.get("ws_sheet")
    if not sheet:
        st.error("That word search is not ready yet. Make it again.")
        return

    st.markdown(
        '<div class="happy-title">Your word search is ready</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="happy-idea">{html.escape(sheet["title"])}</div>',
        unsafe_allow_html=True,
    )
    left_out = [
        *sheet["left_out"],
        *((s.word, s.reason) for s in sheet["puzzle"].skipped),
    ]
    if left_out:
        st.warning(
            "Left out: " + ", ".join(f"{word} ({why})" for word, why in left_out),
            icon=":material/info:",
        )
    if sheet["pictures_failed"]:
        st.warning(
            "The pictures could not be drawn, so the sheet has the words only."
            + _because("pictures"),
            icon=":material/info:",
        )
    elif sheet["pictures"] and sheet["meanings"] is None:
        st.warning(
            "Doodle could not check what the words mean together, so a word with "
            "two meanings may have the wrong picture. Make another to try again."
            + _because("meanings"),
            icon=":material/info:",
        )
    _render_new_problems(
        already_said=("pictures", "meanings")
        if sheet["pictures_failed"]
        else ("meanings",)
    )
    orientation = _word_search_orientation(load_settings())
    if sheet["orientation"] != orientation:
        _set_out_word_sheet(sheet, orientation)
    st.session_state.ws_orientation = orientation
    # Above the preview, because the two shapes differ in height and a control
    # beneath would jump away from the finger that just tapped it.
    st.segmented_control(
        "Orientation",
        _ORIENTATIONS,
        key="ws_orientation",
        on_change=_choose_word_search_orientation,
        help="Landscape puts the words beside the grid, so the page fits a car "
        "tray the right way up. Portrait puts them underneath.",
    )
    st.image(sheet["preview"], width="stretch")
    if sheet["pictures"]:
        drawn_with = _model_line(
            get_provider(_active_provider_id()).label, sheet["model"]
        )
        if drawn_with:
            st.caption(drawn_with)
    with st.expander("Answers"):
        st.image(sheet["answers"], width="stretch")

    again_col, love_col = st.columns(2)
    with again_col:
        if st.button(
            "Make another",
            width="stretch",
            icon=":material/refresh:",
            key="ws_make_another",
        ):
            _make_another_word_search()
    with love_col:
        doodle_id = _current_doodle_id()
        if doodle_id and is_favourite_id(doodle_id):
            if st.button(
                "Remove from favourites",
                width="stretch",
                icon=":material/heart_minus:",
                key="ws_unfavourite",
            ):
                set_favourite(doodle_id, False)
                st.rerun()
        elif st.button(
            "Add to favourites",
            width="stretch",
            icon=":material/favorite:",
            key="ws_favourite",
        ):
            set_favourite(doodle_id, True)
            st.rerun()
    # Off unless asked for: printed double-sided, the answers end up on the
    # back of the puzzle, and Ollie's daughters learned to turn it over.
    st.session_state.ws_print_answers = bool(
        load_settings().get("wordsearch_print_answers", False)
    )
    st.toggle(
        "Print the answer page too",
        key="ws_print_answers",
        on_change=_choose_word_search_answers,
        help="Off: one page, the puzzle only. The answers are still on screen "
        "under Answers above.",
    )
    printed = (
        sheet["pdf"]
        if st.session_state.ws_print_answers
        else sheet.get("pdf_puzzle_only", sheet["pdf"])
    )
    file_name = f"{_slug(sheet['title'], 'word-search')}-word-search.pdf"
    _render_export_row(
        printed,
        file_name=file_name,
        key="wordsearch",
        label="Print this word search",
    )
    _render_print_help(printed, file_name=file_name, key="wordsearch")


def _render_homepage() -> None:
    st.markdown(
        """
        <style>
          [data-testid="stHeader"],
          [data-testid="stToolbar"],
          [data-testid="collapsedControl"],
          [data-testid="stSidebar"] {display: none !important;}
          [data-testid="stAppViewContainer"],
          [data-testid="stApp"] {background: #fff;}
          .block-container,
          [data-testid="stMainBlockContainer"] {
            max-width: 860px !important;
            min-height: 100dvh;
            padding: clamp(3rem, 9vh, 6.5rem) 1.35rem clamp(5rem, 13vh, 8rem) !important;
            display: flex;
            flex-direction: column;
            justify-content: center;
            overflow: visible !important;
          }
          div[data-testid="stTextInput"] {
            width: min(100%, 730px);
            margin: 0 auto;
          }
          div[data-testid="stTextInput"] > div > div {
            min-height: 64px;
            border-radius: 999px !important;
            border: 1px solid #dfe1e5 !important;
            background: #fff !important;
            box-shadow: 0 1px 6px rgba(32, 33, 36, .20);
            transition: box-shadow .16s ease, border-color .16s ease;
            overflow: hidden;
          }
          div[data-testid="stTextInput"] > div > div:hover,
          div[data-testid="stTextInput"] > div > div:focus-within {
            border-color: transparent !important;
            box-shadow: 0 2px 10px rgba(32, 33, 36, .24);
          }
          div[data-testid="stTextInput"] input {
            height: 62px;
            padding: 0 1.7rem !important;
            border-radius: 999px;
            font-size: 1.08rem;
            color: #202124;
            caret-color: var(--doodle-primary);
          }
          div[data-testid="stTextInput"] input::placeholder {color: #858a91; opacity: 1;}
          /* Streamlit right-aligns its "Press Enter to apply" hint and clear
             button inside the input, where this 62px pill leaves no room, so
             they overlap each other and the rounded edge. Hidden here; the
             Draw it button below the bar cannot collide with anything. */
          div[data-testid="stTextInput"] [data-testid="InputInstructions"],
          div[data-testid="stTextInput"] button {display: none !important;}

          /* A picture dragged onto the page. The form is the positioning
             context, the thumbnail and its remove control are lifted out of
             the flow onto the two ends of the pill, and the input's left
             padding grows to make room. Nothing moves when there is no
             picture, because none of this renders. */
          div[data-testid="stForm"] {position: relative;}
          /* Both of these are centred against the pill, not against the form.
             The pill starts 16px below the form's top edge, so a fixed top
             measured from the form left the thumbnail 16px high and the cross
             12px high — visible as soon as a real photograph was dropped, and
             invisible to a check that only measured left and right. Giving
             each wrapper the pill's own height and centring inside it keeps
             them true whatever the wrapped control turns out to measure. */
          .st-key-doodle-home-thumb {
            position: absolute;
            /* 16px down to the pill's top edge, then half the difference
               between the pill's 64px and this 34px thumbnail. Streamlit
               wraps an image in five nested containers that each shrink to
               its height, so flex centring on this wrapper never reaches it
               and the offset has to be stated. */
            top: 31px;
            left: max(1rem, calc(50% - 365px + 1rem));
            z-index: 3;
            width: 34px;
          }
          .st-key-doodle-home-thumb [data-testid="stImage"] img {
            width: 34px;
            height: 34px;
            object-fit: cover;
            border-radius: 8px;
            border: 1px solid #dfe1e5;
          }
          div[data-testid="stForm"]:has(.st-key-doodle-home-thumb)
            div[data-testid="stTextInput"] input {
            padding-left: 3.9rem !important;
            padding-right: 3.4rem !important;
          }
          /* The well itself is plumbing the parent never sees. Hidden here,
             on the homepage's own stylesheet rather than the global one, so
             the characters screen and Doodle Studio can share the selector
             the drop script looks for while keeping their visible uploaders. */
          .st-key-doodle-drop-well {display: none !important;}
          /* The remove control, lifted onto the pill's right end. Keyed
             rather than picked out by position: Streamlit wraps each element
             in its own container, so the two submit buttons in this form are
             not siblings and nth-of-type never matches either of them. */
          .st-key-doodle-home-clear {
            position: absolute;
            /* 16px to the pill's top, then half of 64px minus this button's
               own 48px. */
            top: 24px;
            right: max(1rem, calc(50% - 365px + 1rem));
            z-index: 3;
            width: auto;
            margin: 0;
          }
          .st-key-doodle-home-clear div[data-testid="stFormSubmitButton"] {
            width: auto;
            margin: 0;
          }
          .st-key-doodle-home-clear button {
            width: 40px !important;
            min-width: 40px;
            height: 40px;
            padding: 0 !important;
            border-radius: 50% !important;
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            color: #5f6368 !important;
          }
          .st-key-doodle-home-clear button:hover {
            background: #f1f3f4 !important;
            color: #202124 !important;
          }
          /* The label stays in the accessibility tree and out of the picture:
             a cross with a word beside it will not fit inside the pill, and a
             bare glyph with no name is unreadable to a screen reader. Streamlit
             renders the words into their own stMarkdownContainer beside the
             icon span, so that container alone takes the visually-hidden
             treatment. Read off the live DOM rather than guessed: hiding an
             ancestor takes the cross with it, and collapsing the type reflows
             the words one letter per line down the side of the page. */
          .st-key-doodle-home-clear button [data-testid="stMarkdownContainer"] {
            position: absolute;
            width: 1px;
            height: 1px;
            overflow: hidden;
            white-space: nowrap;
            clip-path: inset(50%);
          }
          .st-key-doodle-home-clear button [data-testid="stIconMaterial"] {
            font-size: 20px !important;
          }

          div[data-testid="stFormSubmitButton"] {
            width: min(100%, 730px);
            margin: .95rem auto 0;
          }
          div[data-testid="stFormSubmitButton"] button {
            border-radius: 999px;
            min-height: 48px;
            font-size: 1rem;
          }
          .st-key-doodle-home-mode {align-items: center; margin-bottom: .9rem;}
          /* The route to saved doodles leaves the centre column entirely and
             takes the corner, the way a homepage keeps its account and inbox
             links out of the way of the search bar. Fixed, so it stays put
             while the column below it is vertically centred. */
          .st-key-doodle-home-corner {
            position: fixed;
            top: .7rem;
            right: 1.3rem;
            z-index: 20;
          }
          /* Back and Forward take the opposite corner, out of the search
             bar's way for the same reason, and fade when there is nowhere to
             go rather than disappearing, so the pair never jumps about. */
          .st-key-doodle-nav-home {
            position: fixed;
            top: .7rem;
            left: 1.3rem;
            z-index: 20;
          }
          .st-key-doodle-nav-home button:disabled {
            opacity: .4;
          }
          /* The settings read as one line of small grey text under the button.
             Each value opens its choices in a floating panel, so nothing on
             this page is a form and nothing reflows when it is opened. */
          .st-key-doodle-home-settings {
            margin-top: .85rem;
          }
          /* Streamlit truncates a button's label with an ellipsis, which on a
             one-word setting leaves "toddler bo…" and defeats the point of a
             line that is supposed to be readable at a glance. The wrappers
             are sized from the truncated label, so they have to be widened
             along with it. */
          .st-key-doodle-home-settings [data-testid="stLayoutWrapper"],
          .st-key-doodle-home-settings [data-testid="stPopover"],
          .st-key-doodle-home-settings [data-testid="stPopoverButton"],
          .st-key-doodle-home-settings [data-testid="stPopoverButton"] > div,
          .st-key-doodle-home-settings [data-testid="stPopoverButton"] > div > div {
            width: max-content !important;
            max-width: none !important;
            flex: 0 0 auto !important;
          }
          .st-key-doodle-home-settings [data-testid="stPopoverButton"] p {
            overflow: visible;
            text-overflow: clip;
            max-width: none;
            white-space: nowrap;
            margin: 0;
          }
          .st-key-doodle-home-corner button,
          .st-key-doodle-nav-home button,
          .st-key-doodle-home-settings button {
            color: #5f6368 !important;
            font-size: .92rem;
            font-weight: 400;
            border-radius: 999px;
            padding: .25rem .7rem;
            min-height: 0;
          }
          .st-key-doodle-home-corner button:hover,
          .st-key-doodle-nav-home button:hover,
          .st-key-doodle-home-settings button:hover {
            background: #f4f5f7 !important;
            color: #202124 !important;
          }
          @media (max-width: 640px) {
            .block-container, [data-testid="stMainBlockContainer"] {
              padding: max(2.5rem, env(safe-area-inset-top)) 1rem max(4rem, env(safe-area-inset-bottom)) !important;
            }
            .doodle-logo--hero {font-size: clamp(4.1rem, 22vw, 6rem); margin-bottom: 1.9rem;}
            div[data-testid="stTextInput"] > div > div {min-height: 58px;}
            /* The pill loses 6px on a narrow screen, so both things centred
               against it come up 3px. */
            .st-key-doodle-home-thumb {top: 28px;}
            .st-key-doodle-home-clear {top: 21px;}
            div[data-testid="stTextInput"] input {height: 56px; font-size: 1rem; padding: 0 1.3rem !important;}
          }
        </style>
        """,
        unsafe_allow_html=True,
    )
    _render_nav_arrows(where="home")
    # Offered only once there is something to open, so a first-time homepage
    # is a logo, a bar and a button and nothing else.
    saved_count = _saved_doodle_count()
    if saved_count:
        favourite_count = len(list_library_items(favourites_only=True))
        with st.container(
            key="doodle-home-corner", horizontal=True, horizontal_alignment="right"
        ):
            if st.button(
                "History",
                type="tertiary",
                key="home_history_link",
            ):
                st.session_state.screen = "history"
                st.rerun()
            if st.button(
                f"Favourites ({favourite_count})" if favourite_count else "Favourites",
                type="tertiary",
                key="home_favourites_link",
                disabled=not favourite_count,
            ):
                st.session_state.screen = "favourites"
                st.rerun()

    st.markdown(_doodle_logo("hero", centred=True), unsafe_allow_html=True)
    # A form, not on_change: a bare text input commits when it loses focus as
    # well as on Enter, so clicking away from a half-typed prompt jumped
    # straight to the next screen. A form commits only on Enter or the button.
    saved_mode = _home_mode()
    with st.container(key="doodle-home-mode"):
        st.segmented_control(
            "What to make",
            [COLOURING_MODE, WORD_SEARCH_MODE],
            default=saved_mode,
            key="home_mode",
            on_change=_choose_home_mode,
            label_visibility="collapsed",
        )
    word_search_mode = _home_mode() == WORD_SEARCH_MODE
    dropped = None if word_search_mode else _dropped_picture()
    with st.form("home_prompt_form", border=False, clear_on_submit=False):
        # Inside the bar rather than above or below it. The homepage holds one
        # full-width element and the button that acts on it, and nothing on it
        # opens in place, so a picture announcing itself in a new row would
        # push the whole page down the moment one was dropped.
        if dropped:
            with st.container(key="doodle-home-thumb"):
                st.image(_drop_thumbnail(dropped), width=32)
        st.text_input(
            "Describe a picture to colour",
            key="home_prompt",
            placeholder=(
                "A topic, or your own words: cat, dog, hen"
                if word_search_mode
                else "What shall we draw with it?"
                if dropped
                else "What shall we draw?"
            ),
            label_visibility="collapsed",
        )
        home_submitted = st.form_submit_button(
            "Make the word search" if word_search_mode else "Draw it",
            type="primary",
            width="stretch",
        )
        # A second submit button rather than an st.button, which Streamlit
        # refuses inside a form. Rendered only when there is a picture to
        # remove, so a homepage that has never seen one still offers exactly
        # the two buttons the interface tests pin.
        home_cleared = False
        if dropped:
            with st.container(key="doodle-home-clear"):
                home_cleared = st.form_submit_button(
                    "Remove picture", type="tertiary", icon=":material/close:"
                )
    if home_cleared:
        _clear_dropped_picture()
        st.rerun()
    if home_submitted:
        if word_search_mode:
            _submit_word_search()
        else:
            _submit_home_prompt()
        if st.session_state.screen != "home":
            st.rerun()
    # Outside the form on purpose: a form batches its widgets and commits only
    # on submit, so a drop landing inside one would sit in the browser until
    # "Draw it" was pressed.
    _render_drop_well()
    if st.session_state.get("home_error"):
        code = str(st.session_state.get("home_error_code") or "")
        if code:
            # A code carries the named control that owns the fix, not just
            # the bare failure message: "Untick some characters and draw
            # again," rather than a sentence naming no provider at all.
            _show_guidance(code, detail=st.session_state.home_error)
        else:
            st.error(st.session_state.home_error)
        fit_size = int(st.session_state.get("ws_fit_size") or 0)
        if fit_size and _home_mode() == WORD_SEARCH_MODE:
            st.button(
                f"Make it on {_grid_name(fit_size)}",
                key="ws_fit_grow",
                icon=":material/open_in_full:",
                on_click=_grow_word_search_grid,
                args=(fit_size,),
            )
    _render_new_problems()

    _render_home_options()
    _render_model_notice()


@st.cache_data(show_spinner=False)
def _cached_process(
    raw: bytes,
    threshold: int,
    auto_invert: bool,
    crop_whitespace: bool,
    padding_percent: float,
    despeckle_size: int,
    thicken_pixels: int,
) -> bytes:
    return normalise_line_art(
        raw,
        ProcessingOptions(
            threshold=threshold,
            auto_invert=auto_invert,
            crop_whitespace=crop_whitespace,
            padding_percent=padding_percent,
            despeckle_size=despeckle_size,
            thicken_pixels=thicken_pixels,
        ),
    )


@st.cache_data(show_spinner=False)
def _cached_shaded(raw: bytes) -> bytes:
    return tidy_shaded_art(raw)


@st.cache_data(show_spinner=False)
def _cached_traced(raw: bytes) -> bytes:
    return tidy_traced_art(raw)


@st.cache_data(show_spinner=False)
def _cached_preview(pdf_bytes: bytes, dpi: int = 115) -> bytes:
    return render_pdf_preview(pdf_bytes, dpi=dpi)


@st.cache_data(show_spinner=False, max_entries=32)
def _cached_badge_preview(
    image_bytes: bytes, config_payload: str, calibration_payload: str
) -> bytes:
    # The configs arrive as sorted JSON because Streamlit's cache needs a
    # hashable key and the dataclasses are not hashable.
    config = CircleSheetConfig(**json.loads(config_payload))
    calibration = CalibrationProfile.from_dict(json.loads(calibration_payload))
    return render_badge_preview(image_bytes, config, calibration)


@st.cache_data(show_spinner=False, max_entries=32)
def _cached_badge_sheet_pdf(
    image_bytes: bytes, config_payload: str, calibration_payload: str
) -> bytes:
    """The actual A4 sheet of badges the strip's preview only shows a hint of.

    Built through the same create_circle_sheet_pdf every other circle-sheet
    export uses, so a printed sheet cannot drift from what Doodle Studio's own
    "A4 circle sheet" layout would produce from the identical config.
    """

    config = CircleSheetConfig(**json.loads(config_payload))
    calibration = CalibrationProfile.from_dict(json.loads(calibration_payload))
    pdf_bytes, _count = create_circle_sheet_pdf(image_bytes, config, calibration)
    return pdf_bytes


@st.cache_data(show_spinner=False)
def _calibration_pdf() -> bytes:
    return create_calibration_pdf()


@st.cache_data(show_spinner=False)
def _cached_characters(signature: tuple) -> list[Character]:
    return list_characters()


def _characters() -> list[Character]:
    """The saved cast, re-parsed from disk only when something about it has
    actually changed (FB-19/ARCH-02): every other disk-heavy read in this
    file is cached, but this one used to re-read and re-parse every
    character's JSON on every interaction anywhere on the screen it renders
    into, including one that has nothing to do with the cast."""

    return _cached_characters(characters_signature())


@st.cache_data(show_spinner=False, max_entries=128)
def _cached_character_portrait(
    character_id: str, portrait_mtime_ns: int
) -> bytes | None:
    return load_character_portrait(character_id)


def _character_portrait(character_id: str) -> bytes | None:
    """A character's portrait, decoded once and reused until that specific
    portrait file is rewritten — a redraw changes its own mtime and busts
    only its own cache entry, leaving every other character's untouched."""

    return _cached_character_portrait(
        character_id, character_portrait_mtime(character_id)
    )


def _drawn_style(metadata: dict | None) -> str:
    """The style a doodle was drawn in, or nothing for one drawn before the
    style was recorded, or never drawn by Doodle at all."""

    return str(((metadata or {}).get("generation") or {}).get("style") or "")


def _is_shaded(metadata: dict | None) -> bool:
    """Whether the greys in a doodle are the drawing, not something to clean."""

    preset = STYLE_PRESETS.get(_drawn_style(metadata))
    return preset is not None and preset.shaded


def _is_traced(metadata: dict | None) -> bool:
    """Whether a doodle was traced from pencil, so its faces hang on fine lines."""

    return bool(((metadata or {}).get("generation") or {}).get("traced"))


def _is_pair_traced(metadata: dict | None) -> bool:
    """The same for the grown-up sheet beside it, which a change leaves alone."""

    generation = (metadata or {}).get("generation") or {}
    return bool(generation.get("pair_traced", generation.get("traced")))


def _with_tracing(metadata: dict, *, traced: bool) -> dict:
    """The metadata for another version of the same doodle."""

    return {
        **metadata,
        "generation": {
            **(metadata.get("generation") or {}),
            "traced": traced,
            "pair_traced": _is_pair_traced(metadata),
        },
    }


def _style_for_change(saved_style: str) -> str:
    """The style to redraw the current doodle in: its own, whatever the
    homepage is set to now. An outline page must not come back shaded because
    the last thing drawn was a pencil picture, or the other way about."""

    drawn = _drawn_style(st.session_state.get("current_metadata"))
    if drawn in STYLE_PRESETS:
        return drawn
    return DEFAULT_STYLE if STYLE_PRESETS[saved_style].shaded else saved_style


def _set_current_artwork(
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
            processed_image=_quick_clean(raw, metadata),
            title=title or "Doodle",
            metadata=metadata,
        )
    st.session_state.current_doodle_id = doodle_id


def _current_doodle_id() -> str:
    """The id every favourite control acts on.

    A test or a restored session can plant current_raw in session state
    directly, without ever going through _set_current_artwork, leaving no id
    behind; and the folder behind a good id can be removed outside the app,
    which once made the heart crash writing to a folder that had gone.
    Recording it here, the moment something needs it, keeps both gaps in one
    place rather than in every caller.
    """

    if st.session_state.current_raw is None:
        return ""
    if not has_doodle(str(st.session_state.get("current_doodle_id", ""))):
        _set_current_artwork(
            st.session_state.current_raw,
            title=st.session_state.current_title,
            metadata=st.session_state.current_metadata,
        )
    return str(st.session_state.current_doodle_id)


def _slug(text: str, fallback: str = "doodle") -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return value[:64] or fallback


def _orientation_dimensions(orientation: str) -> tuple[float, float]:
    return (210.0, 297.0) if orientation == "Portrait" else (297.0, 210.0)


def _build_signature(
    image_bytes: bytes, kind: str, config: object, calibration: CalibrationProfile
) -> str:
    payload = {
        "kind": kind,
        "config": asdict(config),
        "calibration": calibration.to_dict(),
    }
    digest = hashlib.sha256()
    digest.update(image_bytes)
    digest.update(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    return digest.hexdigest()


def _start_version_chain(artwork) -> None:
    st.session_state.doodle_versions = history.start(artwork)
    st.session_state.current_version = 0


def _render_brand_home(where: str, *, centred: bool = False) -> None:
    """The wordmark, and it goes home when pressed.

    Every app with a logo in the corner has taught people that pressing it
    goes home. Streamlit cannot make a markdown block clickable and an anchor
    cannot be clicked in a test, so a real button is laid over the wordmark:
    it carries the label a screen reader announces, and the styling below
    makes it invisible.

    This is a function rather than four copies because it was three copies,
    and the two screens that drew the wordmark on their own — the saved
    doodles and the connection screen — each drew a dead one. Any screen
    wanting the wordmark now gets the route with it.
    """

    # The one place besides the homepage where injected styling is needed, and
    # for the same reason recorded there: the defect lives inside Streamlit's
    # own chrome and no native API reaches it. Nothing here changes what the
    # button does, only whether the parent sees a button or the wordmark.
    st.markdown(
        """
        <style>
          [class*="st-key-doodle-brand-"] {position:relative;}
          [class*="st-key-doodle-brand-"] [data-testid="stButton"] {
            position:absolute; inset:0; margin:0;
          }
          [class*="st-key-doodle-brand-"] [data-testid="stButton"] button {
            width:100%; height:100%; opacity:0; cursor:pointer;
            padding:0; min-height:0; border:none; background:transparent;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key=f"doodle-brand-{where}"):
        st.markdown(_doodle_logo("compact", centred=centred), unsafe_allow_html=True)
        if st.button(
            "Doodle, back to the homepage",
            key=f"top_brand_{where}",
            type="tertiary",
        ):
            _start_new_doodle()


def _render_top_bar(*, where: str) -> None:
    """Back and Forward, the logo, and the routes that must never be more
    than one click away.

    Starting a fresh doodle used to mean scrolling past the change box to a
    button at the very bottom, and reaching a saved doodle meant finding
    Doodle Studio first.
    """

    _render_nav_arrows(where=where)
    brand, history_col, favourites_col, fresh = st.columns([2.4, 1.4, 1.7, 1.3])
    with brand:
        _render_brand_home(where)
    with history_col:
        history_count = _saved_doodle_count()
        if st.button(
            "History",
            width="stretch",
            icon=":material/history:",
            key=f"top_history_{where}",
            disabled=not history_count,
            help="Every doodle you have made, kept on this computer."
            if history_count
            else "Nothing here yet.",
        ):
            st.session_state.screen = "history"
            st.rerun()
    with favourites_col:
        favourite_count = len(list_library_items(favourites_only=True))
        if st.button(
            f"Favourites ({favourite_count})" if favourite_count else "Favourites",
            width="stretch",
            icon=":material/favorite:",
            key=f"top_favourites_{where}",
            disabled=not favourite_count,
            help="The doodles you have kept, on this computer."
            if favourite_count
            else "No favourites yet.",
        ):
            st.session_state.screen = "favourites"
            st.rerun()
    with fresh:
        if st.button(
            "New doodle",
            width="stretch",
            icon=":material/add:",
            key=f"top_new_{where}",
        ):
            _start_new_doodle()


def _colour_key(image_bytes: bytes) -> str:
    return hashlib.sha256(image_bytes).hexdigest()


def _render_doodle_with_colours(
    image_bytes: bytes, *, key_prefix: str, detailed: bool = False
) -> None:
    """The picture, with the option of seeing it coloured in as a guide.

    A toddler deciding what colour water or grass should be has nothing to copy
    from a page of outlines. The coloured version is only ever shown on screen:
    the PDF that gets printed is always the line art, because the point of the
    thing is that a child colours it.
    """

    cache = st.session_state.setdefault("colour_previews", {})
    key = _colour_key(image_bytes)
    coloured = cache.get(key)
    # Keyed per sheet. One shared flag meant showing the colours on one sheet
    # showed them on the other, and a pair has two pictures a parent may well
    # want to look at differently.
    showing_key = f"showing_colours_{key_prefix}"
    showing = bool(st.session_state.get(showing_key)) and coloured is not None

    st.image(coloured if showing else image_bytes, width="stretch")
    if _is_shaded(st.session_state.get("current_metadata")):
        # Finished as it is: there are no outlines to suggest colours for.
        return

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)

    if showing:
        st.caption(
            "Suggested colours, for copying from. The page you print stays "
            "black and white."
        )
        if st.button(
            "Show the outlines",
            key=f"{key_prefix}_hide_colours",
            width="stretch",
            icon=":material/gesture:",
        ):
            st.session_state[showing_key] = False
            st.rerun()
        return

    if coloured is not None:
        if st.button(
            "Show suggested colours",
            key=f"{key_prefix}_show_colours",
            width="stretch",
            icon=":material/palette:",
        ):
            st.session_state[showing_key] = True
            st.rerun()
        return

    if not spec.supports_edit:
        st.caption(
            f"{spec.label} cannot colour a picture in. Connect OpenAI or Google Gemini to try it."
        )
        return

    if not st.button(
        "Colour it in for me",
        key=f"{key_prefix}_make_colours",
        width="stretch",
        icon=":material/palette:",
        help="Draws a coloured copy to compare against. Costs one generation, and is never printed.",
        disabled=not api_key,
    ):
        return
    colour_busy_key = f"busy_colour_{key_prefix}"
    if _drawing_already_in_flight(colour_busy_key):
        # A queued replay of a click already being handled.
        return

    settings = load_settings()
    model = _model_for(provider_id, spec, settings)

    try:
        with _mark_in_flight(colour_busy_key):
            with st.spinner("Choosing colours…"):
                artwork = refine_with_provider(
                    provider_id=provider_id,
                    api_key=api_key,
                    image_bytes=image_bytes,
                    prompt=build_colour_suggestion_prompt(
                        [
                            (name, appearance)
                            for _, name, _, _, appearance in _recorded_cast()
                        ],
                        detailed=detailed,
                    ),
                    model=model,
                    size=spec.portrait_size,
                )
    except GeneratorError as exc:
        _show_guidance(exc.code, detail=str(exc))
        return

    cache[key] = artwork.image_bytes
    st.session_state.colour_previews = cache
    st.session_state[showing_key] = True
    st.rerun()


def _scenes_with_grown_up_versions() -> list[GeneratedArtwork]:
    """Every scene just drawn, when there are several and each was to have a
    grown-up version. Those are laid out as scenes rather than alternatives."""

    candidates = st.session_state.get("candidates") or []
    paired = any(scene.grown_up for scene in candidates)
    return candidates if len(candidates) > 1 and paired else []


def _use_candidate(candidate: GeneratedArtwork) -> None:
    _adopt_artwork(
        candidate,
        st.session_state.current_metadata.get("concept", "Doodle"),
        characters=candidate.metadata.get("characters", []),
    )
    # Its own grown-up sheet or none, never the one from the scene before.
    st.session_state.pair_raw = candidate.grown_up
    _prepare_quick_outputs()
    _prepare_pair_outputs()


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
                key=f"home_style_pick_{_slug(name)}",
                type="primary" if picked else "tertiary",
                width="stretch",
                disabled=picked,
            ):
                st.session_state.home_style = name
                st.rerun()
            st.caption(STYLE_BLURBS.get(name, ""))
    return chosen


def _render_home_options() -> None:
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
    if _home_mode() == WORD_SEARCH_MODE:
        # Difficulty replaces the picture count, style and characters, none of
        # which a word search has. The model stays: it draws the clue pictures.
        with st.container(
            key="doodle-home-settings",
            horizontal=True,
            horizontal_alignment="center",
            vertical_alignment="center",
            gap="small",
        ):
            _render_word_search_difficulty(settings)
            _render_home_model_picker()
        return
    options = quick_drawing_options(settings)
    dropped = _dropped_picture()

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
    can_pair = get_provider(_active_provider_id()).max_reference_images >= 1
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
    cast = _characters()
    active_spec = get_provider(_active_provider_id())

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
            limit = active_spec.max_reference_images - (1 if _dropped_picture() else 0)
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
                    if _dropped_picture():
                        caption += " The picture you dropped takes one of its places."
                    st.caption(caption)
                    for character in cast:
                        ticked = character.id in chosen_ids
                        portrait_col, tick_col = st.columns(
                            [1, 4], vertical_alignment="center"
                        )
                        with portrait_col:
                            portrait = _character_portrait(character.id)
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
        _render_home_model_picker()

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
        save_settings({**settings, **chosen})


def _adopt_artwork(artwork, idea: str, *, characters: list[str]) -> None:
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

    _set_current_artwork(
        artwork.image_bytes,
        title=idea,
        metadata={
            "source": artwork.provider,
            "concept": idea,
            "prompt": artwork.prompt,
            "model": artwork.model,
            "generation": {**artwork.metadata, "characters": characters},
        },
    )
    _start_version_chain(artwork)


def _send_to_printer(pdf_bytes: bytes) -> None:
    """Open the browser's print dialogue on this PDF.

    Downloading was never the point of these files. Every layout in Doodle is
    measured in millimetres for a printer, so the button that finishes the job
    has to reach the print dialogue rather than the Downloads folder.
    """

    nonce = int(st.session_state.get("print_nonce", 0)) + 1
    st.session_state.print_nonce = nonce
    st.html(
        print_trigger_html(pdf_bytes, nonce=f"doodle-print-{nonce}"),
        unsafe_allow_javascript=True,
    )


def _render_export_row(
    pdf_bytes: bytes, *, file_name: str, key: str, label: str
) -> None:
    """The two things anyone wants from a finished picture, side by side.

    Saving the PDF used to live inside the "Nothing happened when I pressed
    print" panel, as the consolation prize for a browser that refused a print
    dialogue. It is not a consolation prize — wanting the file is as ordinary
    as wanting the printer, whether to print it somewhere else, keep it, or
    send it to somebody. It stands beside printing now, and the panel below
    keeps its own copy for the case it was written for.
    """

    print_col, save_col = st.columns(2)
    with print_col:
        if st.button(
            label,
            type="primary",
            width="stretch",
            icon=":material/print:",
            key=f"print_{key}",
        ):
            _send_to_printer(pdf_bytes)
    with save_col:
        st.download_button(
            "Save as a PDF",
            data=pdf_bytes,
            file_name=file_name,
            mime="application/pdf",
            width="stretch",
            icon=":material/download:",
            key=f"save_pdf_{key}",
        )


def _render_print_help(
    pdf_bytes: bytes, *, file_name: str, key: str, scale_note: bool = True
) -> None:
    """The scale warning, and a way out when the browser blocks printing."""

    if scale_note:
        st.caption(
            "In the print dialogue set Scale to 100% (Actual size) and turn off "
            "Fit to page, or the sizes will not come out as measured."
        )
    with st.expander("Nothing happened when I pressed print"):
        st.write(
            "Some browsers refuse to open a print dialogue on a page's behalf. "
            "Save the PDF and print it from Preview or Adobe Reader instead, "
            "using the same Actual size setting."
        )
        st.download_button(
            "Download the PDF",
            data=pdf_bytes,
            file_name=file_name,
            mime="application/pdf",
            width="stretch",
            key=f"download_pdf_{key}",
            icon=":material/download:",
        )


def _saved_doodle_count() -> int:
    return len(list_library_items())


def _open_doodle(item_id: str) -> bool:
    """Reopen a doodle from History or Favourites, on the result screen,
    ready to print — exactly where a freshly drawn one lands.

    Replaces the inline load the grid used to do itself, which opened the
    processed picture as though it were the raw one and left whatever
    version chain and pair the previous doodle had standing behind it.
    """

    _forget_shown_problems()
    loaded = load_doodle(item_id)
    if loaded is None:
        return False

    metadata = loaded.get("metadata", {})
    if metadata.get("kind") == "wordsearch":
        return _open_word_search(item_id, loaded)
    title = str(loaded.get("title", "Doodle"))
    _set_current_artwork(
        loaded["raw"], title=title, metadata=metadata, doodle_id=item_id
    )
    # A portrait or an old hand-saved entry has no scene idea behind it, but
    # "Draw this idea again" on the result screen always reads
    # generation_idea, so it falls back to the title rather than being left
    # empty (see FB-01 in tests/test_app_characters.py).
    st.session_state.generation_idea = metadata.get("concept") or title
    _start_version_chain(
        GeneratedArtwork(
            image_bytes=loaded["raw"],
            prompt=metadata.get("prompt", ""),
            provider=metadata.get("source", "Doodle"),
            model=metadata.get("model", ""),
            metadata={"traced": _is_traced(metadata)},
        )
    )
    st.session_state.candidates = []
    st.session_state.pair_raw = loaded["pair_raw"]
    _prepare_quick_outputs()
    _prepare_pair_outputs()
    st.session_state.screen = "result"
    return True


def _render_doodle_grid(*, favourites_only: bool, key_prefix: str) -> None:
    """The grid of doodles, shared by History, Favourites and the Studio tab.

    One picture, one screen: opening a doodle always lands on the result
    screen, ready to print, the same as a freshly drawn one.
    """

    items = list_library_items(favourites_only=favourites_only)
    if not items:
        if favourites_only:
            st.info(
                "No favourites yet. Press Add to favourites on a doodle to keep it here."
            )
        else:
            st.info("Nothing here yet. Every doodle you make will appear here.")
        return

    shown = items
    show_more = False
    if not favourites_only:
        limit = int(st.session_state.get("history_shown", 24))
        show_more = len(items) > limit
        shown = items[:limit]

    columns = st.columns(3)
    for index, item in enumerate(shown):
        with columns[index % 3]:
            with st.container(border=True):
                st.image(item["processed_path"], width="stretch")
                st.markdown(f"**{item.get('title', 'Untitled doodle')}**")
                created = item.get("created_at", "")
                try:
                    readable = datetime.fromisoformat(created).strftime(
                        "%d %b %Y, %H:%M"
                    )
                except ValueError:
                    readable = created
                st.caption(readable)
                source = item.get("metadata", {}).get("source", "Unknown source")
                model = item.get("metadata", {}).get("model", "")
                st.caption(
                    f"Source: {source} · {model}" if model else f"Source: {source}"
                )

                pending_key = f"{key_prefix}_pending_delete"
                if st.session_state.get(pending_key) == item["id"]:
                    # Deleting a doodle removes the only copy, so the second
                    # click is the one that does it.
                    st.warning("Delete this doodle? This cannot be undone.")
                    if is_favourite(item):
                        st.caption("It is one of your favourites.")
                    confirm_col, cancel_col = st.columns(2)
                    with confirm_col:
                        if st.button(
                            "Delete for good",
                            key=f"{key_prefix}_confirm_delete_{item['id']}",
                            width="stretch",
                            icon=":material/delete_forever:",
                        ):
                            delete_library_item(item["id"])
                            if item["id"] == st.session_state.get("current_doodle_id"):
                                _clear_current_doodle()
                            st.session_state[pending_key] = ""
                            st.rerun()
                    with cancel_col:
                        if st.button(
                            "Keep it",
                            key=f"{key_prefix}_cancel_delete_{item['id']}",
                            width="stretch",
                        ):
                            st.session_state[pending_key] = ""
                            st.rerun()
                    continue

                open_col, favourite_col, delete_col = st.columns(3)
                with open_col:
                    # An on_click callback rather than the usual "if clicked,
                    # mutate, rerun" body: _open_doodle sets generation_idea,
                    # and the Studio route (where this grid also renders, as
                    # the Favourites tab) has already instantiated a widget
                    # with that same key earlier in this run by the time the
                    # button's own branch would run. A callback runs before
                    # the rerun, while the key is still free — the same
                    # reason _apply_sheet_margin is wired this way.
                    st.button(
                        "Open",
                        key=f"{key_prefix}_open_{item['id']}",
                        width="stretch",
                        icon=":material/open_in_new:",
                        on_click=_open_doodle,
                        args=(item["id"],),
                    )
                with favourite_col:
                    item_is_favourite = is_favourite(item)
                    # Shorter than the result screen's wording: a third of a
                    # tile cut "Remove from favourites" down to "Remove fr…".
                    if st.button(
                        "Unfavourite" if item_is_favourite else "Favourite",
                        key=f"{key_prefix}_favourite_{item['id']}",
                        width="stretch",
                        icon=":material/heart_minus:"
                        if item_is_favourite
                        else ":material/favorite:",
                    ):
                        set_favourite(item["id"], not item_is_favourite)
                        st.rerun()
                with delete_col:
                    if st.button(
                        "Delete",
                        key=f"{key_prefix}_delete_{item['id']}",
                        width="stretch",
                        icon=":material/delete:",
                    ):
                        st.session_state[pending_key] = item["id"]
                        st.rerun()

    if show_more:
        if st.button(
            "Show more",
            key=f"{key_prefix}_show_more",
            width="stretch",
        ):
            st.session_state.history_shown = int(st.session_state.history_shown) + 24
            st.rerun()


def _render_history_screen() -> None:
    _render_top_bar(where="history")
    st.header("History")
    st.caption(
        f"Every doodle you have made, newest first, kept on this computer in {data_root()}."
    )

    _render_doodle_grid(favourites_only=False, key_prefix="history")

    if not list_library_items():
        return

    st.divider()
    if st.session_state.get("pending_clear_history"):
        st.warning("Clear every doodle that is not a favourite? This cannot be undone.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button(
                "Clear history",
                width="stretch",
                icon=":material/delete_sweep:",
            ):
                clear_history_keep_favourites()
                if not has_doodle(str(st.session_state.get("current_doodle_id", ""))):
                    _clear_current_doodle()
                st.session_state.pending_clear_history = False
                st.rerun()
        with cancel_col:
            if st.button("Keep them", width="stretch"):
                st.session_state.pending_clear_history = False
                st.rerun()
    elif st.button(
        "Clear history, keep favourites",
        icon=":material/delete_sweep:",
    ):
        st.session_state.pending_clear_history = True
        st.rerun()


def _render_favourites_screen() -> None:
    _render_top_bar(where="favourites")
    st.header("Favourites")
    st.caption("The doodles you have kept, on this computer.")

    _render_doodle_grid(favourites_only=True, key_prefix="favourites")


# The segmented control speaks the way a parent would ("A toy"); the storage
# layer speaks its own fixed vocabulary. Built from CHARACTER_KINDS, not
# hardcoded, so the two cannot drift apart if a kind is ever added there.
CHARACTER_KIND_LABELS = dict(
    zip(("A person", "A toy", "Something else"), CHARACTER_KINDS)
)


# The short fields Ollie chose on 2 December 2026, beside "Always has" (the
# old "What makes them recognisable") and "How they really look". Age and
# height set sizes in a group scene, which nothing told the model before.
_DETAIL_BOXES = (
    ("age", "Age", "2"),
    ("height", "Height", "Shorter than Naomi"),
    ("usually", "Usually wears or carries", "A star hairclip, blue dungarees"),
    ("never", "Never draw them with", "A fringe, freckles"),
    ("other", "Anything else", "Loves dinosaurs, a gap in her front teeth"),
)


def _detail_boxes(*, key_for, character=None) -> dict[str, str]:
    """The short description fields, returning what each now holds."""

    values: dict[str, str] = {}
    age_col, height_col = st.columns(2)
    for (field, label, example), column in zip(
        _DETAIL_BOXES, (age_col, height_col, st, st, st)
    ):
        values[field] = column.text_input(
            label,
            value=getattr(character, field) if character is not None else "",
            key=key_for(field),
            placeholder=example,
        )
    return values


_VERDICT_LABELS = {
    GREAT: ":green[:material/check_circle: Great]",
    USABLE: ":orange[:material/info: Usable]",
    NO_HELP: ":red[:material/cancel: Won't help]",
}
_ANGLE_LABELS = {
    "front": "from the front",
    "part turned": "part turned",
    "side": "from the side",
}
_PHOTOS_PER_ROW = 3


def _read_one_photo(
    photo: bytes, which: int | None
) -> tuple[PhotoCheck | None, bytes | None]:
    try:
        return read_photo(photo, which=which)
    except ValueError as exc:
        return PhotoCheck(NO_HELP, (str(exc),)), None


def _read_photos(
    photos: list[bytes], which: list[int | None]
) -> list[tuple[PhotoCheck | None, bytes | None]]:
    """The check and close-up for each photo, each worked out once.

    Kept for the session because every click on the form reruns the script,
    and read several at a time because opening a full-size phone photo takes a
    second or two.
    """

    cache = st.session_state.setdefault("photo_reads", {})
    keys = [
        (hashlib.sha256(photo).hexdigest(), choice)
        for photo, choice in zip(photos, which)
    ]
    waiting = {
        key: photo for key, photo in zip(keys, photos) if key not in cache
    }
    if waiting:
        with st.spinner("Looking for their face…"):
            with ThreadPoolExecutor(max_workers=3) as pool:
                read = pool.map(
                    _read_one_photo,
                    waiting.values(),
                    [choice for _digest, choice in waiting],
                )
                cache.update(zip(waiting, read))
    found = [cache[key] for key in keys]
    while len(cache) > 4 * MAX_PHOTOS:
        cache.pop(next(iter(cache)))
    return found


_PHOTO_NOT_LOOKED_AT = (
    "Doodle could not check for sunglasses, hands or anything else in the way, so "
    "look for those yourself."
)


def _look_over(
    reads: list[tuple[PhotoCheck | None, bytes | None]],
) -> list[tuple[PhotoCheck | None, bytes | None]]:
    """The same checks, corrected by looking for what cannot be measured:
    sunglasses, a hand across the face, face paint, the wrong person.

    Ollie, 21 December 2026: "what if theres multiple people in the shot? what
    if the subject is far away or with a huge distraction?"
    """

    places = [
        index
        for index, (check, close_up) in enumerate(reads)
        if close_up and check and check.helps
    ]
    provider_id = _active_provider_id()
    api_key, _source = _provider_key(provider_id)
    if not places or not api_key or not get_provider(provider_id).text_model:
        return reads
    close_ups = [reads[index][1] for index in places]
    digest = hashlib.sha256(
        b"".join(hashlib.sha256(close_up).digest() for close_up in close_ups)
    ).hexdigest()
    looks = st.session_state.setdefault("photo_looks", {})
    if digest not in looks:
        try:
            with st.spinner("Checking nothing is in the way…"):
                looks[digest] = whats_in_the_way(
                    close_ups, provider_id=provider_id, api_key=api_key
                )
        except (GeneratorError, ValueError) as exc:
            looks[digest] = None
            model_watch.record_problem(
                "photo look", _PHOTO_NOT_LOOKED_AT, exc, provider_id
            )
    found = looks[digest]
    if found is None:
        # Never let a check that did not happen pass for one that found nothing.
        st.caption(f"{_PHOTO_NOT_LOOKED_AT}{_because('photo look')}")
        return reads
    checked = list(reads)
    for index, seen in zip(places, found):
        check, close_up = reads[index]
        checked[index] = (with_a_look(check, seen), close_up)
    return checked


def _keep_the_best(
    reads: list[tuple[PhotoCheck | None, bytes | None]],
) -> list[int]:
    """Which photos to draw from, best first. With nothing good to go on, a
    poor face still beats no face at all."""

    return best_first([check for check, _close_up in reads]) or [
        index for index, (_check, close_up) in enumerate(reads) if close_up
    ]


def _photo_check(uploads, *, key: str) -> tuple[list, tuple[bytes, ...], SetCheck]:
    """Say which photos will help draw somebody, and why the others will not.

    Ollie, 21 December 2026: "there needs to be a better way of knowing whether
    the photo uploaded will help us build the drawn character". What is shown
    is the close-up the drawing is made from, so a wrong face, a hat over the
    eyes or somebody else's child is plain before anything is paid for.

    Returns the photos worth keeping, best first, their close-ups, and the
    answer for the set.
    """

    photos = [upload.getvalue() for upload in uploads]
    pick_keys = [
        f"{key}_who_{hashlib.sha256(photo).hexdigest()[:12]}" for photo in photos
    ]
    picked = [st.session_state.get(pick_key) for pick_key in pick_keys]
    reads = _look_over(
        _read_photos(photos, [place - 1 if place else None for place in picked])
    )

    for start in range(0, len(reads), _PHOTOS_PER_ROW):
        row = range(start, min(start + _PHOTOS_PER_ROW, len(reads)))
        for column, index in zip(st.columns(_PHOTOS_PER_ROW), row):
            check, close_up = reads[index]
            with column:
                if close_up is not None:
                    st.image(close_up, width="stretch")
                else:
                    st.caption(uploads[index].name)
                angle = _ANGLE_LABELS.get(check.angle, "")
                st.markdown(
                    _VERDICT_LABELS[check.verdict] + (f", {angle}" if angle else "")
                )
                for note in check.notes:
                    st.caption(note)
                if len(check.faces) > 1:
                    if not picked[index]:
                        # Two people drawn as one is nobody at all.
                        st.caption(
                            f":orange[{len(check.faces)} people are in this one. "
                            "Doodle has guessed the largest face.]"
                        )
                    st.segmented_control(
                        "Which one is them, counting from the left?",
                        list(range(1, len(check.faces) + 1)),
                        default=check.faces.index(check.face) + 1,
                        key=pick_keys[index],
                    )

    checks = [check for check, _close_up in reads]
    verdict = check_set(checks)
    message = f"**{verdict.headline}** {verdict.advice}".strip()
    if verdict.ready:
        st.success(message, icon=":material/check:")
    else:
        st.warning(message, icon=":material/add_a_photo:")

    kept = _keep_the_best(reads)
    if 0 < len(kept) < len(reads):
        st.caption("The ones that won't help are left out of the drawing.")
    if not kept:
        return list(uploads), (), verdict
    return (
        [uploads[index] for index in kept],
        tuple(reads[index][1] for index in kept),
        verdict,
    )


def _choose_photos(
    uploads, *, key: str, kind: str
) -> tuple[list, tuple[bytes, ...], SetCheck | None]:
    """Show the photos chosen for one character and what each one offers.

    Only a person's face can be judged this way, and only where the computer
    has a face detector. Otherwise the photos are shown as they are and a text
    model is asked where the face is, as before.
    """

    if kind == "person" and can_find_faces() and 0 < len(uploads) <= MAX_PHOTOS:
        return _photo_check(uploads, key=key)
    _show_photo_set(uploads)
    return list(uploads), _face_close_ups_picker(uploads, key=key), None


def _likeness_on_file(
    character,
) -> tuple[tuple[bytes, ...], tuple[bytes, ...], SetCheck | None]:
    """A saved character's photos and close-ups, cut again if they are bad.

    Close-ups saved before 21 December 2026 were cut where a text model
    guessed the face was, and one of Aria's shows her dress.
    """

    photos = load_character_photos(character.id)
    faces = load_character_faces(character.id)
    if character.kind != "person" or not can_find_faces():
        return photos, faces, None

    def shows_a_face(check: PhotoCheck | None) -> bool:
        return (
            check is not None
            and check.helps
            and check.face is not None
            and check.face.bottom - check.face.top > 0.3
        )

    # Read as they are: these are close-ups already, cut from the right person.
    reads = [(_read_one_photo(face, None)[0], face) for face in faces]
    if not reads or not all(shows_a_face(check) for check, _face in reads):
        reads = _read_photos(list(photos), [None] * len(photos))
    reads = _look_over(reads)
    kept = _keep_the_best(reads)
    verdict = check_set([check for check, _close_up in reads])
    if verdict.strong and character.photos == "weak":
        # A close-up is enlarged, so a face too small in its photo no longer
        # looks it. What the photos themselves showed stands until they change.
        verdict = replace(verdict, strong=False, advice=character.photo_advice)
    return photos, tuple(reads[index][1] for index in kept) or faces, verdict


def _pictures_on_file(character) -> tuple[bytes, ...]:
    """What to show a model of somebody saved: close-ups for a person, because
    the photo may hold the whole family, and the photos of anything else."""

    photos, faces, _verdict = _likeness_on_file(character)
    return faces if character.kind == "person" and can_find_faces() and faces else photos


def _photos_or_drawing(name: str, *, good: bool, advice: str) -> str:
    """What to do about a drawing that does not look like somebody.

    Ollie, 21 December 2026: "how does the user know if the issue is with the
    photo or with the model".
    """

    if good:
        return (
            f"**The photos are good enough.** If this isn't {name}, the drawing is "
            "at fault, so say what is wrong or draw it again."
        )
    return (
        f"**The photos are the weak point.** {advice} Drawing {name} again from the "
        "same photos won't get much closer."
    )


_CLOSE_UP_ROOM = {"Tighter": 0.75, "As found": 1.0, "Looser": 1.4}


def _face_close_ups_picker(uploads, *, key: str) -> tuple[bytes, ...]:
    """Find the face in every photo and offer a close-up of each.

    Ollie, 2 December 2026: crop to head and shoulders automatically, with a
    way to adjust it, and from every photo, not only the first. The faces are
    found in one request by the same vision model that describes the photos,
    because no face-detection library is installed. Each close-up is cut from
    its full-size upload, so the face keeps every pixel the phone gave it. A
    photo whose face is not found gets no close-up; with none found there is
    nothing to show, and the portrait is drawn from the photos alone.
    """

    if not uploads or len(uploads) > MAX_PHOTOS:
        return ()
    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    if not (api_key and spec.text_model):
        return ()

    originals = [upload.getvalue() for upload in uploads]
    digest = hashlib.sha256(
        b"".join(hashlib.sha256(original).digest() for original in originals)
    ).hexdigest()
    found = st.session_state.get(f"{key}_found")
    if not found or found[0] != digest:
        _forget_shown_problems()
        try:
            # The shrunk copies: a box is in fractions of its picture, so it
            # fits the full-size original just as well, and a 34 MB phone PNG
            # would otherwise be sent whole just to be measured.
            boxes = locate_faces(
                [_prepared_photo(original) for original in originals],
                provider_id=provider_id,
                api_key=api_key,
            )
        except (ValueError, GeneratorError) as exc:
            boxes = [None] * len(originals)
            model_watch.record_problem(
                "close-ups",
                "No close-up of the face was cut from the photos, so the portrait may "
                "be less like them.",
                exc,
                provider_id,
            )
        found = (digest, tuple(boxes))
        st.session_state[f"{key}_found"] = found
    pairs = [(original, box) for original, box in zip(originals, found[1]) if box]
    if not pairs:
        return ()

    choice = st.segmented_control(
        "Face close-ups",
        [*_CLOSE_UP_ROOM, "Don't use"],
        default="As found",
        key=key,
        help=(
            "Their portrait copies the face from these close-ups and their "
            "hair, build and colouring from the full photos. Make them tighter "
            "or looser if a head is cut off or lost in the background."
        ),
    )
    if choice == "Don't use":
        return ()
    room = _CLOSE_UP_ROOM.get(choice or "As found", 1.0)
    close_ups: list[bytes] = []
    for original, box in pairs:
        try:
            close_ups.append(_cut_close_up(original, box, room))
        except ValueError:
            continue
    for column, close_up in zip(st.columns(MAX_PHOTOS + 2), close_ups):
        column.image(close_up, width="stretch")
    if len(pairs) < len(originals):
        st.caption(
            f"No face was found in {len(originals) - len(pairs)} of the photos, "
            "so those are used whole."
        )
    return tuple(close_ups)


def _portrait_references(
    photos: tuple[bytes, ...], faces: tuple[bytes, ...], limit: int
) -> tuple[tuple[bytes, ...], tuple[bytes, ...]]:
    """The close-ups and photos that fit in one drawing request.

    Google's image model takes four pictures, so three photos and three
    close-ups cannot all go: keep close-ups and photos about evenly, the
    face's detail and the hair and build both represented, and always at
    least one whole photo.
    """

    if len(faces) + len(photos) <= limit:
        return faces, photos
    kept_faces = min(len(faces), max(limit - len(photos), limit // 2))
    kept_photos = min(len(photos), max(1, limit - kept_faces))
    return faces[: limit - kept_photos][:kept_faces], photos[:kept_photos]


def _prepared_photos(uploads) -> tuple[bytes, ...]:
    """Every chosen photo, stripped and sized, or a plain refusal of too many."""

    if len(uploads) > MAX_PHOTOS:
        raise ValueError(
            f"Choose up to six photos of one person. You chose {len(uploads)}."
        )
    return tuple(_prepared_photo(upload.getvalue()) for upload in uploads)


# Cached because every click on the form reruns the script, and shrinking or
# cropping a 34 MB phone PNG each time made the form crawl.
@st.cache_data(max_entries=12, show_spinner=False)
def _prepared_photo(photo: bytes) -> bytes:
    return prepare_photo(photo)


@st.cache_data(max_entries=12, show_spinner=False)
def _cut_close_up(photo: bytes, box: tuple[float, ...], room: float) -> bytes:
    return face_close_up(photo, box, room=room)


def _show_photo_set(uploads) -> None:
    """Show every chosen photo, so it is plain that all of them are used.

    Ollie, 2 December 2026: with three photos chosen, the screen showed only
    the close-up of the first, which read as the other two being ignored.
    Small photos get one quiet line rather than a yellow warning each: his
    480 × 640 photos of Aria had her face clear and large enough to draw,
    and three warnings made a usable set look broken. The size of the photo
    says little about the size of the face in it.
    """

    if not uploads:
        return
    # Shown from the very copies the drawing is sent, at full width in narrow
    # columns, so opening one full screen shows exactly what the AI receives.
    # A fixed pixel width had Streamlit shrink them to thumbnails, and Ollie
    # could not tell whether the model was sent those (2 December 2026).
    for column, upload in zip(st.columns(MAX_PHOTOS + 2), uploads):
        with column:
            try:
                column.image(_prepared_photo(upload.getvalue()), width="stretch")
            except ValueError:
                column.caption(f"{upload.name} could not be read.")
    note = (
        "All of these are used for the drawing."
        if len(uploads) > 1
        else "This photo is used for the drawing."
    )
    note += (
        f" Each is sent at up to {MAX_PHOTO_EDGE_PX:,} pixels on its long side,"
        " and the face close-up below is cut from the full-size original."
    )
    sizes = [photo_size(upload.getvalue()) for upload in uploads]
    if any(size and max(size) < SMALL_PHOTO_EDGE_PX for size in sizes):
        note += (
            " Some are small, which is fine when the face is clear; a larger "
            "photo gives the drawing a little more detail."
        )
    st.caption(note)


def _cost(drawings: int) -> str:
    return f"Costs {'one generation' if drawings == 1 else f'{drawings} generations'}"


def _portrait_choice_count() -> int:
    """How many portraits to draw for a parent to pick from.

    Three by default (Ollie, 2 December 2026): each drawing varies, and only
    the parent can judge which one looks like their child. At one the screen
    draws and saves straight away, as it did before.
    """

    try:
        count = int(load_settings().get("character_portrait_choices", 3))
    except (TypeError, ValueError):
        count = 3
    return min(max(count, 1), 4)


def _draw_character_portraits(
    photos: tuple[bytes, ...],
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    *,
    count: int = 1,
    faces: tuple[bytes, ...] = (),
) -> list[tuple[str, GeneratedArtwork]]:
    """Draw a character's faithful portrait from their photographs, for anybody
    who has no character sheets,
    `count` times at once so a choice of three takes as long as one, each
    with a different expression (Ollie, 2 December 2026), labelled.

    Uses the provider's square size, not its portrait size: a portrait is
    nothing but a face, and a face is the most badge-shaped thing Doodle draws.
    The request is built here, on the script's own thread, because it reads
    the session; only the provider calls go to the pool. Whatever succeeds is
    offered, and only when every one fails is the first failure raised.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    settings = load_settings()
    faces, photos = _portrait_references(
        tuple(photos), tuple(faces), spec.max_reference_images
    )

    def request(expression: str) -> dict:
        return dict(
            provider_id=provider_id,
            api_key=api_key,
            prompt=build_character_portrait_prompt(
                name,
                kind,
                marks,
                appearance,
                photo_count=len(photos),
                close_ups=len(faces),
                expression=expression,
            ),
            reference_images=faces + photos,
            model=_model_for(provider_id, spec, settings),
            size=spec.square_size,
            # A portrait is drawn once and copied into every picture after
            # it, so it always gets the most careful drawing (Ollie, 2
            # December 2026, asking for more effort on the expressions).
            quality=PORTRAIT_QUALITY,
        )

    if count <= 1:
        return [("", refine_with_provider(**request(DEFAULT_PORTRAIT_EXPRESSION)))]
    expressions = [
        PORTRAIT_EXPRESSIONS[index % len(PORTRAIT_EXPRESSIONS)]
        for index in range(count)
    ]
    return _drawn_together(
        [(label, request(sentence)) for label, sentence in expressions]
    )


def _drawn_together(
    requests: list[tuple[str, dict]],
) -> list[tuple[str, GeneratedArtwork]]:
    """Several drawings at once, labelled. Whatever succeeds is returned, and
    only when every one fails is the first failure raised."""

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        futures = [
            (label, pool.submit(refine_with_provider, **request))
            for label, request in requests
        ]
    drawn: list[tuple[str, GeneratedArtwork]] = []
    failures: list[GeneratorError] = []
    for label, future in futures:
        try:
            drawn.append((label, future.result()))
        except GeneratorError as exc:
            failures.append(exc)
    if not drawn:
        raise failures[0]
    return drawn


# Where each head sits on the expression sheet, in the order a portrait of it
# is offered: the cheerful ones first, the rest when somebody asks for more.
_SHEET_HEADS = (
    (0, "Smiling"),
    (1, "Laughing"),
    (5, "Cheeky"),
    (2, "Amazed"),
    (3, "Concentrating"),
    (4, "Worried"),
)


def _trace_portraits(
    pending: dict, *, count: int
) -> list[tuple[str, GeneratedArtwork]]:
    """Outline portraits traced from the heads on somebody's sheets.

    Traced, not drawn again: asked for a fresh outline portrait, the model
    invents a rounder, more ordinary child (Ollie, 21 December 2026).
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    sheets = pending["sheets"]
    if len(sheets) > 1:
        heads = cut_heads(sheets[1], across=3, down=2)
        # Asked again, move on to expressions not offered yet.
        offered = set(pending.get("labels") or ())
        ordered = sorted(_SHEET_HEADS, key=lambda head: head[1] in offered)
        chosen = [(label, heads[place]) for place, label in ordered[:count]]
    else:
        chosen = [("", cut_heads(sheets[0], across=4)[0])]
    return _drawn_together(
        [
            (
                label,
                dict(
                    provider_id=provider_id,
                    api_key=api_key,
                    prompt=build_traced_portrait_prompt(pending["name"]),
                    reference_images=(head,),
                    model=_model_for(provider_id, spec, load_settings()),
                    size=spec.square_size,
                    quality=PORTRAIT_QUALITY,
                ),
            )
            for label, head in chosen
        ]
    )


def _draw_character_sheets(
    pending: dict, *, correction: str = ""
) -> tuple[dict, list[tuple[str, GeneratedArtwork]]]:
    """A person's character sheets, and portraits traced from them.

    Their head from four sides comes first, because the expressions are drawn
    from it, and the portraits from those. A correction goes with the last
    attempt, so what was right about it stays.
    """

    _forget_shown_problems()
    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    name, close_ups = pending["name"], tuple(pending["faces"])
    shared = dict(
        provider_id=provider_id,
        api_key=api_key,
        model=_model_for(provider_id, spec, load_settings()),
        size=spec.landscape_size,
        quality=PORTRAIT_QUALITY,
    )
    last = tuple(pending.get("sheets", ()))[:1] if correction.strip() else ()
    seen = close_ups[: spec.max_reference_images - len(last)]
    with st.spinner("1 of 3: four sides…", show_time=True):
        angles = refine_with_provider(
            prompt=build_angle_sheet_prompt(
                name, pending["brief"], close_ups=len(seen), correction=correction
            ),
            reference_images=(*seen, *last),
            **shared,
        ).image_bytes

    seen = close_ups[: spec.max_reference_images - 1]
    with st.spinner("2 of 3: six faces…", show_time=True):
        try:
            sheets = (
                angles,
                refine_with_provider(
                    prompt=build_expression_sheet_prompt(name, close_ups=len(seen)),
                    reference_images=(angles, *seen),
                    **shared,
                ).image_bytes,
            )
        except GeneratorError as exc:
            # Scenes manage without it. The likeness is in the angles.
            sheets = (angles,)
            model_watch.record_problem(
                "expressions",
                f"{name}'s six expressions were not drawn, so pictures will have to "
                "guess how their face moves.",
                exc,
                provider_id,
            )

    pending = {**pending, "sheets": sheets, "labels": []}
    with st.spinner("3 of 3: portraits…", show_time=True):
        try:
            artworks = _trace_portraits(pending, count=_portrait_choice_count())
        except GeneratorError as exc:
            # The sheets are drawn and paid for, so they are still offered, with
            # a button to try the portraits again.
            artworks = []
            model_watch.record_problem(
                "portraits",
                f"{name}'s sheets are drawn but the portraits are not. Draw those "
                "again below.",
                exc,
                provider_id,
            )
    return pending, artworks


def _draw_and_offer(pending: dict, *, spinner: str) -> None:
    """Draw somebody the best way their photos allow, and offer the result."""

    if pending["kind"] == "person" and pending["faces"] and can_find_faces():
        pending, artworks = _draw_character_sheets(pending)
    else:
        with st.spinner(spinner):
            artworks = _draw_character_portraits(
                pending["photos"],
                pending["name"],
                pending["kind"],
                pending["brief"],
                pending["appearance"],
                count=_portrait_choice_count(),
                faces=pending["faces"],
            )
    _offer_or_use_portraits(pending, artworks)


def _redraw_character(character) -> None:
    busy_key = f"busy_redraw_{character.id}"
    if _drawing_already_in_flight(busy_key):
        return
    try:
        with _mark_in_flight(busy_key):
            photos, faces, verdict = _likeness_on_file(character)
            _draw_and_offer(
                {
                    "target": character.id,
                    "name": character.name,
                    "kind": character.kind,
                    "brief": character_brief(character),
                    "appearance": character.appearance,
                    "photos": photos,
                    "faces": faces,
                    "verdict": verdict,
                },
                spinner=f"Redrawing {character.name}…",
            )
    except GeneratorError as exc:
        _show_guidance(exc.code, detail=str(exc))


@st.cache_data(show_spinner=False, max_entries=32)
def _cached_sheet_previews(character_id: str, drawn_at_ns: int) -> tuple[bytes, ...]:
    previews = []
    for sheet in load_character_sheets(character_id):
        try:
            with Image.open(BytesIO(sheet)) as image:
                image.thumbnail((900, 900))
                buffer = BytesIO()
                image.convert("L").save(buffer, "JPEG", quality=88)
        except OSError:
            continue
        previews.append(buffer.getvalue())
    return tuple(previews)


def _sheet_previews(character_id: str) -> tuple[bytes, ...]:
    """A character's sheets, small. Their portrait is always saved with them,
    so its date says when these need reading again."""

    return _cached_sheet_previews(character_id, character_portrait_mtime(character_id))


def _remember_photos(character_id: str, verdict: SetCheck | None) -> None:
    if verdict is not None:
        note_photo_check(character_id, good=verdict.strong, advice=verdict.advice)


def _save_new_character(pending: dict, portrait: bytes) -> None:
    character_id = save_character(
        photo=pending["photos"][0],
        extra_photos=pending["photos"][1:],
        portrait=portrait,
        name=pending["name"],
        kind=pending["kind"],
        marks=pending["marks"],
        appearance=pending["appearance"],
        faces=pending.get("faces", ()),
        sheets=pending.get("sheets", ()),
        **pending["details"],
    )
    _remember_photos(character_id, pending.get("verdict"))
    # Adding someone to the cast is its own action, not a doodle in
    # disguise: stay here, naming who was added, rather than jump to a
    # screen headed "Your Doodle is ready" for a picture with no scene.
    st.session_state.character_notice = f"{pending['name']} is in your characters now."
    if pending.get("duplicate"):
        st.session_state.character_duplicate_notice = (
            f'Another character is already named "{pending["name"]}". Doodle '
            "keeps both — their photograph is what tells them apart in "
            "the picker."
        )


def _use_portrait(pending: dict, portrait: bytes) -> None:
    """Save the chosen portrait: a new character, or a redraw's replacement."""

    if pending["target"]:
        sheets = pending.get("sheets", ())
        update_character_portrait(
            pending["target"],
            portrait,
            sheets=sheets,
            faces=pending["faces"] if sheets else (),
        )
        _remember_photos(pending["target"], pending.get("verdict"))
        # A repair to the cast, like "Save changes" beside it, not a doodle:
        # stay here, naming who was redrawn.
        st.session_state.character_notice = (
            f"{pending['name']}'s portrait has been redrawn."
        )
    else:
        _save_new_character(pending, portrait)


def _choices(pending: dict, artworks: list[tuple[str, GeneratedArtwork]]) -> dict:
    return {
        **pending,
        "candidates": [artwork.image_bytes for _label, artwork in artworks],
        "labels": [label for label, _artwork in artworks],
    }


def _offer_or_use_portraits(
    pending: dict, artworks: list[tuple[str, GeneratedArtwork]]
) -> None:
    # Sheets are always looked at first: every later picture depends on them.
    if len(artworks) == 1 and not pending.get("sheets"):
        _use_portrait(pending, artworks[0][1].image_bytes)
    else:
        st.session_state.portrait_choices = _choices(pending, artworks)
    st.rerun()


def _render_sheet_review(pending: dict) -> None:
    """The character sheets beside the photo they came from, and a way to say
    what is wrong with them.

    Only somebody who knows the person can judge this. Two text models were
    asked to on 21 December 2026 and gave the old portrait of Aria and the new
    one the same marks.
    """

    name, sheets = pending["name"], pending["sheets"]
    st.subheader(f"Is this {name}?")
    st.caption(
        "Every picture they appear in is drawn from these, so this is the "
        "place to get them right."
    )
    photo_col, angles_col = st.columns([1, 3], vertical_alignment="center")
    photo_col.image(pending["faces"][0], width="stretch", caption="Their photo")
    angles_col.image(sheets[0], width="stretch", caption="From four sides")
    if len(sheets) > 1:
        st.image(sheets[1], width="stretch", caption="Six expressions")
    _render_new_problems()
    verdict = pending.get("verdict")
    if verdict is not None:
        message = _photos_or_drawing(name, good=verdict.strong, advice=verdict.advice)
        if verdict.strong:
            st.info(message, icon=":material/photo_camera:")
        else:
            st.warning(message, icon=":material/add_a_photo:")
    with st.form("correct_sheets"):
        correction = st.text_input(
            "Anything not quite them?",
            placeholder="Her chin is smaller and her eyebrows are lighter",
            help="Leave it empty to have another go from the photos alone.",
        )
        again = st.form_submit_button(
            "Draw the sheets again",
            width="stretch",
            icon=":material/refresh:",
            help=f"{_cost(2 + _portrait_choice_count())}.",
        )
    if again and not _drawing_already_in_flight("busy_more_portraits"):
        try:
            with _mark_in_flight("busy_more_portraits"):
                redrawn, artworks = _draw_character_sheets(
                    pending, correction=correction
                )
        except GeneratorError as exc:
            _show_guidance(exc.code, detail=str(exc))
        else:
            st.session_state.portrait_choices = _choices(redrawn, artworks)
            st.rerun()


def _render_portrait_choices() -> bool:
    """The portraits drawn for one character, side by side, to pick from.

    Shown instead of the rest of the screen until a portrait is chosen or the
    choice cancelled, so nothing else can be pressed with three paid drawings
    waiting. Returns whether it was shown.
    """

    pending = st.session_state.get("portrait_choices")
    if not pending:
        return False

    candidates = pending["candidates"]
    if pending.get("sheets"):
        _render_sheet_review(pending)
        st.subheader(f"Pick a portrait of {pending['name']}")
        st.caption(
            "This is the picture Doodle shows for them, and the one that opens "
            "as a doodle. Picking it saves the sheets above with it."
        )
    else:
        st.subheader(f"Which one looks most like {pending['name']}?")
        st.caption(
            "Every picture they appear in copies their face from the one you "
            "pick, so choose the closest likeness. Their expression still changes "
            "to suit each scene: a smile here does not mean smiling in every "
            "picture."
        )
    labels = pending.get("labels") or [""] * len(candidates)
    # None at all when the sheets were drawn and the portraits then failed.
    wanted = len(candidates) or _portrait_choice_count()
    for index, (column, candidate, label) in enumerate(
        zip(st.columns(wanted), candidates, labels)
    ):
        with column:
            st.image(candidate, width="stretch", caption=label or None)
            if st.button(
                "Use this one",
                key=f"pick_portrait_{index}",
                width="stretch",
                type="primary",
            ):
                st.session_state.portrait_choices = None
                _use_portrait(pending, candidate)
                st.rerun()

    more_col, cancel_col = st.columns(2)
    with more_col:
        if st.button(
            f"Draw {wanted} more" if candidates else "Draw the portraits",
            key="draw_more_portraits",
            width="stretch",
            icon=":material/refresh:",
            help=f"{_cost(wanted)}.",
        ) and not _drawing_already_in_flight("busy_more_portraits"):
            try:
                with _mark_in_flight("busy_more_portraits"):
                    with st.spinner(f"Drawing {pending['name']} again…"):
                        artworks = (
                            _trace_portraits(pending, count=wanted)
                            if pending.get("sheets")
                            else _draw_character_portraits(
                                pending["photos"],
                                pending["name"],
                                pending["kind"],
                                pending["brief"],
                                pending["appearance"],
                                count=wanted,
                                faces=pending.get("faces", ()),
                            )
                        )
            except GeneratorError as exc:
                _show_guidance(exc.code, detail=str(exc))
            else:
                st.session_state.portrait_choices = _choices(pending, artworks)
                st.rerun()
    with cancel_col:
        if st.button(
            "Cancel",
            key="cancel_portrait_choice",
            width="stretch",
            icon=":material/close:",
            help=(
                "Keeps what was there before"
                if pending["target"]
                else "Saves nothing, so they are not added"
            ),
        ):
            st.session_state.portrait_choices = None
            st.rerun()
    return True


def _draw_character_caricature_as_doodle(character) -> None:
    """Draw a fun caricature from their photos and open it as a new doodle.

    Kept as its own button when the saved portrait became a faithful likeness
    (Ollie, 2 December 2026). It never replaces the portrait, which is what
    every scene copies their face from.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    settings = load_settings()
    photos = _pictures_on_file(character)[: spec.max_reference_images]
    with st.spinner(f"Drawing a caricature of {character.name}…"):
        artwork = refine_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompt=build_caricature_prompt(
                character.name,
                character.kind,
                character_brief(character),
                character.appearance,
                photo_count=len(photos),
            ),
            reference_images=photos,
            model=_model_for(provider_id, spec, settings),
            size=spec.square_size,
            quality=str(settings.get("openai_quality", DEFAULT_QUALITY)),
        )
    concept = f"A caricature of {character.name}"
    st.session_state.generation_idea = concept
    _adopt_artwork(artwork, concept, characters=[character.id])
    _prepare_quick_outputs()
    st.session_state.screen = "result"
    st.rerun()


def _open_character_portrait_as_doodle(character) -> None:
    """Adopt an already-drawn portrait as the current doodle.

    Reads the picture already on disk rather than drawing anything new, so
    this costs nothing: adding someone to the cast and getting a printable
    cartoon of their photograph are two different things a parent can want,
    and this is the deliberate route to the second one, for a character
    added just now or weeks ago alike.
    """

    _forget_shown_problems()
    portrait_bytes = load_character_image(character.id, portrait=True)
    concept = f"{character.name}, drawn by Doodle"
    # A portrait has no scene idea behind it, but "Draw this idea again" on
    # the result screen always reads generation_idea: leaving it empty made
    # that button raise missing_prompt the first time this route was used.
    st.session_state.generation_idea = concept
    _adopt_artwork(
        GeneratedArtwork(
            image_bytes=portrait_bytes,
            prompt="",
            provider="Doodle",
            model="",
            # Saved with sheets, so traced from them.
            metadata={"traced": bool(load_character_sheets(character.id))},
        ),
        concept,
        characters=[character.id],
    )
    # Neither the scenes nor the grown-up sheet of whatever was drawn before.
    st.session_state.candidates = []
    st.session_state.pair_raw = None
    _prepare_quick_outputs()
    _prepare_pair_outputs()
    st.session_state.screen = "result"
    st.rerun()


def _render_characters_screen() -> None:
    """Add a face to the cast, and see who is already in it.

    Adding someone to the cast and getting a printable cartoon of their
    photograph are two different things a parent can want, so this screen
    stays on itself once a character is drawn or redrawn: a confirmation
    names who changed, and every tile carries its own route to open that
    portrait as a doodle when a print of it is what was actually wanted.
    """

    _render_top_bar(where="characters")

    st.header("Your characters")

    if st.session_state.get("character_notice"):
        st.success(st.session_state.character_notice, icon=":material/check:")
        st.session_state.character_notice = ""
    if st.session_state.get("character_duplicate_notice"):
        st.info(st.session_state.character_duplicate_notice, icon=":material/info:")
        st.session_state.character_duplicate_notice = ""
    if _render_portrait_choices():
        return

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    kind_label_for_kind = {kind: label for label, kind in CHARACTER_KIND_LABELS.items()}
    # A redraw always sends the stored photograph as a reference picture, the
    # same call shape as drawing a character in for the first time, so it
    # needs the same capability rather than only a key: on Recraft it used to
    # disable on nothing, fail after the click, and explain itself only then.
    can_redraw = bool(api_key) and spec.max_reference_images >= 1
    # Describing a photograph is a text call, not an image one, so it needs
    # a text model rather than reference-image support — Recraft fails this
    # even though nothing about it stops it drawing a portrait.
    can_describe = bool(api_key) and bool(spec.text_model)

    characters = _characters()
    if not characters:
        st.info("No characters yet. Add your first one below.")
    else:
        columns = st.columns(3)
        for index, character in enumerate(characters):
            with columns[index % 3]:
                with st.container(border=True):
                    # A zero-byte or truncated portrait.png (a cloud-sync
                    # placeholder, a disk fault) used to raise deep inside
                    # st.image and take the whole screen down with it — every
                    # character after the bad one, and the add form, gone
                    # with no control left on the page to reach it. Degrading
                    # to a placeholder keeps the name and the delete button.
                    portrait = _character_portrait(character.id)
                    if portrait is not None:
                        st.image(portrait, width="stretch")
                    else:
                        st.info(
                            "This picture could not be shown.",
                            icon=":material/broken_image:",
                        )
                    st.markdown(f"**{character.name}**")

                    if character.photos == "weak":
                        st.caption(
                            ":orange[Their photos are the weak point.] "
                            + character.photo_advice
                        )
                    sheets = _sheet_previews(character.id)
                    if (
                        character.kind == "person"
                        and not sheets
                        and can_redraw
                        and can_find_faces()
                    ):
                        st.caption(
                            "Drawn before Doodle made character sheets, so "
                            "pictures of them are only as good as this portrait."
                        )
                        if st.button(
                            "Draw their character sheets",
                            key=f"draw_sheets_{character.id}",
                            width="stretch",
                            icon=":material/recent_actors:",
                            help=(
                                "Draws their head from four sides and with six "
                                "expressions, from the photos on file, and new "
                                "portraits to choose from. "
                                f"{_cost(2 + _portrait_choice_count())}. "
                                "Nothing changes until you pick one."
                            ),
                        ):
                            _redraw_character(character)

                    if portrait is not None and st.button(
                        "Open as a doodle",
                        key=f"open_as_doodle_{character.id}",
                        width="stretch",
                        icon=":material/open_in_new:",
                        help=(
                            "Prints, saves and colours their portrait like "
                            "any other doodle. Draws nothing new."
                        ),
                    ):
                        _open_character_portrait_as_doodle(character)

                    caricature_busy_key = f"busy_caricature_{character.id}"
                    if (
                        spec.max_reference_images >= 1
                        and api_key
                        and st.button(
                            "Draw a caricature",
                            key=f"caricature_character_{character.id}",
                            width="stretch",
                            icon=":material/sentiment_very_satisfied:",
                            help=(
                                "Draws a fun, exaggerated caricature from their "
                                "photos as a new doodle. Costs one generation. "
                                "Their portrait stays as it is."
                            ),
                        )
                        and not _drawing_already_in_flight(caricature_busy_key)
                    ):
                        try:
                            with _mark_in_flight(caricature_busy_key):
                                _draw_character_caricature_as_doodle(character)
                        except GeneratorError as exc:
                            _show_guidance(exc.code, detail=str(exc))

                    if st.session_state.get("pending_character_delete") == character.id:
                        # Deleting a character removes the only copy of their
                        # picture, so the second click is the one that does it.
                        st.warning("Delete this character? This cannot be undone.")
                        confirm_col, cancel_col = st.columns(2)
                        with confirm_col:
                            if st.button(
                                "Delete for good",
                                key=f"confirm_delete_character_{character.id}",
                                width="stretch",
                                icon=":material/delete_forever:",
                            ):
                                delete_character(character.id)
                                st.session_state.pending_character_delete = ""
                                st.session_state.chosen_characters = [
                                    chosen
                                    for chosen in st.session_state.chosen_characters
                                    if chosen != character.id
                                ]
                                st.rerun()
                        with cancel_col:
                            if st.button(
                                "Keep them",
                                key=f"cancel_delete_character_{character.id}",
                                width="stretch",
                            ):
                                st.session_state.pending_character_delete = ""
                                st.rerun()
                    elif st.button(
                        "Delete",
                        key=f"delete_character_{character.id}",
                        width="stretch",
                        icon=":material/delete:",
                    ):
                        st.session_state.pending_character_delete = character.id
                        st.rerun()

                    with st.expander("Edit"):
                        # The repair for a typo or a bad likeness: change the
                        # words with no redraw, or redraw from the photograph
                        # already on disk with no fresh upload. Delete was
                        # the only control before this, and it destroys the
                        # photograph, so fixing a spelling mistake used to
                        # cost a re-upload and a paid drawing.
                        try:
                            stored = load_character_photos(character.id)
                        except FileNotFoundError:
                            stored = ()
                        if stored:
                            # The photos every redraw is drawn from, so it is
                            # plain which ones Doodle holds (Ollie, 2 December
                            # 2026).
                            st.image(list(stored), width=90)
                            st.caption(
                                f"Their photo{'s' if len(stored) > 1 else ''} "
                                "on file, used for every redraw."
                            )
                        for sheet in sheets:
                            st.image(sheet, width="stretch")
                        if sheets:
                            st.caption(
                                "Their character sheets. Every picture they "
                                "are in is drawn from these."
                            )
                        edit_name = st.text_input(
                            "Name",
                            value=character.name,
                            key=f"edit_name_{character.id}",
                        )
                        edit_kind_label = st.segmented_control(
                            "What are they",
                            list(CHARACTER_KIND_LABELS),
                            default=kind_label_for_kind.get(character.kind, "A person"),
                            key=f"edit_kind_{character.id}",
                        )
                        edit_marks = st.text_area(
                            "Always has",
                            value=character.marks,
                            key=f"edit_marks_{character.id}",
                            height=90,
                            placeholder=(
                                "Short curly hair with a side parting, round glasses."
                            ),
                        )
                        edit_details = _detail_boxes(
                            key_for=lambda field: f"edit_{field}_{character.id}",
                            character=character,
                        )
                        edit_appearance = st.text_area(
                            "How they really look",
                            value=character.appearance,
                            key=f"edit_appearance_{character.id}",
                            height=90,
                            placeholder=(
                                "Brown eyes, wavy dark-brown hair to her "
                                "shoulders, light-brown skin."
                            ),
                            help=(
                                "Used to keep their hair, eyes and skin "
                                "right when Doodle draws and colours them in."
                            ),
                        )
                        if st.button(
                            "Save changes",
                            key=f"save_character_{character.id}",
                            width="stretch",
                            icon=":material/save:",
                        ):
                            if not edit_name.strip():
                                st.error("Give them a name.")
                            else:
                                update_character(
                                    character.id,
                                    name=edit_name,
                                    kind=CHARACTER_KIND_LABELS.get(
                                        edit_kind_label or "A person", "person"
                                    ),
                                    marks=edit_marks,
                                    appearance=edit_appearance,
                                    **edit_details,
                                )
                                st.rerun()

                        if not character.appearance.strip():
                            # The repair an existing character with no
                            # description needs, without a fresh upload: the
                            # redraw button below already loads this same
                            # stored photograph.
                            describe_busy_key = f"busy_describe_{character.id}"
                            if st.button(
                                "Fill in from their photo",
                                key=f"describe_character_{character.id}",
                                width="stretch",
                                icon=":material/auto_fix_high:",
                                disabled=not can_describe,
                                help=(
                                    "Drafts their hair, eyes and skin from "
                                    "the photo already on file. Costs one "
                                    "short text description."
                                ),
                            ) and not _drawing_already_in_flight(describe_busy_key):
                                try:
                                    stored_photos = _pictures_on_file(character)
                                    with _mark_in_flight(describe_busy_key):
                                        with st.spinner(
                                            f"Describing {character.name}…"
                                        ):
                                            description = describe_appearance(
                                                stored_photos[0],
                                                provider_id=provider_id,
                                                api_key=api_key,
                                                more_photos=stored_photos[1:],
                                            )
                                except GeneratorError as exc:
                                    _show_guidance(exc.code, detail=str(exc))
                                else:
                                    update_character(
                                        character.id,
                                        name=character.name,
                                        kind=character.kind,
                                        marks=character.marks,
                                        appearance=description,
                                        **{
                                            field: getattr(character, field)
                                            for field in DETAIL_FIELDS
                                        },
                                    )
                                    st.rerun()

                        if not can_redraw and api_key:
                            # The key exists, so this is the capability gap,
                            # not the missing-key one: name it in advance
                            # rather than let the button fail after a click.
                            st.caption(
                                f"{spec.label} cannot draw from a picture of "
                                "someone. Connect OpenAI or Google Gemini to "
                                "redraw a portrait."
                            )
                        # How a character saved from small photos gets
                        # full-size ones without being deleted and added
                        # again. Behind a button so the add form's uploader
                        # stays the first one on the screen.
                        photos_open_key = f"changing_photos_{character.id}"
                        if st.button(
                            "Change their photos",
                            key=f"change_photos_{character.id}",
                            width="stretch",
                            icon=":material/photo_library:",
                        ):
                            st.session_state[photos_open_key] = True
                        if st.session_state.get(photos_open_key):
                            new_uploads = (
                                st.file_uploader(
                                    f"Up to six photos of {character.name}",
                                    type=list(DROP_EXTENSIONS),
                                    accept_multiple_files=True,
                                    key=f"new_photos_{character.id}",
                                )
                                or []
                            )
                            new_uploads, new_faces, new_verdict = _choose_photos(
                                new_uploads,
                                key=f"close_up_{character.id}",
                                kind=character.kind,
                            )
                            if st.button(
                                "Use these photos",
                                key=f"save_photos_{character.id}",
                                width="stretch",
                                disabled=not new_uploads,
                                help=(
                                    "Replaces the photos on file. Their "
                                    "portrait stays as it is until you "
                                    "redraw it."
                                ),
                            ):
                                try:
                                    prepared = _prepared_photos(new_uploads)
                                except ValueError as exc:
                                    st.error(str(exc))
                                else:
                                    update_character_photos(
                                        character.id, prepared, faces=new_faces
                                    )
                                    _remember_photos(character.id, new_verdict)
                                    st.session_state[photos_open_key] = False
                                    st.session_state.character_notice = (
                                        f"{character.name}'s photos are "
                                        "changed. Redraw their portrait to "
                                        "use them."
                                    )
                                    st.rerun()

                        if st.button(
                            "Redraw their portrait",
                            key=f"redraw_character_{character.id}",
                            width="stretch",
                            icon=":material/auto_awesome:",
                            disabled=not can_redraw,
                            help=(
                                "Draws them afresh from the photos already on "
                                "file, character sheets included, for you to "
                                "choose from. Costs one generation each."
                            ),
                        ):
                            _redraw_character(character)

    st.divider()
    st.subheader("Add a character")
    # The only screen that asks for a photograph of a child, so the fact and
    # the consequence belong right here, not on a Studio tab this journey
    # never visits. Kept true: it has twice described an older version of what
    # is sent (31 August and 21 December 2026).
    st.caption(
        (
            "Doodle finds and checks their face on this Mac. "
            if can_find_faces()
            else ""
        )
        + "Close-ups of it are then sent to the drawing service you have "
        "connected, to describe their hair, eyes and skin, to draw them, and "
        "again with each picture they appear in, so it stays them. A toy or "
        "anything else sends the photos themselves when it is first drawn. "
        "Removing a character deletes the copies Doodle holds."
    )
    kind_label = st.segmented_control(
        "What are they",
        list(CHARACTER_KIND_LABELS),
        default="A person",
        key="character_kind",
    )
    kind = CHARACTER_KIND_LABELS.get(kind_label or "A person", "person")

    # Wrapped in the key the drop script looks for, so dragging a photograph
    # anywhere on this screen fills this uploader. Unlike the homepage's own
    # well this one stays visible: it is the control the parent came here to
    # use, and the drop only saves them the trip to the file browser. The
    # homepage's stylesheet is what hides its copy, and that stylesheet is
    # never rendered on this screen.
    with st.container(key="doodle-drop-well"):
        uploads = (
            st.file_uploader(
                "Add up to six photos",
                type=list(DROP_EXTENSIONS),
                accept_multiple_files=True,
                help=(
                    "Clear, recent, full-size photos of their face. The best set "
                    "is one from the front, one with their head turned to the "
                    "side, and one laughing."
                ),
            )
            or []
        )
    chosen_uploads = uploads
    uploads, faces, verdict = _choose_photos(
        uploads, key="character_close_up", kind=kind
    )

    checked = kind == "person" and can_find_faces() and bool(faces)
    if uploads and api_key and spec.text_model:
        # Fired once per distinct photo, not on every rerun: every widget on
        # this form triggers one, and Streamlit gives no other signal that
        # the file itself, rather than some other field, is what changed.
        photo_hash = hashlib.sha256(
            b"".join(
                hashlib.sha256(picture).digest()
                for picture in (
                    faces if checked else [u.getvalue() for u in uploads]
                )
            )
        ).hexdigest()
        if st.session_state.get("character_appearance_draft_hash") != photo_hash:
            try:
                # The close-ups where there are some: they are of the right
                # person even when the photo is of the whole family.
                draft_photos = faces if checked else _prepared_photos(uploads)
                draft = describe_appearance(
                    draft_photos[0],
                    provider_id=provider_id,
                    api_key=api_key,
                    more_photos=draft_photos[1:],
                )
            except (ValueError, GeneratorError) as exc:
                model_watch.record_problem(
                    "description",
                    "The photo could not be described, so the description is blank.",
                    exc,
                    provider_id,
                )
                # Best-effort: a photo that cannot be described yet is not a
                # reason to block the form. The text area below is still
                # there, blank, for the parent to fill in by hand.
                draft = ""
            st.session_state.character_appearance = draft
            st.session_state.character_appearance_draft_hash = photo_hash
    _render_new_problems(already_said=("photo look",))

    name = st.text_input("Name", key="character_name")
    marks = st.text_area(
        "Always has",
        key="character_marks",
        height=90,
        placeholder="Short curly hair with a side parting, round glasses.",
    )
    details = _detail_boxes(key_for=lambda field: f"character_{field}")
    appearance = st.text_area(
        "How they really look",
        key="character_appearance",
        height=90,
        placeholder="Brown eyes, wavy dark-brown hair to her shoulders, light-brown skin.",
        help=(
            "Drafted from the photo, so the drawing and the colouring both "
            "match them. Correct anything it gets wrong."
        ),
    )

    if spec.max_reference_images < 1:
        # The same rule as "Colour it in for me": read the capability and do
        # not offer a button that can only fail, rather than let the parent
        # press it and be told to change provider on a screen they are not on.
        st.caption(
            f"{spec.label} cannot draw from a picture of someone. Connect "
            "OpenAI or Google Gemini to add a character."
        )
        return

    if not api_key:
        # Mirrors the capability guard above: a disabled button with no
        # explanation and no route to the Connect screen was a dead end for
        # any parent who explored the cast before typing an idea, which the
        # settings-line popover's own copy invites them to do.
        st.caption(f"Connect {spec.label}, or another provider, to add a character.")
        if st.button("Connect a provider", width="stretch", icon=":material/link:"):
            st.session_state.connect_return = "characters"
            st.session_state.screen = "connect"
            st.rerun()
        return

    if st.button(
        "Draw them",
        type="primary",
        width="stretch",
        icon=":material/auto_awesome:",
        help=(
            "Draws them for you to look over before anything is saved. "
            f"{_cost(_portrait_choice_count() + (2 if checked else 0))}, plus "
            "one short text description from their photos."
        ),
    ):
        if _drawing_already_in_flight("busy_add_character"):
            # A queued replay of a click already being handled. Drawing
            # again from here bought a real parent six identical characters
            # from what he experienced as one press each.
            return
        if not chosen_uploads:
            st.error("Add a photo first.")
            return
        typed_name = name.strip()
        if not typed_name:
            st.error("Give them a name.")
            return

        try:
            photos = _prepared_photos(uploads)
        except ValueError as exc:
            st.error(str(exc))
            return

        # Read before saving: a name shared with someone already in the cast
        # is a duplicate worth mentioning, not a reason to compare the new
        # arrival with themselves.
        is_duplicate_name = typed_name.casefold() in {
            existing.name.casefold() for existing in characters
        }
        pending = {
            "target": "",
            "name": typed_name,
            "kind": kind,
            "marks": marks,
            "appearance": appearance,
            "details": details,
            "brief": compose_brief(typed_name, marks, **details),
            "photos": photos,
            "faces": faces,
            "verdict": verdict,
            "duplicate": is_duplicate_name,
        }
        try:
            with _mark_in_flight("busy_add_character"):
                _draw_and_offer(pending, spinner=f"Drawing {typed_name}…")
        except GeneratorError as exc:
            # Nothing is saved on a decline: a character with no portrait must
            # never reach the store.
            _show_guidance(exc.code, detail=str(exc))


def _render_likeness_help() -> None:
    """Under a picture of real people: if one of them looks wrong, is it the
    photos or the drawing?"""

    drawn = {character_id for character_id, *_ in _recorded_cast()}
    people = [
        character
        for character in _characters()
        if character.id in drawn and character.kind == "person"
    ]
    if not people or not can_find_faces():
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
                    _photos_or_drawing(
                        character.name,
                        good=character.photos == "good",
                        advice=character.photo_advice,
                    )
                )


def _render_refine_controls(*, key_prefix: str) -> None:
    """The refine box and the version strip beneath a picture."""

    chain = st.session_state.get("doodle_versions", ())
    if not chain:
        return

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    current = int(st.session_state.get("current_version", 0))

    if len(chain) > 1:
        st.caption(f"{len(chain)} versions drawn in this chain")
        strip = st.columns(min(len(chain), 6))
        for index, version in enumerate(chain):
            with strip[index % len(strip)]:
                st.image(version.artwork.image_bytes, width="stretch")
                label = version.instruction or "Original"
                if index == current:
                    st.caption(f"**{label}** — showing")
                else:
                    st.caption(label)
                    if st.button(
                        "Go back to this",
                        key=f"{key_prefix}_pick_{index}",
                        width="stretch",
                        icon=":material/history:",
                    ):
                        st.session_state.current_version = index
                        _set_current_artwork(
                            version.artwork.image_bytes,
                            title=st.session_state.current_title,
                            metadata=_with_tracing(
                                st.session_state.current_metadata,
                                traced=bool(version.artwork.metadata.get("traced")),
                            ),
                        )
                        # _set_current_artwork only sets current_raw: without
                        # rebuilding quick_processed/quick_pdf here too, the
                        # result screen kept showing the version just left.
                        _prepare_quick_outputs()
                        _prepare_pair_outputs()
                        st.rerun()

    with st.form(f"{key_prefix}_refine", clear_on_submit=True):
        instruction = st.text_input(
            "Make a change",
            placeholder="Give the dinosaur a party hat",
            label_visibility="collapsed",
        )
        submitted = st.form_submit_button(
            "Change it", type="primary", width="stretch", icon=":material/edit:"
        )

    st.caption(
        "The whole picture is redrawn, so parts you did not ask about may shift "
        "a little. Each change costs one generation."
    )

    if not submitted:
        return
    if not instruction.strip():
        _show_guidance("missing_prompt")
        return
    if not api_key:
        _show_guidance("missing_key")
        return
    refine_busy_key = f"busy_refine_{key_prefix}"
    if _drawing_already_in_flight(refine_busy_key):
        # A queued replay of a click already being handled.
        return

    base = chain[current]
    settings = load_settings()
    model = _model_for(provider_id, spec, settings)

    try:
        # Passed rather than left to default. The defaults are the toddler
        # ones, so every change to every picture was re-rendered at "2-3 years"
        # however the picture had been drawn: asking a grown-up mandala for a
        # party hat told the model to aim for 6 to 12 large regions and use
        # very thick outlines. Nothing on screen said so, and the picture came
        # back coarser than it went in.
        refine_options = quick_drawing_options(settings)
        # Whoever is in it goes along too. The page is redrawn whole, and from
        # the page alone each change took their faces a little further away.
        cast = _recorded_cast()[: max(spec.max_reference_images - 1, 0)]
        likenesses = _cast_likenesses(cast, limit=spec.max_reference_images - 1)
        prompt = build_refinement_prompt(
            instruction,
            style_name=_style_for_change(str(refine_options["style"])),
            age_profile=str(refine_options["age_profile"]),
            cast=[name for _, name, *_rest in cast],
        )
        with _mark_in_flight(refine_busy_key):
            with st.spinner("Making that change…"):
                artwork = refine_with_provider(
                    provider_id=provider_id,
                    api_key=api_key,
                    image_bytes=base.artwork.image_bytes,
                    reference_images=likenesses.pictures,
                    prompt=prompt,
                    model=model,
                    size=(
                        _traced_size(spec)
                        if likenesses.people
                        else spec.portrait_size
                    ),
                    quality=(
                        CAST_SCENE_QUALITY
                        if cast or _is_shaded(st.session_state.current_metadata)
                        else DEFAULT_QUALITY
                    ),
                )
    except GeneratorError as exc:
        # The chain is untouched, so a failed change costs nothing but the call.
        _show_guidance(exc.code, detail=str(exc))
        return
    except ValueError as exc:
        _show_guidance("missing_prompt", detail=str(exc))
        return

    st.session_state.doodle_versions = history.append(
        chain, artwork, instruction, parent=current
    )
    st.session_state.current_version = len(st.session_state.doodle_versions) - 1
    metadata = {**st.session_state.current_metadata, "instruction": instruction}
    traced = _is_traced(metadata) or (
        bool(likenesses.people) and not _is_shaded(metadata)
    )
    metadata = _with_tracing(metadata, traced=traced)
    # Kept with the version too, for going back to it later.
    artwork.metadata["traced"] = traced
    _set_current_artwork(
        artwork.image_bytes, title=st.session_state.current_title, metadata=metadata
    )
    # _set_current_artwork only sets current_raw: without rebuilding
    # quick_processed/quick_pdf here too, the result screen kept showing the
    # picture from before the change, so pressing "Change it" appeared to do
    # nothing at all.
    _prepare_quick_outputs()
    # A change redraws the children's sheet only; the grown-up sheet beside
    # it is unchanged and belongs in the new version's History entry too.
    _prepare_pair_outputs()
    st.rerun()


def _apply_sheet_margin(value_mm: float) -> None:
    """Set the outer-margin widget's value.

    Assigning to a widget's session-state key from the script body raises, because
    the widget has already been instantiated by the time the click is handled. A
    callback runs before the rerun, while the key is still free.
    """

    st.session_state.circle_margin_mm = float(value_mm)


def _offer_margin_fix(suggested_mm: float) -> None:
    st.button(
        f"Set the margin to {suggested_mm:g} mm",
        width="stretch",
        icon=":material/straighten:",
        key=f"apply_margin_{suggested_mm:g}",
        on_click=_apply_sheet_margin,
        args=(suggested_mm,),
    )


def _show_guidance(code: str, *, detail: str = "", **context) -> None:
    """Explain a failure and name the control that owns the fix.

    Streamlit cannot reliably scroll to a widget, so the panel names the
    responsible setting rather than pretending to navigate to it.
    """

    entry = guidance_for(code, **context)
    st.error(f"**{entry.title}** — {detail or entry.cause}")
    with st.container(border=True):
        st.markdown(entry.fix)
        st.caption(f"Where: {entry.control}")


def _provider_connection_message(error: GeneratorError) -> dict[str, object]:
    return {
        "message": str(error),
        "code": getattr(error, "code", "unknown"),
        "provider": getattr(error, "provider", "")
        or get_provider(_active_provider_id()).label,
    }


def _continue_after_connection() -> None:
    destination = str(st.session_state.get("connect_return", "generate"))
    st.session_state.connection_error = None
    st.session_state.connect_replace = False
    if destination == "generate":
        st.session_state.quick_mode = "ai"
    st.session_state.screen = (
        destination
        if destination in {"generate", "studio", "result", "characters"}
        else "generate"
    )
    st.rerun()


def _render_connection_setup() -> None:
    st.markdown(
        """
        <style>
          [data-testid="stHeader"], [data-testid="stToolbar"],
          [data-testid="collapsedControl"], [data-testid="stSidebar"] {display:none!important;}
          .block-container, [data-testid="stMainBlockContainer"] {
            max-width: 720px!important;
            padding-top: clamp(2.25rem, 6vh, 4rem)!important;
            padding-bottom: 4rem!important;
          }
          .connection-title {text-align:center;font-size:1.65rem;font-weight:780;margin:.55rem 0 .35rem;}
          .connection-subtitle {text-align:center;color:#676b70;font-size:1rem;margin:0 auto 1.6rem;max-width:560px;}
          .idea-waiting {border:1px solid #e4e7eb;border-radius:1rem;background:#fafafa;padding:.9rem 1rem;margin:0 0 1.25rem;}
          .idea-waiting__label {font-size:.72rem;letter-spacing:.05em;text-transform:uppercase;color:#777b81;font-weight:750;margin-bottom:.3rem;}
          .provider-note {border:1px solid #e4e7eb;border-radius:1rem;padding:1rem 1.05rem;margin:.7rem 0 1rem;background:#fff;}
          .provider-note strong {display:block;margin-bottom:.2rem;}
          [data-testid="stForm"] {border:0!important;padding:0!important;}
          [data-testid="stForm"] [data-testid="InputInstructions"] {display:none!important;}
          @media (max-width:640px) {
            .connection-title {font-size:1.4rem;}
            .block-container, [data-testid="stMainBlockContainer"] {padding:2rem 1rem 3rem!important;}
          }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # The arrows' Back replaces this screen's own, which had to be told where
    # it had been reached from; the trail already knows.
    _render_nav_arrows(where="connect")
    _render_brand_home("connect", centred=True)

    st.markdown(
        '<div class="connection-title">Connect an image generator</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="connection-subtitle">One key lets Doodle turn your description into a printable picture. You only do this once.</div>',
        unsafe_allow_html=True,
    )

    idea = str(st.session_state.get("generation_idea", "")).strip()
    if idea and st.session_state.get("connect_return") == "generate":
        st.markdown(
            '<div class="idea-waiting"><div class="idea-waiting__label">Your idea is waiting</div></div>',
            unsafe_allow_html=True,
        )
        st.write(idea)

    active_id = str(st.session_state.get("provider_choice") or _active_provider_id())
    active_id = active_id if active_id in PROVIDERS else DEFAULT_PROVIDER
    labels = [spec.label for spec in PROVIDERS.values()]
    current_index = list(PROVIDERS).index(active_id)
    chosen_label = st.radio(
        "Choose a provider",
        labels,
        index=current_index,
        horizontal=True,
        help="You can switch provider later without changing your saved Doodles.",
    )
    provider_id = provider_id_from_label(chosen_label)
    st.session_state.provider_choice = provider_id
    spec = get_provider(provider_id)

    st.markdown(
        f'<div class="provider-note"><strong>{spec.label}</strong>{spec.description}<br><span class="small-muted">{spec.billing_note}</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="step-label">Step 1 · Create a provider key</div>',
        unsafe_allow_html=True,
    )
    link_a, link_b = st.columns(2)
    with link_a:
        st.link_button(
            f"Open {spec.label} API keys",
            spec.key_url,
            width="stretch",
            icon=":material/open_in_new:",
        )
    with link_b:
        st.link_button(
            spec.billing_button_label,
            spec.billing_url,
            width="stretch",
            icon=":material/open_in_new:",
        )

    st.caption(spec.setup_hint)

    connection_error = st.session_state.get("connection_error")
    if connection_error and str(connection_error.get("provider", "")).lower() in {
        "",
        spec.label.lower(),
    }:
        st.error(str(connection_error.get("message", "The connection failed.")))
        code = str(connection_error.get("code", ""))
        if code == "billing":
            st.info(
                "The key may be valid, but the provider has no usable API balance or billing method."
            )
        elif code == "verification":
            st.info(
                "Finish the provider's account verification, then try the same key again."
            )

    existing_key, existing_source = _provider_key(provider_id)
    replacing = bool(st.session_state.get("connect_replace"))

    if existing_key and not replacing:
        st.markdown(
            '<div class="step-label">Step 2 · Confirm the connection</div>',
            unsafe_allow_html=True,
        )
        st.success(
            f"{spec.label} is connected using {mask_key(existing_key)} ({existing_source})."
        )
        use_col, replace_col = st.columns(2)
        with use_col:
            if st.button(
                "Use this connection"
                if st.session_state.connect_return != "generate"
                else "Use this connection & draw",
                type="primary",
                width="stretch",
            ):
                _set_active_provider(provider_id)
                _continue_after_connection()
        with replace_col:
            if st.button("Replace key", width="stretch"):
                st.session_state.connect_replace = True
                st.rerun()

        if existing_source != get_provider(provider_id).env_var:
            if st.button("Disconnect this provider", width="stretch"):
                session_keys = dict(st.session_state.get("session_provider_keys", {}))
                session_keys.pop(provider_id, None)
                st.session_state.session_provider_keys = session_keys
                delete_provider_key(provider_id)
                st.session_state.connect_replace = True
                st.session_state.connection_error = None
                st.rerun()
        else:
            st.caption(
                f"This key comes from the {spec.env_var} environment variable. Remove it in Terminal to disconnect it."
            )
    else:
        st.markdown(
            '<div class="step-label">Step 2 · Paste the key</div>',
            unsafe_allow_html=True,
        )
        with st.form(f"connect_{provider_id}", clear_on_submit=False):
            pasted_key = st.text_input(
                f"{spec.label} API key",
                type="password",
                placeholder=spec.key_placeholder,
                help="Doodle never writes this key into artwork, PDFs or the Git repository.",
            )
            remember_key = st.checkbox("Remember on this Mac", value=True)
            # The step number belongs to the heading above, not to the button.
            submit_label = (
                "Connect and draw"
                if st.session_state.connect_return == "generate"
                else "Connect"
            )
            connect_clicked = st.form_submit_button(
                submit_label,
                type="primary",
                width="stretch",
                icon=":material/link:",
            )

        with st.expander("Where is my key stored?"):
            st.caption(
                f"Doodle stores remembered keys only on this computer at {data_root() / 'credentials.json'}, "
                "with user-only file permissions. The file is outside the repository and excluded by Git."
            )

        if connect_clicked:
            key = pasted_key.strip()
            if not key:
                st.session_state.connection_error = {
                    "message": "Paste the API key you just created.",
                    "code": "missing_key",
                    "provider": spec.label,
                }
                st.rerun()
            try:
                with st.spinner(f"Checking {spec.label}…"):
                    check = check_provider_connection(provider_id, key)
                credits = check.get("credits")
                if provider_id == "recraft" and credits is not None:
                    try:
                        credit_balance = float(credits)
                    except (TypeError, ValueError):
                        credit_balance = None
                    if credit_balance is not None and credit_balance <= 0:
                        raise GeneratorError(
                            "Recraft is connected, but the API-unit balance is zero.",
                            provider="Recraft",
                            code="billing",
                        )
            except GeneratorError as exc:
                st.session_state.connection_error = _provider_connection_message(exc)
                st.rerun()

            session_keys = dict(st.session_state.get("session_provider_keys", {}))
            session_keys[provider_id] = key
            st.session_state.session_provider_keys = session_keys
            if remember_key:
                save_provider_key(provider_id, key)
            elif replacing:
                delete_provider_key(provider_id)
            _set_active_provider(provider_id)
            st.session_state.connection_error = None
            _continue_after_connection()

    st.divider()
    if st.button("Try Doodle with a sample picture instead", width="stretch"):
        st.session_state.quick_mode = "demo"
        st.session_state.generation_nonce = 0
        st.session_state.screen = "generate"
        st.session_state.connection_error = None
        st.rerun()
    st.caption(
        "The sample tests the complete print flow, but it will not match the description you entered."
    )


def _resolve_cast(character_ids) -> list[tuple[str, str, str, str, str]]:
    """Wiring only: resolve_cast (colouring_factory.characters) is the pure
    lookup; this just supplies it with the cached cast rather than reading
    from disk directly."""

    return resolve_cast(character_ids, _characters())


# Angles of the same face past this add weight, not information.
_MAX_SCENE_CLOSE_UPS = 3


class _Likenesses(NamedTuple):
    """The pictures that show who is in a scene, in the order the drawing
    instructions introduce them."""

    # Everyone's sheets, or their portrait, in cast order.
    leads: tuple[bytes, ...]
    # Then everyone's photo close-ups, in the same order.
    close_ups: tuple[bytes, ...]
    # How many of each belong to each character. No sheets means a portrait.
    sheet_counts: tuple[int, ...]
    close_up_counts: tuple[int, ...]
    # The people drawn from sheets, each with their head from four sides.
    people: tuple[tuple[str, bytes], ...]

    @property
    def pictures(self) -> tuple[bytes, ...]:
        return (*self.leads, *self.close_ups)


def _cast_likenesses(cast, *, limit: int) -> _Likenesses:
    """What each character is drawn from, within what the service will look at.

    A person with character sheets is drawn from those; anybody else from the
    portrait in the library, which is the drawing the parent was shown. Room
    goes first to one picture each, then a close-up each, then expressions,
    then further close-ups, so nobody goes short while another has spares.
    """

    leads: list[list[bytes]] = []
    expressions: list[tuple[bytes, ...]] = []
    faces: list[tuple[bytes, ...]] = []
    has_sheet: list[bool] = []
    for character_id, _name, kind, *_rest in cast:
        sheets = load_character_sheets(character_id) if kind == "person" else ()
        has_sheet.append(bool(sheets))
        leads.append(
            [sheets[0] if sheets else load_character_image(character_id, portrait=True)]
        )
        expressions.append(sheets[1:])
        faces.append(load_character_faces(character_id)[:_MAX_SCENE_CLOSE_UPS])

    room = limit - len(leads)
    counts = [0] * len(leads)

    def add_close_ups(up_to: int) -> None:
        nonlocal room
        for index, found in enumerate(faces):
            if room > 0 and counts[index] < min(up_to, len(found)):
                counts[index] += 1
                room -= 1

    add_close_ups(1)
    for index, sheet in enumerate(expressions):
        if sheet and room > 0:
            leads[index].append(sheet[0])
            room -= 1
    for up_to in range(2, _MAX_SCENE_CLOSE_UPS + 1):
        add_close_ups(up_to)
    return _Likenesses(
        leads=tuple(picture for own in leads for picture in own),
        close_ups=tuple(
            picture for own, count in zip(faces, counts) for picture in own[:count]
        ),
        sheet_counts=tuple(
            len(own) if drawn_from_sheet else 0
            for own, drawn_from_sheet in zip(leads, has_sheet)
        ),
        close_up_counts=tuple(counts),
        people=tuple(
            (name, own[0])
            for (_, name, *_rest), own, drawn_from_sheet in zip(cast, leads, has_sheet)
            if drawn_from_sheet
        ),
    )


def _traced_size(spec: ProviderSpec, *, square: bool = False) -> str:
    if square:
        return spec.traced_square_size or spec.square_size
    return spec.traced_portrait_size or spec.portrait_size


def _pencil_draft(key: tuple, **request) -> bytes:
    """The pencil drawing to trace, kept until it has been traced.

    It is paid for by the time the tracing is asked for. Should that fail,
    trying again traces the drawing already made instead of buying another.
    """

    kept = st.session_state.get("untraced_draft")
    if kept and kept[0] == key:
        return kept[1]
    draft = refine_with_provider(**request).image_bytes
    st.session_state.untraced_draft = (key, draft)
    return draft


def _trace_page(
    draft: bytes,
    people: tuple[tuple[str, bytes], ...],
    *,
    level: str,
    style: str,
    model: str,
    quality: str,
    target: str = "A4 page",
) -> GeneratedArtwork:
    """A pencil drawing of real people, traced into a page to colour."""

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    people = people[: max(spec.max_reference_images - 1, 0)]
    artwork = refine_with_provider(
        provider_id=provider_id,
        api_key=api_key,
        prompt=build_traced_page_prompt(
            [name for name, _sheet in people],
            age_profile=level,
            style_name=style,
            target=target,
        ),
        reference_images=(draft, *(sheet for _name, sheet in people)),
        model=model,
        size=_traced_size(spec, square=target == "Round badge"),
        quality=quality,
    )
    # What decides, now and whenever it is reopened, how it is cleaned.
    artwork.metadata["traced"] = True
    st.session_state.untraced_draft = None
    return artwork


def _cast_for_drawing() -> list[tuple[str, str, str, str, str]]:
    """The ticked ids, resolved against who is actually still saved."""

    return _resolve_cast(st.session_state.get("chosen_characters", []))


def _recorded_cast() -> list[tuple[str, str, str, str, str]]:
    """Who a doodle was actually drawn with, not who is ticked now.

    _quick_generate records the cast a scene was drawn with on the artwork's
    own metadata, under "generation" -> "characters". Reading that back here,
    rather than the live tick list _cast_for_drawing reads, is what stops a
    redraw putting a character into a picture — a sample, or an ordinary
    idea drawn with no cast at all — that never had them. A picture drawn
    without a recorded cast falls back to none, whatever is ticked now.
    """

    recorded_ids = (
        st.session_state.get("current_metadata", {})
        .get("generation", {})
        .get("characters", [])
    )
    return _resolve_cast(recorded_ids)


def _current_generation_idea() -> str:
    idea = str(st.session_state.get("generation_idea", "")).strip()
    if not idea:
        raise GeneratorError(
            "Describe what Doodle should draw first.", code="missing_prompt"
        )
    return idea


def _quick_generate_demo(idea: str) -> None:
    """The built-in-sample path: one picture, chosen from disk, no charge.

    Drawn in a single call with no stop button, unlike the AI path below:
    there is nothing paid in flight to stop, and nothing already drawn to
    keep if a parent changed their mind partway through.
    """

    demos = list(list_demo_artwork().items())
    nonce = int(st.session_state.get("generation_nonce", 0))
    index = int(
        hashlib.sha256(f"{idea}|{nonce}".encode("utf-8")).hexdigest()[:8], 16
    ) % len(demos)
    demo_name, demo_path = demos[index]
    raw = demo_path.read_bytes()
    _set_current_artwork(
        raw,
        title=idea,
        metadata={
            "source": "Built-in sample",
            "sample": demo_name,
            "concept": idea,
        },
    )
    # A chain left over from an earlier picture would otherwise still be
    # what the change box and badge redraw act on.
    sample = GeneratedArtwork(
        image_bytes=raw,
        prompt=idea,
        provider="Built-in sample",
        model=demo_name,
        metadata={"sample": demo_name, "concept": idea},
    )
    _start_version_chain(sample)
    st.session_state.candidates = []
    _prepare_quick_outputs()
    _prepare_pair_outputs()


def _wants_grown_up_versions(options: dict) -> bool:
    """Whether each scene is to be drawn a second time at grown-up detail.

    That sheet is drawn from the children's one, so a provider that takes no
    reference pictures cannot make it, whatever the saved setting says.
    """

    spec = get_provider(_active_provider_id())
    return bool(options["pair_grown_up"]) and spec.max_reference_images >= 1


def _quick_wanted_count() -> int:
    """How many pictures this batch will draw, before the plan exists.

    Known from the settings alone: the number of scenes, doubled when each
    gets a grown-up version as well. Used only to show
    a true "drawing 1 of N" on the very first render, before
    _build_generation_plan has resolved the actual list of jobs.
    """

    options = quick_drawing_options(load_settings())
    return int(options["alternatives"]) * (
        2 if _wants_grown_up_versions(options) else 1
    )


def _clear_generation_plan() -> None:
    """Forget an in-progress or finished batch's plan and any pictures kept.

    Called whenever the generate screen stops for good — the batch finished,
    the parent stopped it, or it failed — so the next visit always starts
    from a fresh plan rather than quietly continuing a stale one.
    """

    st.session_state.generation_jobs = []
    st.session_state.generation_collected = []
    st.session_state.generation_seconds = []
    st.session_state.generation_uses_references = False
    st.session_state.generation_references = ()
    st.session_state.generation_people = ()
    st.session_state.generation_draft = None
    st.session_state.generation_chosen_ids = []
    st.session_state.generation_pairing = False
    st.session_state.generation_random_seed_base = 0
    st.session_state.generation_stop_requested = False


def _build_generation_plan(idea: str) -> None:
    """One-time setup for a batch: which pictures to draw, and their prompts.

    Everything here used to happen inside one call that then drew the whole
    batch in the same breath. Splitting the plan out means each picture can
    be drawn on its own script run — see _draw_next_quick_picture — with the
    page coming back to life, stop button and all, between each one.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    if not api_key:
        raise GeneratorError(
            f"Connect {spec.label} before generating artwork.",
            provider=spec.label,
            code="missing_key",
        )

    settings = load_settings()
    options = quick_drawing_options(settings)
    pairing = _wants_grown_up_versions(options)
    wanted = int(options["alternatives"])

    # The last chance to find out what a dropped picture shows. A parent who
    # drops one before connecting anything is sent from the homepage to the
    # connection screen and then straight here, never passing a drop well
    # again, so without this their drawing is planned from the placeholder
    # phrase and the alternatives are pulled apart along axes derived from
    # words nobody wrote.
    if _dropped_picture() and not st.session_state.get("dropped_picture_described"):
        try:
            st.session_state.dropped_picture_appearance = describe_appearance(
                _dropped_picture(), provider_id=provider_id, api_key=api_key
            )
        except (GeneratorError, ValueError) as exc:
            st.session_state.dropped_picture_appearance = ""
            model_watch.record_problem(
                "picture",
                "Your picture was not described to the artist, only attached.",
                exc,
                provider_id,
            )
        st.session_state.dropped_picture_described = True
        if idea == DROPPED_PICTURE_IDEA:
            idea = _dropped_picture_idea()
            st.session_state.generation_idea = idea

    # One alternative needs no plan: the brief exists to pull several
    # drawings of one idea apart from each other.
    chosen = _cast_for_drawing()
    dropped = _dropped_picture()
    # Whoever plans the scenes cannot see a dropped picture, so they are told
    # what is in it. With no words typed the idea is already that description.
    wordless = bool(dropped) and idea == _dropped_picture_idea()
    shown = str(st.session_state.get("dropped_picture_appearance", "")).strip()
    in_picture = (
        f"what is in the reader's own picture ({shown})"
        if dropped and shown and not wordless
        else ""
    )
    briefs = [""]
    if wanted > 1:
        briefs = list(
            build_variation_briefs(
                idea,
                wanted,
                provider_id=provider_id,
                api_key=api_key,
                cast=[
                    *(f"{name} (a {kind})" for _, name, kind, *_rest in chosen),
                    *((in_picture,) if in_picture else ()),
                ],
            )
        )

    # Each scene is drawn at every level here before the next is begun, so a
    # batch stopped partway leaves whole scenes rather than three children's
    # sheets and no grown-up one.
    levels = [str(options["age_profile"])] + ([GROWN_UP_LEVEL] if pairing else [])

    # A caricature is one picture of one thing, not a scene, so it takes the
    # short road out of here before any of the scene machinery runs. Several
    # alternatives would be identical, because the caricature builder takes no
    # variation brief; pairing would draw the same face twice; and the picture
    # is composed for a square rather than an A4 page.
    if dropped and str(st.session_state.get("home_style", "")) == CARICATURE_STYLE:
        st.session_state.generation_jobs = [
            {
                "prompt": build_caricature_prompt(
                    "",
                    "object",
                    "",
                    str(st.session_state.get("dropped_picture_appearance", "")),
                    age_profile=str(options["age_profile"]),
                ),
                "level": str(options["age_profile"]),
                "brief": "",
                "square": True,
            }
        ]
        st.session_state.generation_collected = []
        st.session_state.generation_seconds = []
        st.session_state.generation_uses_references = True
        st.session_state.generation_references = (dropped,)
        st.session_state.generation_people = ()
        st.session_state.generation_chosen_ids = []
        st.session_state.generation_pairing = False
        st.session_state.generation_random_seed_base = 0
        return

    if dropped and chosen:
        # The cast picker gives a slot back while a picture is attached, but
        # only by disabling further ticks — an already-ticked box stays enabled
        # so unticking back under the cap is possible, and nothing unticks
        # anyone when the picture arrives after the ticking. So a parent who
        # fills every slot and then drops a picture reaches here with one
        # reference too many, and refine_with_provider would refuse the first
        # job and kill the whole batch. Trimmed here, where the request is
        # actually assembled, rather than trusted to the interface.
        room = spec.max_reference_images - 1
        if len(chosen) > room:
            dropped_name = (
                st.session_state.get("dropped_picture_name") or "your picture"
            )
            st.session_state.generation_notice = (
                f"{spec.label} looks at {spec.max_reference_images} pictures at "
                f"once, so this drawing uses {dropped_name} and the first "
                f"{room} of your characters."
            )
            chosen = chosen[:room]
    if chosen or dropped:
        # A drawing carrying any picture goes through refine_with_provider,
        # the call that takes references, rather than generate_with_provider.
        #
        # For a saved character that is what Doodle has already drawn of them,
        # their sheets or their portrait, and never a whole photograph: every
        # scene has to agree with the drawing the parent approved, and one made
        # from the photograph is a second reading of the same face, close but
        # not the same child.
        #
        # A dropped picture is the other way round, because there is no
        # portrait: whatever was dropped is the only reference there is.
        likenesses = _cast_likenesses(
            chosen, limit=spec.max_reference_images - (1 if dropped else 0)
        )
        # The dropped picture goes between the cast's own pictures and their
        # close-ups, because the ordinal words in the prompt are the only thing
        # binding a picture to what it shows and build_character_scene_prompt
        # introduces it in that position.
        references = (
            *likenesses.leads,
            *((dropped,) if dropped else ()),
            *likenesses.close_ups,
        )
        # With no words typed the picture is drawn as it is, and a layout made
        # up from its description would only argue with it.
        stagings = [
            replace(staging, layout="") if wordless else staging
            for staging in stage_scenes(
                [
                    f"{brief or idea}"
                    + (f" (It is about {in_picture})" if in_picture else "")
                    for brief in briefs
                ],
                [name for _, name, _kind, _marks, _appearance in chosen],
                looks=[appearance for *_rest, appearance in chosen],
                style_note=STYLE_PRESETS[options["style"]].instruction,
                provider_id=provider_id,
                api_key=api_key,
            )
        ]
        prompts = [
            build_character_scene_prompt(
                # The photograph is attached to this request and its
                # description is read out in the introduction below. The scene
                # slot gets the errand instead of a second copy of the words.
                _dropped_picture_scene(idea) if dropped else idea,
                [
                    (name, kind, marks, appearance)
                    for _, name, kind, marks, appearance in chosen
                ],
                dropped_appearance=(
                    str(st.session_state.get("dropped_picture_appearance", ""))
                    if dropped
                    else None
                ),
                age_profile=level,
                style_name=str(options["style"]),
                target="A4 page",
                variation_brief=brief,
                layout=staging.layout,
                faces=staging.faces,
                close_ups=likenesses.close_up_counts,
                sheets=likenesses.sheet_counts,
            )
            for brief, staging in zip(briefs, stagings)
            for level in levels
        ]
        # A page to colour with a real person in it is drawn in pencil and then
        # traced. A pencil picture is finished as it is.
        people = () if STYLE_PRESETS[options["style"]].shaded else likenesses.people
    else:
        references = ()
        people = ()
        stagings = stage_scenes(
            [brief or idea for brief in briefs],
            style_note=STYLE_PRESETS[options["style"]].instruction,
            provider_id=provider_id,
            api_key=api_key,
        )
        prompts = [
            build_colouring_prompt(
                idea,
                age_profile=level,
                style_name=str(options["style"]),
                target="A4 page",
                extra_instructions=(
                    ""
                    if STYLE_PRESETS[options["style"]].shaded
                    else "One clear subject or action, generous white space, no caption or text."
                ),
                variation_brief=brief,
                layout=staging.layout,
            )
            for brief, staging in zip(briefs, stagings)
            for level in levels
        ]

    nonce = int(st.session_state.get("generation_nonce", 0))
    random_seed_base = int(
        hashlib.sha256(f"{idea}|{nonce}".encode("utf-8")).hexdigest()[:8], 16
    )

    st.session_state.generation_jobs = [
        {
            "prompt": prompt,
            "level": level,
            "brief": brief,
            "layout": staging.layout,
            "faces": staging.faces,
            "style": str(options["style"]),
            # A scene's grown-up sheet is drawn from the children's one just
            # before it rather than from the same words again, so its prompt
            # is built at drawing time when that first sheet exists.
            "pair_partner": pairing and level == GROWN_UP_LEVEL,
        }
        for prompt, (brief, staging, level) in zip(
            prompts,
            [
                (brief, staging, level)
                for brief, staging in zip(briefs, stagings)
                for level in levels
            ],
        )
    ]
    st.session_state.generation_collected = []
    st.session_state.generation_seconds = []
    st.session_state.generation_uses_references = bool(chosen or dropped)
    st.session_state.generation_references = references
    st.session_state.generation_people = people
    st.session_state.generation_draft = None
    st.session_state.generation_chosen_ids = [
        character_id for character_id, *_ in chosen
    ]
    st.session_state.generation_pairing = pairing
    st.session_state.generation_random_seed_base = random_seed_base


def _recorded_or_chosen_cast() -> list[tuple[str, str, str, str, str]]:
    """The cast this batch was planned with, resolved back to their details.

    generation_chosen_ids is frozen when the plan is built, so it is the right
    list even if a parent unticks somebody while the batch is still drawing.
    """

    return _resolve_cast(list(st.session_state.get("generation_chosen_ids") or []))


def _quality_for_plan(settings: dict) -> str:
    """How carefully the planned pictures are drawn, which is also how long
    they take: the waiting screen asks here too, so it compares like with like."""

    shaded = any(
        _is_shaded({"generation": job})
        for job in st.session_state.get("generation_jobs") or []
    )
    if shaded or st.session_state.get("generation_chosen_ids"):
        return CAST_SCENE_QUALITY
    # Medium rather than low: low quality renders more fine detail as pale
    # grey that the black/white pass then breaks up.
    return str(settings.get("openai_quality", DEFAULT_QUALITY))


def _draw_next_quick_picture(job_index: int) -> GeneratedArtwork:
    """Draw exactly one picture from the frozen plan: one paid call.

    Whichever provider is connected, generate_with_provider and
    refine_with_provider each make one request per prompt they are handed,
    so passing a single-item prompt list is what keeps this to one call.
    """

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    settings = load_settings()
    model = _model_for(provider_id, spec, settings)
    quality = _quality_for_plan(settings)

    job = st.session_state.generation_jobs[job_index]
    chosen_ids = list(st.session_state.generation_chosen_ids)

    # A grown-up sheet is drawn FROM the children's one of the same scene, which
    # is the picture collected just before it. Drawn from the same words
    # instead, the two sheets simply diverge — reported 2026-08-31 as two
    # different pictures under a caption promising the same scene.
    pair_source = None
    if job.get("pair_partner"):
        pair_source = st.session_state.generation_collected[job_index - 1].image_bytes

    started = time.monotonic()
    people = tuple(st.session_state.get("generation_people") or ())
    if people:
        # Both versions of a scene are traced from one pencil drawing, which is
        # what makes them the same picture.
        draft = (
            st.session_state.get("generation_draft")
            if job.get("pair_partner")
            else None
        )
        if draft is None:
            draft = _pencil_draft(
                # Not the prompt: planning it again words the faces differently.
                (
                    "page",
                    _current_generation_idea(),
                    job["style"],
                    job["level"],
                    st.session_state.generation_references,
                ),
                provider_id=provider_id,
                api_key=api_key,
                prompt=job["prompt"],
                reference_images=st.session_state.generation_references,
                model=model,
                size=spec.portrait_size,
                quality=quality,
            )
            if st.session_state.get("generation_pairing"):
                st.session_state.generation_draft = draft
        artwork = _trace_page(
            draft,
            people,
            level=str(job["level"]),
            style=str(job["style"]),
            model=model,
            quality=quality,
        )
    elif pair_source is not None:
        # The first sheet leads, so the ordinal words in any cast introduction
        # still line up behind it; the cast is trimmed to leave it room rather
        # than letting the provider refuse the whole request.
        room = max(0, spec.max_reference_images - 1)
        references = (
            pair_source,
            *tuple(st.session_state.generation_references)[:room],
        )
        artwork = refine_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompt=build_paired_sheet_prompt(
                # The scene's own description, as the children's sheet had it.
                job["brief"] or _current_generation_idea(),
                [
                    (name, kind, marks, appearance)
                    for _, name, kind, marks, appearance in _recorded_or_chosen_cast()
                ],
                age_profile=str(job["level"]),
                style_name=str(quick_drawing_options(settings)["style"]),
            ),
            reference_images=references,
            model=model,
            size=spec.portrait_size,
            quality=quality,
        )
    elif st.session_state.generation_uses_references:
        artwork = refine_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompt=job["prompt"],
            reference_images=st.session_state.generation_references,
            model=model,
            # A caricature is framed with clear space all round rather than
            # composed for a portrait page, and the characters screen already
            # draws its own on a square for the same reason.
            size=spec.square_size if job.get("square") else spec.portrait_size,
            quality=quality,
        )
    else:
        # Advances the seed by this job's position, the same offset
        # generate_with_provider's own per-prompt loop would have applied
        # had the whole batch still been handed to it as one list.
        random_seed = int(st.session_state.generation_random_seed_base) + job_index
        artworks = generate_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompts=[job["prompt"]],
            model=model,
            size=spec.portrait_size,
            quality=quality,
            random_seed=random_seed,
        )
        artwork = artworks[0]

    # Timed around the paid call alone. Timing the whole script run would fold
    # in the planning call that only the first picture of a batch carries and
    # the two PDF builds only the last one carries, and neither is time spent
    # waiting for this picture. Recorded before anything below can raise, so a
    # slow drawing still teaches the next wait what to expect.
    drawn_in = time.monotonic() - started
    record_timing(
        seconds=drawn_in,
        settings_key=settings_key(
            provider=provider_id,
            model=model,
            quality=quality,
            size=spec.portrait_size,
            with_references=bool(st.session_state.generation_uses_references),
            traced=bool(people),
        ),
    )
    st.session_state.generation_seconds = [
        *st.session_state.get("generation_seconds", []),
        drawn_in,
    ]

    artwork.metadata["brief"] = job["brief"]
    artwork.metadata["layout"] = job.get("layout", "")
    artwork.metadata["faces"] = job.get("faces", "")
    artwork.metadata["detail_level"] = job["level"]
    # What decides, now and whenever it is reopened, whether its greys are kept.
    artwork.metadata["style"] = job.get("style", "")
    # Recorded so a later badge redraw draws whoever was actually in this
    # picture, never whoever happens to be ticked when that button is
    # pressed — see _recorded_cast.
    artwork.metadata["characters"] = chosen_ids
    return artwork


def _finish_quick_generation() -> None:
    """Adopt whatever has been drawn and land on the result screen.

    Called both when a batch finishes on its own and when a parent stops it
    partway through: either way, whatever is in generation_collected is
    everything that gets kept, exactly as if that many had been asked for.
    """

    idea = str(st.session_state.get("generation_idea", ""))
    collected = list(st.session_state.get("generation_collected") or [])
    pairing = bool(st.session_state.get("generation_pairing"))
    chosen_ids = list(st.session_state.get("generation_chosen_ids") or [])

    scenes = split_pairing_results(collected, pairing=pairing)

    st.session_state.candidates = scenes if len(scenes) > 1 else []
    _adopt_artwork(scenes[0], idea, characters=chosen_ids)
    st.session_state.pair_raw = scenes[0].grown_up

    _clear_generation_plan()
    _prepare_quick_outputs()
    _prepare_pair_outputs()
    st.session_state.screen = "result"


def _quick_clean(raw: bytes, metadata: dict | None) -> bytes:
    """The same cleaning pass the result screen shows, cached by content.

    Shared with recording: a newly recorded entry's processed.png is this
    same call, so drawing one costs nothing extra and reopening it later
    shows exactly what the result screen showed at the time.
    """

    if _is_shaded(metadata):
        return _cached_shaded(raw)
    if _is_traced(metadata):
        return _cached_traced(raw)
    # Take the tuned defaults rather than repeating them. A copied number here
    # was quietly undoing the threshold set everywhere else, on the very first
    # picture a new user sees.
    quick_defaults = ProcessingOptions(despeckle_size=3)
    return _cached_process(
        raw,
        quick_defaults.threshold,
        quick_defaults.auto_invert,
        quick_defaults.crop_whitespace,
        quick_defaults.padding_percent,
        quick_defaults.despeckle_size,
        quick_defaults.thicken_pixels,
    )


def _prepare_quick_outputs() -> None:
    """Clean the current picture and build its A4 PDF."""

    processed = _quick_clean(
        st.session_state.current_raw, st.session_state.current_metadata
    )
    config = FullPageConfig(
        page_width_mm=210.0,
        page_height_mm=297.0,
        margin_mm=12.0,
        caption="",
        caption_font_size_pt=17.0,
        caption_area_mm=27.0,
    )
    st.session_state.quick_processed = processed
    st.session_state.quick_pdf = create_full_page_pdf(processed, config)


A4_SHEET = FullPageConfig(
    page_width_mm=210.0,
    page_height_mm=297.0,
    margin_mm=12.0,
    caption="",
    caption_font_size_pt=17.0,
    caption_area_mm=27.0,
)

BADGE_58MM = CircleSheetConfig(
    finished_diameter_mm=58.0, cut_diameter_mm=58.0, safe_diameter_mm=50.0
)


def _prepare_pair_outputs() -> None:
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

    fine = ProcessingOptions(despeckle_size=1, thicken_pixels=0)
    processed = (
        _cached_traced(raw)
        if _is_pair_traced(st.session_state.current_metadata)
        else _cached_process(
            raw,
            fine.threshold,
            fine.auto_invert,
            fine.crop_whitespace,
            fine.padding_percent,
            fine.despeckle_size,
            fine.thicken_pixels,
        )
    )
    st.session_state.pair_processed = processed
    st.session_state.pair_pdf = create_full_page_pdf(processed, A4_SHEET)

    doodle_id = _current_doodle_id()
    if doodle_id:
        attach_pair(doodle_id, raw_image=raw, processed_image=processed)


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
            _send_to_printer(pdf_bytes)
        _render_print_help(
            pdf_bytes,
            file_name=f"{_slug(st.session_state.current_title)}-grown-up-a4.pdf",
            key="grown_up",
            scale_note=False,
        )


# TARGET_RULES["Round badge"] already asks for a square, corners-empty
# composition, but naming the crop explicitly is what actually keeps a model
# from filling the corners anyway — the same lesson BADGE_CORNERS_RULE
# records for the caricature prompt.
_BADGE_REDRAW_EXTRA_INSTRUCTIONS = (
    "This picture will be cut into a circle to make a badge, so keep the "
    "four corners empty and fill the frame with one clear subject."
)


def _render_badge_strip() -> None:
    """Every finished doodle, already fitted to a 58 mm badge for free.

    Keyed by a hash of the picture actually on screen, the same shape
    colour_previews already uses for the coloured-copy cache: a redraw, a
    refinement or a swapped alternative all just change quick_processed, and
    whatever that now is gets looked up (or computed and cached) fresh here.
    Nothing has to remember to call a separate "keep the badge in sync"
    function, so no path can leave a stale one behind.
    """

    processed = st.session_state.get("quick_processed")
    if not processed:
        return

    # Read once per run, whether or not the preview cache hits: the badge
    # sheet built below needs the same profile, and loading it only on a
    # cache miss left it undefined the rest of the time.
    calibration = CalibrationProfile.from_dict(load_settings().get("calibration"))

    cache = st.session_state.setdefault("badge_previews", {})
    key = _colour_key(processed)
    preview = cache.get(key)
    if preview is None:
        preview = _cached_badge_preview(
            processed,
            json.dumps(asdict(BADGE_58MM), sort_keys=True),
            json.dumps(calibration.to_dict(), sort_keys=True),
        )
        cache[key] = preview

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)

    # Collapsed by default. The preview is a full-width circle, and left open
    # it was the tallest thing on the result screen for a parent who only
    # wanted the A4 sheet.
    with st.expander("Your badge"):
        st.image(preview, width="stretch")
        st.caption(
            "Your doodle fitted to a 58 mm badge. Doodle can draw it again "
            "composed for the circle instead, which costs one generation, or two "
            "with a real person in it."
        )
        if st.button(
            "Draw it for a badge",
            width="stretch",
            icon=":material/badge:",
            key="draw_for_badge",
            disabled=not api_key,
        ) and not _drawing_already_in_flight("busy_badge"):
            idea = (
                str(
                    st.session_state.get("current_metadata", {}).get("concept")
                    or st.session_state.get("current_title", "")
                ).strip()
                or "Doodle"
            )
            settings = load_settings()
            options = quick_drawing_options(settings)
            model = _model_for(provider_id, spec, settings)
            style = _style_for_change(str(options["style"]))
            # The cast this doodle was actually drawn with, not whoever is
            # ticked right now: ticking someone after the fact must not put
            # them into a picture — a sample, or an ordinary idea drawn
            # with no cast — that never had them.
            chosen = _recorded_cast()
            quality = (
                CAST_SCENE_QUALITY
                if chosen or STYLE_PRESETS[style].shaded
                else str(settings.get("openai_quality", DEFAULT_QUALITY))
            )

            try:
                with _mark_in_flight("busy_badge"):
                    with st.spinner("Composing it for a badge…"):
                        # A circle is a new composition, so the scene is worked
                        # out again for it.
                        (staging,) = stage_scenes(
                            [idea],
                            [name for _, name, *_rest in chosen],
                            looks=[appearance for *_rest, appearance in chosen],
                            target="Round badge",
                            style_note=STYLE_PRESETS[style].instruction,
                            provider_id=provider_id,
                            api_key=api_key,
                        )
                        if chosen:
                            # The same pictures the scene was drawn from,
                            # so a badge of your daughter is the same girl as
                            # the page it was cut from.
                            likenesses = _cast_likenesses(
                                chosen, limit=spec.max_reference_images
                            )
                            request = dict(
                                provider_id=provider_id,
                                api_key=api_key,
                                prompt=build_character_scene_prompt(
                                    idea,
                                    [
                                        (name, kind, marks, appearance)
                                        for _, name, kind, marks, appearance in chosen
                                    ],
                                    age_profile=str(options["age_profile"]),
                                    style_name=style,
                                    target="Round badge",
                                    extra_instructions=_BADGE_REDRAW_EXTRA_INSTRUCTIONS,
                                    layout=staging.layout,
                                    faces=staging.faces,
                                    close_ups=likenesses.close_up_counts,
                                    sheets=likenesses.sheet_counts,
                                ),
                                reference_images=likenesses.pictures,
                                model=model,
                                size=spec.square_size,
                                quality=quality,
                            )
                            if likenesses.people and not STYLE_PRESETS[style].shaded:
                                level = str(options["age_profile"])
                                artwork = _trace_page(
                                    _pencil_draft(
                                        (
                                            "badge",
                                            idea,
                                            style,
                                            level,
                                            likenesses.pictures,
                                        ),
                                        **request,
                                    ),
                                    likenesses.people,
                                    level=level,
                                    style=style,
                                    model=model,
                                    quality=quality,
                                    target="Round badge",
                                )
                            else:
                                artwork = refine_with_provider(**request)
                        else:
                            artworks = generate_with_provider(
                                provider_id=provider_id,
                                api_key=api_key,
                                prompts=[
                                    build_colouring_prompt(
                                        idea,
                                        age_profile=str(options["age_profile"]),
                                        style_name=style,
                                        target="Round badge",
                                        extra_instructions=_BADGE_REDRAW_EXTRA_INSTRUCTIONS,
                                        layout=staging.layout,
                                    )
                                ],
                                model=model,
                                size=spec.square_size,
                                quality=quality,
                            )
                            artwork = artworks[0]
            except GeneratorError as exc:
                _show_guidance(exc.code, detail=str(exc))
            else:
                artwork.metadata["style"] = style
                artwork.metadata["layout"] = staging.layout
                artwork.metadata["faces"] = staging.faces
                st.session_state.candidates = []
                _adopt_artwork(
                    artwork,
                    idea,
                    characters=[character_id for character_id, *_ in chosen],
                )
                _prepare_quick_outputs()
                st.rerun()

        # The strip previewed a badge and, above, can charge a generation to
        # compose one, so it has to be able to produce an actual badge too:
        # the same circle-sheet layout Doodle Studio's "A4 circle sheet"
        # export uses, at the 58 mm size this strip already advertises.
        sheet_pdf = _cached_badge_sheet_pdf(
            processed,
            json.dumps(asdict(BADGE_58MM), sort_keys=True),
            json.dumps(calibration.to_dict(), sort_keys=True),
        )
        st.caption("An A4 sheet of these badges, ready to cut out.")
        if st.button(
            "Print your badges",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_badges",
        ):
            _send_to_printer(sheet_pdf)
        _render_print_help(
            sheet_pdf,
            file_name=f"{_slug(st.session_state.current_title)}-58mm-badges.pdf",
            key="badges",
            scale_note=False,
        )


# A failure about the picture or the cast Doodle was asked to draw, not
# about the connection: routing these to the Connect screen showed "such-
# and-such is connected" next to a message naming no provider at all, and
# on a provider the Connect screen's stale-provider filter did not match
# (Google Gemini, reached only through this feature's reference-image
# call), the parent was moved there with nothing shown at all.
_PICTURE_OR_CAST_CODES = frozenset(
    {
        "content",
        "missing_prompt",
        "photo_declined",
        "too_many_references",
        "no_reference_support",
        "missing_picture",
        # The homepage holds the model picker and the offer of newer ones.
        "model_gone",
    }
)


def _route_generation_failure(exc: GeneratorError) -> None:
    """Send a failed drawing attempt to the screen its kind of failure needs.

    A failure about the picture or the cast Doodle was asked to draw, not
    about the connection: routing these to the Connect screen showed "such-
    and-such is connected" next to a message naming no provider at all, and
    on a provider the Connect screen's stale-provider filter did not match
    (Google Gemini, reached only through this feature's reference-image
    call), the parent was moved there with nothing shown at all.
    """

    provider_id = _active_provider_id()
    _key, source = _provider_key(provider_id)
    if exc.code in _PICTURE_OR_CAST_CODES:
        st.session_state.home_error = str(exc)
        st.session_state.home_error_code = exc.code
        st.session_state.home_prompt = st.session_state.generation_idea
        st.session_state.screen = "home"
    else:
        st.session_state.home_error_code = ""
        st.session_state.connection_error = _provider_connection_message(exc)
        st.session_state.connect_return = "generate"
        st.session_state.connect_replace = exc.code in {
            "authentication",
            "permission",
        }
        if exc.code == "authentication":
            session_keys = dict(st.session_state.get("session_provider_keys", {}))
            session_keys.pop(provider_id, None)
            st.session_state.session_provider_keys = session_keys
            if source == "this Mac":
                delete_provider_key(provider_id)
        st.session_state.screen = "connect"


def _route_generation_value_error(exc: ValueError) -> None:
    # Undecodable image bytes, or artwork the layout cannot place. Without
    # this the user sees a traceback and the screen stays on "generate", so
    # every rerun fires another paid generation.
    st.session_state.home_error = (
        f"That picture could not be prepared for printing: {exc}"
    )
    st.session_state.home_error_code = ""
    st.session_state.home_prompt = st.session_state.generation_idea
    st.session_state.screen = "home"


def _stop_quick_generation() -> None:
    """Handle a press of Stop: keep whatever is drawn, or go home with
    nothing lost if nothing has been drawn yet.

    The request already sent for the picture in flight, if any, still
    finishes and is still charged — this only stops the ones after it, by
    never starting them.
    """

    if st.session_state.get("generation_collected"):
        _finish_quick_generation()
        return
    st.session_state.home_prompt = st.session_state.get("generation_idea", "")
    st.session_state.screen = "home"
    _clear_generation_plan()


def _keep_partial_batch_progress(message: str) -> bool:
    """A failure partway through a batch should keep what already
    succeeded, the way a parent-pressed Stop does — those pictures were
    already drawn and already charged for. Returns False, doing nothing,
    when nothing has been collected yet: there is nothing to keep, so the
    caller falls through to its usual failure routing unchanged.
    """

    if not st.session_state.get("generation_collected"):
        return False
    done = sum(1 for sheet in st.session_state.generation_collected if sheet)
    total = len(st.session_state.get("generation_jobs") or [])
    st.session_state.generation_notice = (
        f"Doodle drew {done} of the {total} pictures you asked for; the "
        f"rest could not be drawn: {message} What worked is ready below."
    )
    _finish_quick_generation()
    return True


# Every keyframe name carries __I__, replaced with the picture's index, for
# the reason given in _waiting_chart_html. `width:100%` beside the max-width
# rather than relying on the auto margins alone: an automatic cross-axis margin
# on a flex child cancels the stretch that gives it its width, and the bars
# then share out nothing between them.
_WAITING_CHART_CSS = """
  .wait-hist{width:100%;max-width:520px;margin:1.15rem auto .2rem}
  .wait-hist__bars{display:flex;align-items:flex-end;gap:4px;height:104px;padding-top:6px}
  .wait-hist__bars i{
    flex:1 1 0;min-width:0;min-height:10px;
    border-radius:10px 10px 4px 4px;
    background:#fff;border:2.5px solid #e6e9ee;
    display:block;box-sizing:border-box;
    animation:wait-fill-__I__ __STEP__s ease-out forwards;
    animation-delay:calc(var(--i) * __STEP__s);
  }
  @keyframes wait-fill-__I__{
    0%{background:#fff;border-color:#e6e9ee;transform:translateY(0)}
    8%{background:var(--c);border-color:var(--c);transform:translateY(-6px)}
    56%{background:var(--c);border-color:var(--c);transform:translateY(-6px)}
    100%{background:var(--c);border-color:var(--c);transform:translateY(0)}
  }
  .wait-hist__bars i:nth-child(6n+1){--c:#4f46e5}
  .wait-hist__bars i:nth-child(6n+2){--c:#f45b69}
  .wait-hist__bars i:nth-child(6n+3){--c:#f5a623}
  .wait-hist__bars i:nth-child(6n+4){--c:#16a085}
  .wait-hist__bars i:nth-child(6n+5){--c:#8b5cf6}
  .wait-hist__bars i:nth-child(6n){--c:#0ea5e9}
  .wait-hist__rail{position:relative;height:20px;margin-top:4px}
  .wait-hist__spark{
    position:absolute;top:0;left:0;width:calc((100% + 4px)/18);
    text-align:center;line-height:1;font-family:Georgia,serif;
    font-size:1.15rem;color:#f5a623;
    animation:wait-spark-__I__ __AXIS__s steps(18,end) forwards;
  }
  @keyframes wait-spark-__I__{to{transform:translateX(1800%)}}
  .wait-hist__axis{display:flex;font-size:.72rem;color:#a9adb5;margin-top:-4px}
  .wait-hist__axis span{flex:1;text-align:center}
  .wait-hist__axis span:first-child{text-align:left}
  .wait-hist__axis span:last-child{text-align:right}
  .wait-hist__cap{
    font-size:.82rem;color:#8a8e94;margin:.55rem auto 0;
    max-width:420px;line-height:1.45;
  }
  /* Opening from no height at all, so a note that has not fired yet leaves no
     reserved gap under the chart waiting to be filled. */
  .wait-note{
    opacity:0;max-height:0;overflow:hidden;
    color:#8a4a3f;font-size:.86rem;max-width:440px;margin:0 auto;line-height:1.45;
    animation:wait-note-__I__ .45s ease forwards;
  }
  @keyframes wait-note-__I__{
    from{opacity:0;max-height:0}
    to{opacity:1;max-height:7rem}
  }
  .wait-note--slow{animation-delay:__SLOWEST__s}
  .wait-note--stuck{animation-delay:240s}
  /* The marching is information rather than decoration, so it keeps going for
     a reader who asks for less motion; only the bounce is dropped. */
  @media (prefers-reduced-motion: reduce){
    @keyframes wait-fill-__I__{
      0%{background:#fff;border-color:#e6e9ee}
      8%,100%{background:var(--c);border-color:var(--c)}
    }
  }
"""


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


def _current_settings_key() -> str:
    """What makes this drawing comparable with past ones."""

    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    settings = load_settings()
    return settings_key(
        provider=provider_id,
        model=_model_for(provider_id, spec, settings),
        quality=_quality_for_plan(settings),
        size=spec.portrait_size,
        with_references=bool(st.session_state.get("generation_uses_references")),
        traced=bool(st.session_state.get("generation_people")),
    )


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

    css = _WAITING_CHART_CSS.replace("__I__", str(job_index))
    css = css.replace("__SLOWEST__", f"{slowest:.0f}")
    css = css.replace("__STEP__", str(step)).replace(
        "__AXIS__", str(step * BUCKET_COUNT)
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


def _render_generating_screen() -> None:
    st.markdown(
        """
        <style>
          [data-testid="stHeader"], [data-testid="stToolbar"],
          [data-testid="collapsedControl"], [data-testid="stSidebar"] {display:none!important;}
          /* Every declaration here is marked important, including the ones
             that look as though they should not need it. Streamlit's own
             stylesheet outranks a plain declaration on this container, so this
             screen kept the 650px width that was marked and silently lost the
             centring and the full height that were not: everything rendered
             hard against the left edge with white space below it. */
          .block-container, [data-testid="stMainBlockContainer"] {
            max-width:650px!important;
            min-height:100dvh!important;
            padding:3rem 1.25rem 5rem!important;
            display:flex!important;
            flex-direction:column!important;
            justify-content:center!important;
            text-align:center!important;
            overflow:visible!important;
          }
          .drawing-title{font-size:1.35rem;font-weight:760;margin:.8rem 0 .35rem;}
          /* The child's own sentence, promoted from a grey caption to the
             largest words on the screen. She is the one standing here waiting
             for it, and she can hear it read back. */
          .drawing-idea{
            font-size:1.5rem;font-weight:720;color:#171717;
            max-width:520px;margin:0 auto 1.1rem;line-height:1.3;
          }
          .drawing-label{
            font-size:.73rem;font-weight:760;letter-spacing:.055em;color:#73777d;
            text-transform:uppercase;margin:.1rem 0 .35rem;
          }
          .drawing-progress{color:#676b70;font-weight:600;margin:0 0 .15rem;}
          /* Six shapes, one every eight tenths of a second, each rotated by
             the same angle as the matching letter of the wordmark so the reel
             reads as this app's rather than as a stock loader. Three of them
             are PlayStation face buttons, which was the reference asked for.
             The cross is left out on purpose: a cross reads as an error. */
          /* The six tools sit on top of one another and take turns being
             visible, rather than scrolling past a window. The scrolling version
             clipped: a step of 2.4rem is 38.4 pixels, the window rounded to 38,
             and the error accumulated until a slice of the next shape showed
             above the current one. Stacked, there is no window to be sliced by
             and no arithmetic to drift. */
          .drawing-reel{
            position:relative;height:82px;width:82px;margin:1rem auto .45rem;
          }
          .drawing-reel svg{
            position:absolute;inset:0;width:82px;height:82px;
            fill:none;stroke-width:3.2;
            stroke-linecap:round;stroke-linejoin:round;
            opacity:0;animation:drawing-reel 4.8s linear infinite;
          }
          @keyframes drawing-reel{
            0%,16.6%{opacity:1}
            16.7%,100%{opacity:0}
          }
          .drawing-reel svg:nth-child(1){animation-delay:0s}
          .drawing-reel svg:nth-child(2){animation-delay:.8s}
          .drawing-reel svg:nth-child(3){animation-delay:1.6s}
          .drawing-reel svg:nth-child(4){animation-delay:2.4s}
          .drawing-reel svg:nth-child(5){animation-delay:3.2s}
          .drawing-reel svg:nth-child(6){animation-delay:4s}
          .drawing-reel svg:nth-child(1){stroke:#4f46e5;rotate:-4deg;}
          .drawing-reel svg:nth-child(2){stroke:#f45b69;rotate:3deg;}
          .drawing-reel svg:nth-child(3){stroke:#f5a623;rotate:-2deg;}
          .drawing-reel svg:nth-child(4){stroke:#16a085;rotate:3deg;}
          .drawing-reel svg:nth-child(5){stroke:#8b5cf6;rotate:-3deg;}
          .drawing-reel svg:nth-child(6){stroke:#0ea5e9;rotate:2deg;}
          @media (prefers-reduced-motion: reduce){
            .drawing-reel svg{animation:none;opacity:0;}
            .drawing-reel svg:nth-child(1){opacity:1;}
          }
          /* The homepage's settings line answers questions this screen has
             already moved past; left on screen it renders beneath the
             spinner with Streamlit's default label clipping, since only the
             homepage carries the rules that stop that clipping. Simplest
             correct fix is to not show it here at all. */
          .st-key-doodle-home-settings {display:none!important;}
        </style>
        """,
        unsafe_allow_html=True,
    )
    _render_nav_arrows(where="generate")
    st.markdown(_doodle_logo("compact", centred=True), unsafe_allow_html=True)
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
        # a live count and a way to stop the rest — see _build_generation_plan
        # and _draw_next_quick_picture.
        jobs = st.session_state.get("generation_jobs") or []
        done = len(st.session_state.get("generation_collected") or [])
        total = len(jobs) if jobs else _quick_wanted_count()
        now = min(done + 1, total)
        progress = f"Drawing {now} of {total}"
        if (
            st.session_state.get("generation_pairing")
            if jobs
            else _wants_grown_up_versions(quick_drawing_options(load_settings()))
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
        waiting_provider_id = _active_provider_id()
        waiting_spec = get_provider(waiting_provider_id)
        waiting_model = _model_for(waiting_provider_id, waiting_spec, load_settings())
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
            _stop_quick_generation()
            st.rerun()
            return

    try:
        idea = _current_generation_idea()
        if is_demo:
            # No elapsed clock: this reads a picture off the disk.
            with st.spinner("Opening the sample picture…"):
                _quick_generate_demo(idea)
            st.session_state.screen = "result"
        else:
            if not st.session_state.get("generation_jobs"):
                # Its own spinner because planning several alternatives makes a
                # text-model call of its own, and it happens before the drawing
                # spinner exists — so the first thing a parent waited through
                # was the only part of the screen with nothing moving on it.
                with st.spinner("Working out what to draw…", show_time=True):
                    _build_generation_plan(idea)
            jobs = st.session_state.generation_jobs
            job_index = len(st.session_state.generation_collected)
            chart_slot.markdown(_waiting_chart_html(job_index), unsafe_allow_html=True)
            # show_time is Streamlit's own elapsed counter, driven by the
            # browser's clock rather than by Python, so it keeps ticking for
            # the whole blocked call. The screen rebuilds between pictures, so
            # it reads this picture rather than the batch.
            try:
                with st.spinner("Drawing the lines…", show_time=True):
                    artwork = _draw_next_quick_picture(job_index)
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
                    _active_provider_id(),
                )
            st.session_state.generation_collected = [
                *st.session_state.generation_collected,
                artwork,
            ]
            if len(st.session_state.generation_collected) >= len(jobs):
                _finish_quick_generation()
    except GeneratorError as exc:
        if not is_demo and _keep_partial_batch_progress(str(exc)):
            st.rerun()
            return
        if not is_demo:
            _clear_generation_plan()
        _route_generation_failure(exc)
        st.rerun()
        return
    except ValueError as exc:
        if not is_demo and _keep_partial_batch_progress(str(exc)):
            st.rerun()
            return
        if not is_demo:
            _clear_generation_plan()
        _route_generation_value_error(exc)
        st.rerun()
        return
    st.rerun()


def _redraw_with_chosen_model(provider_id: str) -> None:
    # A callback rather than code after the button, so the screen change is in
    # place before the rerun rather than one click late.
    settings = load_settings()
    settings[f"{provider_id}_model"] = st.session_state.redraw_model
    save_settings(settings)
    _forget_shown_problems()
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
    provider_id = _active_provider_id()
    spec = get_provider(provider_id)
    api_key, _source = _provider_key(provider_id)
    models = _models_for(provider_id, spec, load_settings())
    if not api_key or len(models) < 2:
        return
    current = _model_for(provider_id, spec, load_settings())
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


def _render_first_result() -> None:
    # Wider only when there are two sheets to stand beside each other. A single
    # doodle reads better in a column narrow enough to take in at a glance;
    # a pair pinned to 800px was the long scroll being complained about.
    scenes = _scenes_with_grown_up_versions()
    wide = bool(scenes or st.session_state.get("pair_processed"))
    result_width = "1360px" if wide else "800px"
    st.markdown(
        f"""
        <style>
          [data-testid="stHeader"], [data-testid="stToolbar"],
          [data-testid="stSidebar"], [data-testid="collapsedControl"] {{display:none!important;}}
          .block-container,[data-testid="stMainBlockContainer"] {{max-width:{result_width}!important;padding:2.5rem 1.15rem 4rem!important;overflow:visible!important;}}
          .happy-title{{text-align:center;font-size:1.1rem;font-weight:720;color:#34373b;margin:.5rem 0 .15rem;}}
          .happy-idea{{text-align:center;font-size:.94rem;color:#777b81;margin:0 0 1.15rem;}}
          [data-testid="stImage"] img{{border:1px solid #e5e7eb;border-radius:1rem;background:#fff;box-shadow:0 10px 30px rgba(20,20,20,.06);}}
          [data-testid="stForm"] [data-testid="InputInstructions"] {{display:none!important;}}
        </style>
        """,
        unsafe_allow_html=True,
    )
    # A test or a restored session can land here with current_raw set but no
    # doodle_id yet; recording it before the bar above reads its counts means
    # History and Favourites already see it on this same run.
    _current_doodle_id()
    _render_top_bar(where="result")

    if st.session_state.get("generation_notice"):
        st.warning(st.session_state.generation_notice, icon=":material/info:")
        st.session_state.generation_notice = ""
    _render_new_problems()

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
            _render_doodle_with_colours(processed, key_prefix="result")
        with yours:
            st.caption("Yours")
            _render_doodle_with_colours(
                pair_processed, key_prefix="grown_up", detailed=True
            )
    else:
        _render_doodle_with_colours(processed, key_prefix="result")
    took = _how_long_that_took()
    if took:
        st.caption(took)
    current_metadata = st.session_state.get("current_metadata") or {}
    drawn_with = _model_line(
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
            _forget_shown_problems()
            st.session_state.generation_nonce = (
                int(st.session_state.get("generation_nonce", 0)) + 1
            )
            st.session_state.screen = "generate"
            st.rerun()
    with love_col:
        doodle_id = _current_doodle_id()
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
            _send_to_printer(st.session_state.quick_pdf)
    with file_col:
        # Beside printing rather than inside the "nothing happened when I
        # pressed print" panel, where it had been sitting as the consolation
        # prize for a browser that refuses a print dialogue. Wanting the file
        # is as ordinary as wanting the printer.
        st.download_button(
            "Save as a PDF",
            data=st.session_state.quick_pdf,
            file_name=f"{_slug(st.session_state.current_title)}-a4.pdf",
            mime="application/pdf",
            width="stretch",
            icon=":material/download:",
            key="save_pdf_result",
        )

    _render_redraw_with_model()

    _render_print_help(
        st.session_state.quick_pdf,
        file_name=f"{_slug(st.session_state.current_title)}-a4.pdf",
        key="result",
    )

    _render_grown_up_sheet()

    # This box used to rewrite the original idea and draw a new picture from
    # scratch. Since alternatives started coming back genuinely different, that
    # no longer returned anything like what was on screen; it now changes the
    # picture itself.
    _render_likeness_help()
    _render_refine_controls(key_prefix="result")

    # Below changing the picture, not above it. Changing what is on screen is
    # the thing a parent reaches for next; the badge is an extra errand, and
    # a full-width circle between the sheet and the change box pushed that box
    # off the screen on a laptop.
    _render_badge_strip()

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
                st.session_state.connect_return = "result"
                st.session_state.connect_replace = False
                st.session_state.provider_choice = _active_provider_id()
                st.session_state.screen = "connect"
                st.rerun()


# Back and Forward. How this fits together, and why it is not built on
# Streamlit's own pages (each move there writes two browser-history entries, so
# the browser's Back needed pressing twice), is in
# docs/superpowers/specs/2026-09-12-history-favourites-navigation-design.md.
# Registered on every run, which Streamlit accepts silently because the
# definition never changes.
_BROWSER_HISTORY = st.components.v2.component("doodle_browser_history", js=LISTENER_JS)


def _place_now() -> tuple[str, str]:
    screen = str(st.session_state.screen)
    return screen, (
        _current_doodle_id() if screen in {"result", "wordsearch_result"} else ""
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
        if not stop.doodle or not _open_doodle(stop.doodle):
            st.session_state.screen = "home"
            return trail.replace_here("home")
        # _open_doodle chose the screen: a word search reopens on its own.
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
    _stop_quick_generation()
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


def _render_nav_arrows(*, where: str) -> None:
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


def _sync_navigation() -> None:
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

    moved = _BROWSER_HISTORY(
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


# A direct prompt should always enter the happy path. Injected artwork in tests or
# a restored session goes straight to the advanced studio. Only on a session's
# first run: after that a doodle in memory is simply the one being worked on,
# and Back to the homepage has to show the homepage rather than bounce to Studio.
if (
    st.session_state.nav_trail is None
    and st.session_state.current_raw is not None
    and st.session_state.screen == "home"
    and not st.session_state.home_prompt
):
    st.session_state.screen = "studio"

_sync_navigation()

if st.session_state.screen == "home":
    _render_homepage()
    st.stop()
if st.session_state.screen == "connect":
    _render_connection_setup()
    st.stop()
if st.session_state.screen == "generate":
    _render_generating_screen()
    st.stop()
if st.session_state.screen == "result":
    _render_first_result()
    st.stop()
if st.session_state.screen == "wordsearch_result":
    _render_word_search_result()
    st.stop()
if st.session_state.screen == "characters":
    _render_characters_screen()
    st.stop()
if st.session_state.screen == "history":
    _render_history_screen()
    st.stop()
if st.session_state.screen == "favourites":
    _render_favourites_screen()
    st.stop()

settings = load_settings()
calibration_profile = CalibrationProfile.from_dict(settings.get("calibration"))

_render_top_bar(where="studio")
st.markdown(
    '<div class="studio-subtitle">Turn an idea into a print-ready colouring page.</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("### Settings")
    studio_provider_id = _active_provider_id()
    studio_provider_labels = [spec.label for spec in PROVIDERS.values()]
    selected_provider_label = st.selectbox(
        "Image provider",
        studio_provider_labels,
        index=list(PROVIDERS).index(studio_provider_id),
    )
    selected_provider_id = provider_id_from_label(selected_provider_label)
    if selected_provider_id != studio_provider_id:
        _set_active_provider(selected_provider_id)
        studio_provider_id = selected_provider_id
        settings = load_settings()

    studio_provider = get_provider(studio_provider_id)
    api_key, api_key_source = _provider_key(studio_provider_id)
    if api_key:
        st.success(f"Connected · {mask_key(api_key)}")
        st.caption(f"Source: {api_key_source}")
    else:
        st.warning(f"{studio_provider.label} is not connected.")

    connection_label = (
        "Change connection" if api_key else f"Connect {studio_provider.label}"
    )
    if st.button(
        connection_label,
        type="secondary" if api_key else "primary",
        width="stretch",
        key="studio_connect_provider",
    ):
        st.session_state.connect_return = "studio"
        st.session_state.connect_replace = bool(api_key)
        st.session_state.provider_choice = studio_provider_id
        st.session_state.connection_error = None
        st.session_state.screen = "connect"
        st.rerun()

    saved_model = _model_for(studio_provider_id, studio_provider, settings)
    studio_models = _models_for(studio_provider_id, studio_provider, settings)
    model = st.selectbox(
        "Image model",
        studio_models,
        index=studio_models.index(saved_model),
    )
    quality = DEFAULT_QUALITY
    if studio_provider_id == "openai":
        saved_quality = str(settings.get("openai_quality", DEFAULT_QUALITY))
        if saved_quality not in {"low", "medium", "high"}:
            saved_quality = DEFAULT_QUALITY
        quality = st.select_slider(
            "Generation quality",
            options=["low", "medium", "high"],
            value=saved_quality,
        )

    if model != settings.get(f"{studio_provider_id}_model") or (
        studio_provider_id == "openai" and quality != settings.get("openai_quality")
    ):
        updated_settings = load_settings()
        updated_settings[f"{studio_provider_id}_model"] = model
        if studio_provider_id == "openai":
            updated_settings["openai_quality"] = quality
        save_settings(updated_settings)
        settings = updated_settings

    _render_model_manager(studio_provider_id, studio_provider, api_key, model)

    _render_problem_record(studio_provider_id, studio_provider)

    st.caption("Demo and upload modes work without a provider connection.")

    st.divider()
    st.markdown("### Print calibration")
    st.metric("Horizontal scale", f"{calibration_profile.x_scale * 100:.3f}%")
    st.metric("Vertical scale", f"{calibration_profile.y_scale * 100:.3f}%")
    if (
        abs(calibration_profile.x_offset_mm) > 0.001
        or abs(calibration_profile.y_offset_mm) > 0.001
    ):
        st.caption(
            f"Offset: x {calibration_profile.x_offset_mm:+.2f} mm, "
            f"y {calibration_profile.y_offset_mm:+.2f} mm"
        )

    st.divider()
    st.caption(f"Local data: {data_root()}")

create_tab, favourites_tab, calibration_tab, guide_tab = st.tabs(
    ["Create", "Favourites", "Print scale", "About"]
)

with create_tab:
    st.markdown(
        '<div class="step-label">Step 1 · Choose the artwork source</div>',
        unsafe_allow_html=True,
    )
    source_mode = st.radio(
        "Artwork source",
        ["Generate with AI", "Upload artwork", "Use demo artwork"],
        horizontal=True,
        label_visibility="collapsed",
    )

    if source_mode == "Generate with AI":
        with st.form("generation_form", clear_on_submit=False):
            idea = st.text_area(
                "Picture idea",
                key="generation_idea",
                height=90,
                help="Describe the subject and action. Captions are added later by the layout engine.",
            )
            field_1, field_2, field_3 = st.columns(3)
            with field_1:
                age_profile = st.selectbox("Who it is for", list(QUICK_AGE_CHOICES))
            with field_2:
                style_name = st.selectbox("Drawing profile", list(STYLE_PRESETS.keys()))
            with field_3:
                target = st.selectbox(
                    "Intended use", ["A4 page", "Round badge", "Flexible"]
                )

            field_4, field_5 = st.columns([1, 2])
            with field_4:
                variants = st.number_input(
                    "Alternatives", min_value=1, max_value=4, value=2, step=1
                )
            with field_5:
                extra = st.text_input(
                    "Extra direction",
                    placeholder="For example: wearing wellington boots",
                )

            generate_clicked = st.form_submit_button(
                "Draw it", type="primary", width="stretch", icon=":material/brush:"
            )

        if generate_clicked:
            if not idea.strip():
                st.error("Describe what Doodle should draw.")
            elif not api_key:
                st.session_state.generation_idea = idea.strip()
                st.session_state.connect_return = "studio"
                st.session_state.connect_replace = False
                st.session_state.provider_choice = studio_provider_id
                st.session_state.connection_error = None
                st.session_state.screen = "connect"
                st.rerun()
            elif _drawing_already_in_flight("busy_studio_generate"):
                # A queued replay of a click already being handled. Every
                # other paid control was guarded against this; this one sat
                # in top-level script code, not a function, and was left —
                # it spends money exactly as the others do.
                pass
            else:
                try:
                    with _mark_in_flight("busy_studio_generate"):
                        _forget_shown_problems()
                        with st.spinner("Planning the alternatives…"):
                            briefs = build_variation_briefs(
                                idea,
                                int(variants),
                                provider_id=studio_provider_id,
                                api_key=api_key,
                            )
                            stagings = stage_scenes(
                                [
                                    f"{brief} {extra.strip()}".strip()
                                    for brief in briefs
                                ],
                                target=target,
                                style_note=STYLE_PRESETS[style_name].instruction,
                                provider_id=studio_provider_id,
                                api_key=api_key,
                            )
                        variant_prompts = [
                            build_colouring_prompt(
                                idea,
                                age_profile=age_profile,
                                style_name=style_name,
                                target=target,
                                extra_instructions=extra,
                                variation_brief=brief,
                                layout=staging.layout,
                            )
                            for brief, staging in zip(briefs, stagings)
                        ]
                        size = (
                            studio_provider.portrait_size
                            if target == "A4 page"
                            else studio_provider.square_size
                        )
                        # Advance before deriving the seed. Recraft is the
                        # only provider given a seed, and holding it fixed
                        # returned the identical set of pictures every time
                        # the same idea was submitted twice, with no control
                        # to break the tie.
                        st.session_state.generation_nonce = (
                            int(st.session_state.get("generation_nonce", 0)) + 1
                        )
                        nonce = int(st.session_state.generation_nonce)
                        seed_source = f"{idea}|{style_name}|{target}|{nonce}"
                        random_seed = int(
                            hashlib.sha256(seed_source.encode("utf-8")).hexdigest()[:8],
                            16,
                        )
                        with st.spinner(f"Drawing {int(variants)} doodle(s)..."):
                            artworks = generate_with_provider(
                                provider_id=studio_provider_id,
                                api_key=api_key,
                                prompts=variant_prompts,
                                model=model,
                                size=size,
                                quality=quality,
                                random_seed=random_seed,
                            )
                        for artwork, brief, staging in zip(
                            artworks, briefs, stagings
                        ):
                            artwork.metadata["brief"] = brief
                            artwork.metadata["layout"] = staging.layout
                            artwork.metadata["style"] = style_name
                        st.session_state.candidates = artworks
                        first = artworks[0]
                        _set_current_artwork(
                            first.image_bytes,
                            title=idea,
                            metadata={
                                "source": first.provider,
                                "concept": idea,
                                "prompt": first.prompt,
                                "model": first.model,
                                "generation": first.metadata,
                            },
                        )
                        _start_version_chain(first)
                        st.success(
                            "Your doodles are ready. Choose one, then prepare it for print."
                        )
                except GeneratorError as exc:
                    if exc.code in {
                        "missing_key",
                        "authentication",
                        "permission",
                        "billing",
                        "verification",
                    }:
                        st.session_state.connection_error = (
                            _provider_connection_message(exc)
                        )
                        st.session_state.connect_return = "studio"
                        st.session_state.connect_replace = exc.code in {
                            "authentication",
                            "permission",
                        }
                        st.session_state.provider_choice = studio_provider_id
                        st.session_state.screen = "connect"
                        st.rerun()
                    _show_guidance(exc.code, detail=str(exc))
                except ValueError as exc:
                    _show_guidance("missing_prompt", detail=str(exc))

        # Below the drawing code, so a fault shows on the run that caused it.
        _render_new_problems()
        if st.session_state.candidates:
            st.subheader("Choose a doodle")
            gallery = st.columns(2)
            for index, candidate in enumerate(st.session_state.candidates):
                with gallery[index % 2]:
                    st.image(candidate.image_bytes, width="stretch")
                    if st.button(
                        "Use this doodle",
                        key=f"candidate_{index}",
                        width="stretch",
                    ):
                        concept = st.session_state.current_metadata.get(
                            "concept", "Generated colouring picture"
                        )
                        _set_current_artwork(
                            candidate.image_bytes,
                            title=concept,
                            metadata={
                                "source": candidate.provider,
                                "concept": concept,
                                "prompt": candidate.prompt,
                                "model": candidate.model,
                                "generation": candidate.metadata,
                            },
                        )
                        # Picking a different alternative abandons the previous
                        # chain rather than grafting onto it.
                        _start_version_chain(candidate)
                        st.rerun()
            if len(st.session_state.candidates) > 1:
                with st.expander("How the alternatives differ"):
                    for index, candidate in enumerate(
                        st.session_state.candidates, start=1
                    ):
                        st.markdown(f"**Alternative {index}**")
                        st.caption(candidate.metadata.get("brief", "—"))

            prompt_value = st.session_state.current_metadata.get("prompt")
            if prompt_value:
                with st.expander("Exact generation prompt"):
                    st.code(prompt_value, language="text")

    elif source_mode == "Upload artwork":
        # The same keyed container the drop script looks for, so a picture
        # dragged anywhere onto Studio lands here. HEIC joins the list while
        # we are in it: pillow_heif is registered at import and decodes it
        # perfectly well, and this door was refusing iPhone photographs the
        # characters door next to it has always accepted.
        with st.container(key="doodle-drop-well"):
            uploaded = st.file_uploader(
                "Upload a picture",
                type=list(DROP_EXTENSIONS),
                accept_multiple_files=False,
                help="PNG, JPG, WebP or a photo straight off a phone.",
            )
        upload_title = st.text_input("Artwork title", value="My colouring picture")
        if uploaded and st.button("Use uploaded artwork", type="primary"):
            # A phone photo used as "artwork" carries the same GPS, camera
            # make and capture time the characters door already strips from
            # an identical file (SEC-03); the original filename can carry a
            # child's name too, so it is dropped rather than recorded.
            try:
                prepared = prepare_photo(
                    uploaded.getvalue(), max_edge=MAX_ARTWORK_EDGE_PX
                )
            except ValueError as exc:
                st.error(str(exc))
            else:
                _set_current_artwork(
                    prepared,
                    title=upload_title,
                    metadata={"source": "Upload"},
                )
                st.rerun()

    else:
        demos = list_demo_artwork()
        demo_name = st.selectbox("Demo picture", list(demos.keys()))
        left, right = st.columns([2, 1])
        with left:
            st.image(str(demos[demo_name]), width="stretch")
        with right:
            st.write(
                "Use an original built-in drawing to test the complete print workflow without an API key."
            )
            if st.button("Use demo artwork", type="primary", width="stretch"):
                _set_current_artwork(
                    demos[demo_name].read_bytes(),
                    title=demo_name,
                    metadata={"source": "Built-in demo", "demo": demo_name},
                )
                st.rerun()

    if st.session_state.current_raw:
        st.divider()
        st.markdown(
            '<div class="step-label">Step 2 · Prepare clean line art</div>',
            unsafe_allow_html=True,
        )
        st.subheader(st.session_state.current_title or "Selected artwork")

        shaded = _is_shaded(st.session_state.current_metadata)
        if shaded or _is_traced(st.session_state.current_metadata):
            st.caption(
                "A pencil drawing keeps its shading, so there is nothing to clean up."
                if shaded
                else "This was traced from a pencil drawing. Its faces hang on fine "
                "lines that cleaning would blot, so only the paper is whitened."
            )
            processed = _quick_clean(
                st.session_state.current_raw, st.session_state.current_metadata
            )
        else:
            controls_1, controls_2, controls_3 = st.columns(3)
            with controls_1:
                threshold = st.slider(
                    "Black/white threshold",
                    min_value=80,
                    max_value=250,
                    value=240,
                    help="Higher values retain more faint grey marks as black.",
                )
                auto_invert = st.checkbox(
                    "Correct a dark background automatically", value=True
                )
            with controls_2:
                thicken_pixels = st.slider(
                    "Thicken lines", min_value=0, max_value=3, value=0
                )
                despeckle_label = st.selectbox(
                    "Remove tiny specks", ["Off", "Light", "Strong"]
                )
                despeckle_size = {"Off": 0, "Light": 3, "Strong": 5}[despeckle_label]
            with controls_3:
                crop_whitespace = st.checkbox("Crop excess white space", value=True)
                padding_percent = st.slider("White padding after crop", 0.0, 20.0, 5.0, 0.5)

            processed = _cached_process(
                st.session_state.current_raw,
                threshold,
                auto_invert,
                crop_whitespace,
                padding_percent,
                despeckle_size,
                thicken_pixels,
            )

        image_left, image_right = st.columns(2)
        with image_left:
            st.caption("Original")
            st.image(st.session_state.current_raw, width="stretch")
        with image_right:
            st.caption("Print-cleaned")
            st.image(processed, width="stretch")

        _render_refine_controls(key_prefix="studio")

        metrics = analyse_line_art(processed)
        metric_1, metric_2, metric_3 = st.columns(3)
        metric_1.metric("Processed width", f"{metrics['width_px']:,} px")
        metric_2.metric("Processed height", f"{metrics['height_px']:,} px")
        metric_3.metric("Black ink coverage", f"{metrics['ink_percent']:.2f}%")
        if shaded:
            # Plenty of dark is what shading is, and says nothing is wrong.
            pass
        elif metrics["ink_percent"] > 35:
            _show_guidance(
                "too_much_ink",
                detail=(
                    f"{metrics['ink_percent']:.1f}% of this picture is solid black."
                ),
            )
        elif metrics["ink_percent"] < 0.4:
            _show_guidance(
                "too_little_ink",
                detail=(
                    f"Only {metrics['ink_percent']:.2f}% of this picture is black line work."
                ),
            )

        png_col, save_col = st.columns([1, 1])
        with png_col:
            st.download_button(
                "Download cleaned PNG",
                data=processed,
                file_name=f"{_slug(st.session_state.current_title)}-clean.png",
                mime="image/png",
                width="stretch",
            )
        with save_col:
            save_title = st.text_input(
                "Name for this doodle",
                value=st.session_state.current_title or "Colouring picture",
                label_visibility="collapsed",
                placeholder="Name for this doodle",
            )
            if st.button(
                "Add to favourites", width="stretch", icon=":material/favorite:"
            ):
                studio_doodle_id = _current_doodle_id()
                update_doodle(
                    studio_doodle_id, title=save_title, processed_image=processed
                )
                set_favourite(studio_doodle_id, True)
                st.success("Added to your favourites.", icon=":material/check:")

        st.divider()
        st.markdown(
            '<div class="step-label">Step 3 · Define the physical layout</div>',
            unsafe_allow_html=True,
        )
        layout_type = st.radio(
            "Output format",
            ["A4 colouring page", "A4 circle sheet", "Custom-size page"],
            horizontal=True,
        )

        pdf_config = None
        pdf_kind = ""
        summary = ""
        filename = "doodle.pdf"
        active_calibration = CalibrationProfile()
        current_pdf_signature = ""

        if layout_type == "A4 colouring page":
            c1, c2, c3 = st.columns(3)
            with c1:
                orientation = st.selectbox("Orientation", ["Portrait", "Landscape"])
            with c2:
                margin_mm = st.number_input("Margin (mm)", 5.0, 40.0, 12.0, 0.5)
            with c3:
                caption_size = st.number_input(
                    "Caption size (pt)", 7.0, 36.0, 17.0, 0.5
                )
            caption = st.text_input("Caption (optional)", value="")
            page_w, page_h = _orientation_dimensions(orientation)
            pdf_config = FullPageConfig(
                page_width_mm=page_w,
                page_height_mm=page_h,
                margin_mm=float(margin_mm),
                caption=caption,
                caption_font_size_pt=float(caption_size),
                caption_area_mm=27.0,
            )
            pdf_kind = "full"
            summary = f"A4 {orientation.lower()}: {page_w:g} x {page_h:g} mm"
            filename = f"{_slug(st.session_state.current_title)}-a4.pdf"

        elif layout_type == "A4 circle sheet":
            row_1 = st.columns(4)
            with row_1[0]:
                finished = st.number_input("Finished face (mm)", 10.0, 180.0, 58.0, 0.1)
            with row_1[1]:
                cut = st.number_input(
                    "Paper cut diameter (mm)",
                    10.0,
                    200.0,
                    58.0,
                    0.1,
                    help="Use the paper-template diameter specified by the badge press, which may exceed the finished face.",
                )
            with row_1[2]:
                safe = st.number_input(
                    "Safe artwork diameter (mm)", 5.0, 180.0, 50.0, 0.1
                )
            with row_1[3]:
                copies = st.number_input(
                    "Copies",
                    0,
                    100,
                    0,
                    1,
                    help="Leave at zero to fill the sheet with as many as fit.",
                )

            row_2 = st.columns(4)
            with row_2[0]:
                sheet_margin = st.number_input(
                    "Outer margin (mm)", 0.0, 40.0, 10.0, 0.5, key="circle_margin_mm"
                )
            with row_2[1]:
                gap = st.number_input("Gap between cuts (mm)", 0.0, 30.0, 5.0, 0.5)
            with row_2[2]:
                apply_calibration = st.checkbox("Apply saved calibration", value=False)
            with row_2[3]:
                circle_caption_size = st.number_input(
                    "Caption size (pt)", 5.0, 16.0, 7.5, 0.5
                )

            circle_caption = st.text_input("Caption (optional)", value="")
            guide_1, guide_2, guide_3 = st.columns(3)
            with guide_1:
                show_cut = st.checkbox("Show cut line", value=True)
            with guide_2:
                show_finished = st.checkbox("Show finished-face guide", value=False)
            with guide_3:
                show_safe = st.checkbox("Show safe-area guide", value=False)

            fit_choice = st.segmented_control(
                "Artwork fit",
                ["Fit the whole picture", "Fill the circle"],
                default="Fit the whole picture",
                help="Filling the circle draws the picture larger but cuts off its corners.",
            )

            pdf_config = CircleSheetConfig(
                finished_diameter_mm=float(finished),
                cut_diameter_mm=float(cut),
                safe_diameter_mm=float(safe),
                margin_mm=float(sheet_margin),
                gap_mm=float(gap),
                copies=int(copies),
                caption=circle_caption,
                caption_font_size_pt=float(circle_caption_size),
                show_cut_guide=show_cut,
                show_finished_guide=show_finished,
                show_safe_guide=show_safe,
                fit_mode="fill" if fit_choice == "Fill the circle" else "inscribe",
            )
            active_calibration = (
                calibration_profile if apply_calibration else CalibrationProfile()
            )
            try:
                plan = compute_circle_sheet_plan(pdf_config, active_calibration)
                st.markdown(
                    f'<div class="geometry-box"><strong>{plan.capacity}</strong> circles fit on the sheet '
                    f"({plan.columns} columns x {plan.rows} rows). "
                    f"This export will contain <strong>{len(plan.placements)}</strong>.</div>",
                    unsafe_allow_html=True,
                )
                summary = (
                    f"A4 circle sheet: finished {finished:g} mm; cut {cut:g} mm; "
                    f"safe {safe:g} mm; {len(plan.placements)} copies"
                )

                # A sheet that holds nothing is reported as a zero-capacity plan
                # rather than raised as an error, so it needs explaining here.
                if not plan.placements:
                    suggested = largest_margin_that_fits(pdf_config, active_calibration)
                    if suggested is None:
                        _show_guidance("badge_too_large")
                    else:
                        _show_guidance("no_circles_fit", suggested_margin_mm=suggested)
                        _offer_margin_fix(suggested)
                    summary = "No badges fit this sheet"

                badge_col, legend_col = st.columns([1, 1])
                with badge_col:
                    try:
                        st.image(
                            _cached_badge_preview(
                                processed,
                                json.dumps(asdict(pdf_config), sort_keys=True),
                                json.dumps(
                                    active_calibration.to_dict(), sort_keys=True
                                ),
                            ),
                            caption="One badge, actual proportions",
                            width="stretch",
                        )
                    except (ValueError, RuntimeError) as exc:
                        st.info(str(exc))
                with legend_col:
                    with st.container(border=True):
                        st.markdown("**Solid line** — where the paper is cut.")
                        st.markdown("**Dashed line** — the visible face once pressed.")
                        st.markdown(
                            "**Dotted line** — keep faces, eyes and text inside this."
                        )
                        if pdf_config.fit_mode == "inscribe":
                            st.caption(
                                "The whole picture is fitted inside the dotted circle, "
                                "so nothing is lost when the badge is made."
                            )
                        else:
                            st.caption(
                                "The picture fills the circle, so its four corners are "
                                "cut away. Switch to Fit the whole picture to keep them."
                            )
            except ValueError as exc:
                if "diameter" in str(exc).lower():
                    _show_guidance("invalid_circle_geometry", detail=str(exc))
                else:
                    suggested = largest_margin_that_fits(pdf_config, active_calibration)
                    if suggested is None:
                        _show_guidance("badge_too_large", detail=str(exc))
                    else:
                        _show_guidance(
                            "no_circles_fit",
                            detail=str(exc),
                            suggested_margin_mm=suggested,
                        )
                        _offer_margin_fix(suggested)
                summary = "Invalid circle layout"
            pdf_kind = "circle"
            filename = (
                f"{_slug(st.session_state.current_title)}-{finished:g}mm-circles.pdf"
            )

        else:
            custom_1, custom_2, custom_3 = st.columns(3)
            with custom_1:
                custom_w = st.number_input(
                    "PDF page width (mm)", 20.0, 500.0, 100.0, 0.1
                )
            with custom_2:
                custom_h = st.number_input(
                    "PDF page height (mm)", 20.0, 500.0, 100.0, 0.1
                )
            with custom_3:
                custom_margin = st.number_input("Margin (mm)", 0.0, 80.0, 5.0, 0.5)
            custom_caption = st.text_input("Caption (optional)", value="")
            custom_caption_size = st.number_input(
                "Caption size (pt)", 5.0, 30.0, 11.0, 0.5
            )
            pdf_config = CustomPageConfig(
                page_width_mm=float(custom_w),
                page_height_mm=float(custom_h),
                margin_mm=float(custom_margin),
                caption=custom_caption,
                caption_font_size_pt=float(custom_caption_size),
                caption_area_mm=16.0,
            )
            pdf_kind = "custom"
            summary = f"Custom PDF page: {custom_w:g} x {custom_h:g} mm"
            filename = f"{_slug(st.session_state.current_title)}-{custom_w:g}x{custom_h:g}mm.pdf"

        if pdf_config is not None and pdf_kind:
            current_pdf_signature = _build_signature(
                processed, pdf_kind, pdf_config, active_calibration
            )

        if st.button("Build print-ready PDF", type="primary", width="stretch"):
            try:
                if pdf_kind == "full":
                    pdf_bytes = create_full_page_pdf(processed, pdf_config)
                elif pdf_kind == "circle":
                    pdf_bytes, actual_count = create_circle_sheet_pdf(
                        processed, pdf_config, active_calibration
                    )
                    summary += f"; exported {actual_count}"
                elif pdf_kind == "custom":
                    pdf_bytes = create_custom_page_pdf(processed, pdf_config)
                else:
                    raise ValueError("Choose an output format.")
                st.session_state.pdf_bytes = pdf_bytes
                st.session_state.pdf_filename = filename
                st.session_state.pdf_summary = summary
                st.session_state.pdf_signature = current_pdf_signature
            except ValueError as exc:
                _show_guidance("pdf_failed", detail=str(exc))

        if (
            st.session_state.pdf_bytes
            and st.session_state.pdf_signature == current_pdf_signature
        ):
            st.subheader("Print preview")
            try:
                st.image(
                    _cached_preview(st.session_state.pdf_bytes),
                    width="stretch",
                )
            except RuntimeError as exc:
                st.info(str(exc))
            st.markdown(
                f'<div class="geometry-box"><strong>Geometry:</strong> '
                f"{st.session_state.pdf_summary}</div>",
                unsafe_allow_html=True,
            )
            _render_export_row(
                st.session_state.pdf_bytes,
                file_name=st.session_state.pdf_filename,
                key="studio",
                label="Print this layout",
            )
            _render_print_help(
                st.session_state.pdf_bytes,
                file_name=st.session_state.pdf_filename,
                key="studio",
            )
        elif st.session_state.pdf_bytes:
            st.warning(
                "The artwork or layout settings have changed since this PDF was built. Build it again before printing."
            )

    else:
        st.info("Generate, upload or choose a demo picture to begin.")

with favourites_tab:
    st.header("Favourites")
    st.caption(f"The doodles you have kept, on this computer, in {data_root()}.")
    _render_doodle_grid(favourites_only=True, key_prefix="studio_favourites")

with calibration_tab:
    st.header("Print scale")
    st.write(
        "PDF geometry is exact, but printer software may rescale it. This page measures that final physical distortion."
    )

    calibration_bytes = _calibration_pdf()
    preview_col, action_col = st.columns([2, 1])
    with preview_col:
        st.image(_cached_preview(calibration_bytes, dpi=95), width="stretch")
    with action_col:
        if st.button(
            "Print the calibration page",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_calibration",
        ):
            _send_to_printer(calibration_bytes)
        st.markdown(
            "1. Print at **Actual size / 100%**.\n\n"
            "2. Measure both 100 mm lines.\n\n"
            "3. Enter the measured lengths below."
        )
        _render_print_help(
            calibration_bytes,
            file_name="doodle-printer-calibration.pdf",
            key="calibration",
            scale_note=False,
        )

    measure_1, measure_2 = st.columns(2)
    with measure_1:
        measured_x = st.number_input(
            "Measured horizontal line (mm)", 50.0, 150.0, 100.0, 0.1
        )
        offset_x = st.number_input(
            "Optional horizontal offset (mm)",
            -20.0,
            20.0,
            calibration_profile.x_offset_mm,
            0.1,
        )
    with measure_2:
        measured_y = st.number_input(
            "Measured vertical line (mm)", 50.0, 150.0, 100.0, 0.1
        )
        offset_y = st.number_input(
            "Optional vertical offset (mm)",
            -20.0,
            20.0,
            calibration_profile.y_offset_mm,
            0.1,
        )

    proposed = profile_from_measurements(
        float(measured_x),
        float(measured_y),
        x_offset_mm=float(offset_x),
        y_offset_mm=float(offset_y),
    )
    result_1, result_2 = st.columns(2)
    result_1.metric(
        "Proposed horizontal compensation", f"{proposed.x_scale * 100:.3f}%"
    )
    result_2.metric("Proposed vertical compensation", f"{proposed.y_scale * 100:.3f}%")

    save_cal_col, reset_cal_col = st.columns(2)
    with save_cal_col:
        if st.button("Save calibration profile", type="primary", width="stretch"):
            updated = load_settings()
            updated["calibration"] = proposed.to_dict()
            save_settings(updated)
            st.rerun()
    with reset_cal_col:
        if st.button("Reset to 100%", width="stretch"):
            updated = load_settings()
            updated["calibration"] = CalibrationProfile().to_dict()
            save_settings(updated)
            st.rerun()

    st.caption(
        "Calibration is optional and is only applied when you tick Apply saved calibration on a circle sheet. "
        "Always test one sheet before a large batch."
    )

with guide_tab:
    st.header("How Doodle works")
    st.markdown(
        """
        **The AI controls the drawing; normal code controls the print geometry.** This distinction is what makes the output reusable.

        1. Generate an original picture, upload one, or use a built-in test drawing.
        2. Convert it to strict black and white, crop excess space and adjust line weight.
        3. Export it as an A4 page, an A4 sheet of exact circles, or a custom-size PDF page.
        4. Print at Actual size / 100%.

        For badges, keep three dimensions separate:

        - **Finished face:** the visible badge diameter, such as 58 mm.
        - **Paper cut:** the disc required by your badge press. It may be larger than the finished face because paper wraps around the shell.
        - **Safe artwork area:** the central zone in which eyes, faces and text must remain.

        The generated illustration itself is probabilistic. Reusing the same words may produce a different drawing. The PDF page size, circle diameters, margins and spacing are deterministic.
        """
    )
    st.markdown(
        "**Privacy and files**\n\n"
        "Doodle sends the written idea to the drawing service you have "
        "connected. When you add a character, their name, the photograph, "
        "and the two descriptions beside it — what makes them recognisable, "
        "and how they really look — are all sent so it can draw a "
        "caricature portrait; every later picture starring that character, "
        "and every badge composed from one, sends that name and those "
        "descriptions again together with the portrait Doodle drew, which "
        "from then on is the likeness the drawing is matched to rather than "
        "the photograph. A dropped connection can make the same request send "
        "again before it succeeds, photograph included — ordinary here, and "
        "nothing beyond that one request goes anywhere new. Both the "
        "photograph and the portrait stay on this computer, in the local "
        "data folder, along with your doodle history.\n\n"
        "A picture you drag onto the page is sent too. It goes once so the "
        "service can describe what is in it, and then again with each "
        "drawing in the batch — four pictures means four sends — because "
        "that picture is the likeness the drawing is made from. It stays "
        "attached until you press New doodle, which is longer than it is "
        "shown in the bar: pressing Draw this idea again on a finished "
        "picture sends it once more. Once it becomes the doodle on screen it "
        "is written to this computer automatically, the same as anything "
        "else you draw.\n\n"
        "Removing a character deletes their photograph from this computer, "
        "which is the only copy Doodle has; it cannot recall anything a "
        "drawing service has already been sent. What each service does with "
        "what it receives is set out in its own terms, not here."
    )
