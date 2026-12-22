"""The finished doodle as a 58 mm badge."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators, variations
from colouring_factory.badge_preview import render_badge_preview
from colouring_factory.generators import GeneratorError
from colouring_factory.models import CalibrationProfile, CircleSheetConfig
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
from interface.printing import render_print_help, send_to_printer
from interface.problems import show_guidance
from interface.services import (
    CAST_SCENE_QUALITY,
    DEFAULT_QUALITY,
    model_for,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight
from interface.tracing import pencil_draft, trace_page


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
    key = colour_key(processed)
    preview = cache.get(key)
    if preview is None:
        preview = cached_badge_preview(processed, BADGE_58MM, calibration)
        cache[key] = preview

    provider_id, spec, api_key = service_in_use()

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
        ) and not drawing_already_in_flight("busy_badge"):
            idea = (
                str(
                    st.session_state.get("current_metadata", {}).get("concept")
                    or st.session_state.get("current_title", "")
                ).strip()
                or "Doodle"
            )
            settings = load_settings()
            options = quick_drawing_options(settings)
            model = model_for(provider_id, spec, settings)
            style = style_for_change(str(options["style"]))
            # The cast this doodle was actually drawn with, not whoever is
            # ticked right now: ticking someone after the fact must not put
            # them into a picture — a sample, or an ordinary idea drawn
            # with no cast — that never had them.
            chosen = recorded_cast()
            quality = (
                CAST_SCENE_QUALITY
                if chosen or STYLE_PRESETS[style].shaded
                else str(settings.get("openai_quality", DEFAULT_QUALITY))
            )

            try:
                with mark_in_flight("busy_badge"):
                    with st.spinner("Composing it for a badge…"):
                        # A circle is a new composition, so the scene is worked
                        # out again for it.
                        (staging,) = variations.stage_scenes(
                            [idea],
                            [member.name for member in chosen],
                            looks=[member.appearance for member in chosen],
                            target="Round badge",
                            style_note=STYLE_PRESETS[style].instruction,
                            provider_id=provider_id,
                            api_key=api_key,
                        )
                        if chosen:
                            # The same pictures the scene was drawn from,
                            # so a badge of your daughter is the same girl as
                            # the page it was cut from.
                            likenesses = cast_likenesses(
                                chosen, limit=spec.max_reference_images
                            )
                            request = dict(
                                provider_id=provider_id,
                                api_key=api_key,
                                prompt=build_character_scene_prompt(
                                    idea,
                                    [member.introduction for member in chosen],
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
                                artwork = trace_page(
                                    pencil_draft(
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
                                artwork = generators.refine_with_provider(**request)
                        else:
                            artworks = generators.generate_with_provider(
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
                show_guidance(exc.code, detail=str(exc))
            else:
                artwork.metadata["style"] = style
                artwork.metadata["layout"] = staging.layout
                artwork.metadata["faces"] = staging.faces
                st.session_state.candidates = []
                adopt_artwork(
                    artwork,
                    idea,
                    characters=[member.id for member in chosen],
                )
                prepare_outputs()
                st.rerun()

        # The strip previewed a badge and, above, can charge a generation to
        # compose one, so it has to be able to produce an actual badge too:
        # the same circle-sheet layout Doodle Studio's "A4 circle sheet"
        # export uses, at the 58 mm size this strip already advertises.
        sheet_pdf = _cached_badge_sheet_pdf(processed, BADGE_58MM, calibration)
        st.caption("An A4 sheet of these badges, ready to cut out.")
        if st.button(
            "Print your badges",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_badges",
        ):
            send_to_printer(sheet_pdf)
        render_print_help(
            sheet_pdf,
            file_name=f"{slug(st.session_state.current_title)}-58mm-badges.pdf",
            key="badges",
            scale_note=False,
        )
