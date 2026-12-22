"""Making a change to a picture, and stepping between its versions."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators, history
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.prompts import build_refinement_prompt
from colouring_factory.storage import load_settings, quick_drawing_options
from interface.artwork import (
    is_shaded,
    is_traced,
    prepare_outputs,
    prepare_pair_outputs,
    set_current_artwork,
    style_for_change,
    with_tracing,
)
from interface.cast import cast_likenesses, recorded_cast
from interface.problems import show_guidance
from interface.services import (
    CAST_SCENE_QUALITY,
    DEFAULT_QUALITY,
    model_for,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight
from interface.tracing import traced_size


def render_refine_controls(*, key_prefix: str) -> None:
    """The box for asking for a change, and every version drawn so far."""

    if not st.session_state.doodle_versions:
        return
    _render_versions(key_prefix)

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
        show_guidance("missing_prompt")
        return
    if not service_in_use().key:
        show_guidance("missing_key")
        return
    busy_key = f"busy_refine_{key_prefix}"
    if drawing_already_in_flight(busy_key):
        # A queued replay of a click already being handled.
        return
    try:
        with mark_in_flight(busy_key), st.spinner("Making that change…"):
            artwork = _draw_change(instruction)
    except GeneratorError as exc:
        # Nothing drawn so far is touched, so this costs nothing but the call.
        show_guidance(exc.code, detail=str(exc))
        return
    except ValueError as exc:
        show_guidance("missing_prompt", detail=str(exc))
        return
    _add_version(artwork, instruction)
    st.rerun()


def _render_versions(key_prefix: str) -> None:
    chain = st.session_state.doodle_versions
    if len(chain) < 2:
        return
    st.caption(f"{len(chain)} versions drawn in this chain")
    strip = st.columns(min(len(chain), 6))
    for index, version in enumerate(chain):
        with strip[index % len(strip)]:
            st.image(version.artwork.image_bytes, width="stretch")
            label = version.instruction or "Original"
            if index == st.session_state.current_version:
                st.caption(f"**{label}** — showing")
                continue
            st.caption(label)
            if st.button(
                "Go back to this",
                key=f"{key_prefix}_pick_{index}",
                width="stretch",
                icon=":material/history:",
            ):
                st.session_state.current_version = index
                _show(
                    version.artwork,
                    with_tracing(
                        st.session_state.current_metadata,
                        traced=bool(version.artwork.metadata.get("traced")),
                    ),
                )
                st.rerun()


def _show(artwork: GeneratedArtwork, metadata: dict) -> None:
    """Put a version on screen, with everything that is made from it."""

    set_current_artwork(
        artwork.image_bytes, title=st.session_state.current_title, metadata=metadata
    )
    prepare_outputs()
    # The grown-up sheet beside it is unchanged, and belongs in this version's
    # History entry too.
    prepare_pair_outputs()


def _draw_change(instruction: str) -> GeneratedArtwork:
    service = service_in_use()
    settings = load_settings()
    options = quick_drawing_options(settings)
    base = st.session_state.doodle_versions[st.session_state.current_version]
    # Whoever is in it goes along too. The page is redrawn whole, and from the
    # page alone each change took their faces a little further away.
    room = max(service.spec.max_reference_images - 1, 0)
    cast = recorded_cast()[:room]
    likenesses = cast_likenesses(cast, limit=room)
    shaded = is_shaded(st.session_state.current_metadata)
    artwork = generators.refine_with_provider(
        provider_id=service.id,
        api_key=service.key,
        image_bytes=base.artwork.image_bytes,
        reference_images=likenesses.pictures,
        prompt=build_refinement_prompt(
            instruction,
            # Both passed, because left out they are a toddler's: a grown-up
            # mandala asked for a party hat came back with thick outlines.
            style_name=style_for_change(str(options["style"])),
            age_profile=str(options["age_profile"]),
            cast=[member.name for member in cast],
        ),
        model=model_for(service.id, service.spec, settings),
        size=(
            traced_size(service.spec)
            if likenesses.people
            else service.spec.portrait_size
        ),
        quality=CAST_SCENE_QUALITY if cast or shaded else DEFAULT_QUALITY,
    )
    # Kept with the version, for going back to it later.
    artwork.metadata["traced"] = is_traced(st.session_state.current_metadata) or (
        bool(likenesses.people) and not shaded
    )
    return artwork


def _add_version(artwork: GeneratedArtwork, instruction: str) -> None:
    st.session_state.doodle_versions = history.append(
        st.session_state.doodle_versions,
        artwork,
        instruction,
        parent=st.session_state.current_version,
    )
    st.session_state.current_version = len(st.session_state.doodle_versions) - 1
    _show(
        artwork,
        with_tracing(
            {**st.session_state.current_metadata, "instruction": instruction},
            traced=artwork.metadata["traced"],
        ),
    )
