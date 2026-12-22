"""Making a change to a picture, and stepping between its versions."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators, history
from colouring_factory.generators import GeneratorError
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
    """The refine box and the version strip beneath a picture."""

    chain = st.session_state.get("doodle_versions", ())
    if not chain:
        return

    provider_id, spec, api_key = service_in_use()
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
                        set_current_artwork(
                            version.artwork.image_bytes,
                            title=st.session_state.current_title,
                            metadata=with_tracing(
                                st.session_state.current_metadata,
                                traced=bool(version.artwork.metadata.get("traced")),
                            ),
                        )
                        # set_current_artwork only sets current_raw: without
                        # rebuilding quick_processed/quick_pdf here too, the
                        # result screen kept showing the version just left.
                        prepare_outputs()
                        prepare_pair_outputs()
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
        show_guidance("missing_prompt")
        return
    if not api_key:
        show_guidance("missing_key")
        return
    refine_busy_key = f"busy_refine_{key_prefix}"
    if drawing_already_in_flight(refine_busy_key):
        # A queued replay of a click already being handled.
        return

    base = chain[current]
    settings = load_settings()
    model = model_for(provider_id, spec, settings)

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
        cast = recorded_cast()[: max(spec.max_reference_images - 1, 0)]
        likenesses = cast_likenesses(cast, limit=spec.max_reference_images - 1)
        prompt = build_refinement_prompt(
            instruction,
            style_name=style_for_change(str(refine_options["style"])),
            age_profile=str(refine_options["age_profile"]),
            cast=[member.name for member in cast],
        )
        with mark_in_flight(refine_busy_key):
            with st.spinner("Making that change…"):
                artwork = generators.refine_with_provider(
                    provider_id=provider_id,
                    api_key=api_key,
                    image_bytes=base.artwork.image_bytes,
                    reference_images=likenesses.pictures,
                    prompt=prompt,
                    model=model,
                    size=(
                        traced_size(spec) if likenesses.people else spec.portrait_size
                    ),
                    quality=(
                        CAST_SCENE_QUALITY
                        if cast or is_shaded(st.session_state.current_metadata)
                        else DEFAULT_QUALITY
                    ),
                )
    except GeneratorError as exc:
        # The chain is untouched, so a failed change costs nothing but the call.
        show_guidance(exc.code, detail=str(exc))
        return
    except ValueError as exc:
        show_guidance("missing_prompt", detail=str(exc))
        return

    st.session_state.doodle_versions = history.append(
        chain, artwork, instruction, parent=current
    )
    st.session_state.current_version = len(st.session_state.doodle_versions) - 1
    metadata = {**st.session_state.current_metadata, "instruction": instruction}
    traced = is_traced(metadata) or (
        bool(likenesses.people) and not is_shaded(metadata)
    )
    metadata = with_tracing(metadata, traced=traced)
    # Kept with the version too, for going back to it later.
    artwork.metadata["traced"] = traced
    set_current_artwork(
        artwork.image_bytes, title=st.session_state.current_title, metadata=metadata
    )
    # set_current_artwork only sets current_raw: without rebuilding
    # quick_processed/quick_pdf here too, the result screen kept showing the
    # picture from before the change, so pressing "Change it" appeared to do
    # nothing at all.
    prepare_outputs()
    # A change redraws the children's sheet only; the grown-up sheet beside
    # it is unchanged and belongs in the new version's History entry too.
    prepare_pair_outputs()
    st.rerun()
