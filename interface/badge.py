"""The finished doodle as a 58 mm badge."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators, variations
from colouring_factory.badge_preview import render_badge_preview
from colouring_factory.characters import CastMember
from colouring_factory.generators import GeneratorError
from colouring_factory.models import (
    CalibrationProfile,
    CircleSheetConfig,
    GeneratedArtwork,
)
from colouring_factory.pdf_export import create_circle_sheet_pdf
from colouring_factory.prompts import (
    STYLE_PRESETS,
    build_character_scene_prompt,
    build_colouring_prompt,
)
from colouring_factory.storage import load_settings, quick_drawing_options
from interface.artwork import adopt_artwork, prepare_outputs, slug, style_for_change
from interface.cast import cast_likenesses, recorded_cast
from interface.colours import colour_key
from interface.print_scale import saved_calibration
from interface.printing import render_print_help, send_to_printer
from interface.problems import show_guidance
from interface.services import (
    CAST_SCENE_QUALITY,
    DEFAULT_QUALITY,
    model_for,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight
from interface.tracing import draw_from_pictures


@st.cache_data(show_spinner=False, max_entries=32)
def cached_badge_preview(
    image_bytes: bytes, config: CircleSheetConfig, calibration: CalibrationProfile
) -> bytes:
    return render_badge_preview(image_bytes, config, calibration)


@st.cache_data(show_spinner=False, max_entries=32)
def _cached_badge_sheet_pdf(
    image_bytes: bytes, config: CircleSheetConfig, calibration: CalibrationProfile
) -> bytes:
    """The actual A4 sheet of badges the strip's preview only shows a hint of.

    Built through the same create_circle_sheet_pdf every other circle-sheet
    export uses, so a printed sheet cannot drift from what Doodle Studio's own
    "A4 circle sheet" layout would produce from the identical config.
    """

    pdf_bytes, _count = create_circle_sheet_pdf(image_bytes, config, calibration)
    return pdf_bytes


BADGE_58MM = CircleSheetConfig(
    finished_diameter_mm=58.0, cut_diameter_mm=58.0, safe_diameter_mm=50.0
)


# TARGET_RULES["Round badge"] already asks for a square, corners-empty
# composition, but naming the crop explicitly is what actually keeps a model
# from filling the corners anyway — the same lesson BADGE_CORNERS_RULE
# records for the caricature prompt.
_BADGE_REDRAW_EXTRA_INSTRUCTIONS = (
    "This picture will be cut into a circle to make a badge, so keep the "
    "four corners empty and fill the frame with one clear subject."
)


def render_badge_strip() -> None:
    """Every finished doodle, already fitted to a 58 mm badge for free.

    Keyed by the picture actually on screen, so whatever a redraw, a change or
    a swapped alternative leaves there is what the badge shows.
    """

    processed = st.session_state.quick_processed
    if not processed:
        return
    calibration = saved_calibration()
    previews = st.session_state.badge_previews
    key = colour_key(processed)
    if key not in previews:
        previews[key] = cached_badge_preview(processed, BADGE_58MM, calibration)

    # Collapsed by default. The preview is a full-width circle, and left open
    # it was the tallest thing on the result screen for a parent who only
    # wanted the A4 sheet.
    with st.expander("Your badge"):
        st.image(previews[key], width="stretch")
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
            disabled=not service_in_use().key,
        ) and not drawing_already_in_flight("busy_badge"):
            _redraw_for_badge()

        sheet = _cached_badge_sheet_pdf(processed, BADGE_58MM, calibration)
        st.caption("An A4 sheet of these badges, ready to cut out.")
        if st.button(
            "Print your badges",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_badges",
        ):
            send_to_printer(sheet)
        render_print_help(
            sheet,
            file_name=f"{slug(st.session_state.current_title)}-58mm-badges.pdf",
            key="badges",
            scale_note=False,
        )


def _redraw_for_badge() -> None:
    idea = str(
        st.session_state.current_metadata.get("concept")
        or st.session_state.current_title
    ).strip()
    idea = idea or "Doodle"
    # Whoever is in the picture, not whoever is ticked now.
    chosen = recorded_cast()
    try:
        with mark_in_flight("busy_badge"), st.spinner("Composing it for a badge…"):
            artwork = _draw_badge(idea, chosen)
    except GeneratorError as exc:
        show_guidance(exc.code, detail=str(exc))
        return
    st.session_state.candidates = []
    adopt_artwork(artwork, idea, characters=[member.id for member in chosen])
    prepare_outputs()
    st.rerun()


def _draw_badge(idea: str, chosen: list[CastMember]) -> GeneratedArtwork:
    service = service_in_use()
    settings = load_settings()
    options = quick_drawing_options(settings)
    level = str(options["age_profile"])
    style = style_for_change(str(options["style"]))
    shaded = STYLE_PRESETS[style].shaded
    # A circle is a new composition, so the scene is worked out again for it.
    (staging,) = variations.stage_scenes(
        [idea],
        [member.name for member in chosen],
        looks=[member.appearance for member in chosen],
        target="Round badge",
        style_note=STYLE_PRESETS[style].instruction,
        provider_id=service.id,
        api_key=service.key,
    )
    asked_for = {
        "age_profile": level,
        "style_name": style,
        "target": "Round badge",
        "extra_instructions": _BADGE_REDRAW_EXTRA_INSTRUCTIONS,
        "layout": staging.layout,
    }
    request = {
        "provider_id": service.id,
        "api_key": service.key,
        "model": model_for(service.id, service.spec, settings),
        "size": service.spec.square_size,
        "quality": (
            CAST_SCENE_QUALITY
            if chosen or shaded
            else str(settings.get("openai_quality", DEFAULT_QUALITY))
        ),
    }
    if chosen:
        # The same pictures the scene was drawn from, so a badge of your
        # daughter is the same girl as the page it was cut from.
        likenesses = cast_likenesses(chosen, limit=service.spec.max_reference_images)
        prompt = build_character_scene_prompt(
            idea,
            [member.introduction for member in chosen],
            faces=staging.faces,
            close_ups=likenesses.close_up_counts,
            sheets=likenesses.sheet_counts,
            **asked_for,
        )
        artwork = draw_from_pictures(
            {**request, "prompt": prompt, "reference_images": likenesses.pictures},
            () if shaded else likenesses.people,
            draft_key=("badge", idea, style, level, likenesses.pictures),
            level=level,
            style=style,
            target="Round badge",
        )
    else:
        (artwork, *_others) = generators.generate_with_provider(
            **request, prompts=[build_colouring_prompt(idea, **asked_for)]
        )
    artwork.metadata.update(style=style, layout=staging.layout, faces=staging.faces)
    return artwork
