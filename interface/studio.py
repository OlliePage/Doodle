"""Doodle Studio: exact sizes, print scale and the finer controls."""

from __future__ import annotations

from typing import NamedTuple

import streamlit as st

from colouring_factory import generators, variations
from colouring_factory.browser_drop import DROP_EXTENSIONS
from colouring_factory.credentials import mask_key
from colouring_factory.demo import list_demo_artwork
from colouring_factory.generators import GeneratorError
from colouring_factory.image_processing import analyse_line_art
from colouring_factory.models import ProcessingOptions
from colouring_factory.photos import MAX_ARTWORK_EDGE_PX, prepare_photo
from colouring_factory.prompts import STYLE_PRESETS, build_colouring_prompt
from colouring_factory.providers import PROVIDERS, ProviderSpec, provider_id_from_label
from colouring_factory.storage import (
    QUICK_AGE_CHOICES,
    change_settings,
    data_root,
    load_settings,
    set_favourite,
    update_doodle,
)
from interface.artwork import (
    adopt_artwork,
    cached_process,
    clean_picture,
    current_doodle_id,
    is_shaded,
    is_traced,
    set_current_artwork,
    slug,
)
from interface.doodle_grid import render_doodle_grid
from interface.models_menu import render_model_manager
from interface.planning import seed_for
from interface.print_scale import render_calibration_summary, render_print_scale
from interface.problems import (
    forget_shown_problems,
    render_new_problems,
    render_problem_record,
    show_guidance,
)
from interface.refine import render_refine_controls
from interface.services import (
    DEFAULT_QUALITY,
    Service,
    active_provider_id,
    model_for,
    models_for,
    open_connect_screen,
    provider_key,
    service_in_use,
    set_active_provider,
)
from interface.session import drawing_already_in_flight, mark_in_flight
from interface.studio_layouts import render_layout_step
from interface.top_bar import render_top_bar

# Failures that another key, or topping up the account, would put right.
_CONNECTION_CODES = frozenset(
    {"missing_key", "authentication", "permission", "billing", "verification"}
)


class _Drawing(NamedTuple):
    """What the sidebar is set to."""

    service: Service
    model: str
    quality: str


def render_studio() -> None:
    render_top_bar(where="studio")
    st.markdown(
        '<div class="studio-subtitle">Turn an idea into a print-ready colouring page.</div>',
        unsafe_allow_html=True,
    )
    with st.sidebar:
        drawing = _render_sidebar()

    create_tab, favourites_tab, calibration_tab, guide_tab = st.tabs(
        ["Create", "Favourites", "Print scale", "About"]
    )
    with create_tab:
        _render_create(drawing)
    with favourites_tab:
        st.header("Favourites")
        st.caption(f"The doodles you have kept, on this computer, in {data_root()}.")
        render_doodle_grid(favourites_only=True, key_prefix="studio_favourites")
    with calibration_tab:
        render_print_scale()
    with guide_tab:
        _render_guide()


def _render_sidebar() -> _Drawing:
    """Which service draws, and how. Returns what was chosen."""

    st.markdown("### Settings")
    in_use = active_provider_id()
    chosen = provider_id_from_label(
        st.selectbox(
            "Image provider",
            [spec.label for spec in PROVIDERS.values()],
            index=list(PROVIDERS).index(in_use),
        )
    )
    if chosen != in_use:
        set_active_provider(chosen)

    service = service_in_use()
    provider_id, spec, api_key = service
    if api_key:
        st.success(f"Connected · {mask_key(api_key)}")
        st.caption(f"Source: {provider_key(provider_id)[1]}")
    else:
        st.warning(f"{spec.label} is not connected.")
    if st.button(
        "Change connection" if api_key else f"Connect {spec.label}",
        type="secondary" if api_key else "primary",
        width="stretch",
        key="studio_connect_provider",
    ):
        open_connect_screen("studio", show=provider_id, replace=bool(api_key))
        st.rerun()

    model, quality = _render_model_and_quality(provider_id, spec)
    render_model_manager(provider_id, spec, api_key, model)
    render_problem_record(provider_id, spec)
    st.caption("Demo and upload modes work without a provider connection.")

    st.divider()
    render_calibration_summary()

    st.divider()
    st.caption(f"Local data: {data_root()}")
    return _Drawing(service, model, quality)


def _render_model_and_quality(provider_id: str, spec: ProviderSpec) -> tuple[str, str]:
    settings = load_settings()
    models = models_for(provider_id, spec, settings)
    model = st.selectbox(
        "Image model",
        models,
        index=models.index(model_for(provider_id, spec, settings)),
    )
    chosen = {f"{provider_id}_model": model}
    quality = DEFAULT_QUALITY
    # Only OpenAI has a quality to choose.
    if provider_id == "openai":
        levels = ["low", "medium", "high"]
        saved = settings.get("openai_quality")
        quality = st.select_slider(
            "Generation quality",
            options=levels,
            value=saved if saved in levels else DEFAULT_QUALITY,
        )
        chosen["openai_quality"] = quality
    if any(settings.get(key) != value for key, value in chosen.items()):
        change_settings(chosen)
    return model, quality


def _render_create(drawing: _Drawing) -> None:
    st.markdown(
        '<div class="step-label">Step 1 · Choose the artwork source</div>',
        unsafe_allow_html=True,
    )
    source = st.radio(
        "Artwork source",
        ["Generate with AI", "Upload artwork", "Use demo artwork"],
        horizontal=True,
        label_visibility="collapsed",
    )
    if source == "Generate with AI":
        _render_generate(drawing)
    elif source == "Upload artwork":
        _render_upload()
    else:
        _render_demo()

    if st.session_state.current_raw:
        render_layout_step(_render_clean_up())
    else:
        st.info("Generate, upload or choose a demo picture to begin.")


def _render_generate(drawing: _Drawing) -> None:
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
        elif not drawing.service.key:
            st.session_state.generation_idea = idea.strip()
            open_connect_screen("studio", show=drawing.service.id)
            st.rerun()
        # A queued replay of a click already being handled spends nothing.
        elif not drawing_already_in_flight("busy_studio_generate"):
            try:
                with mark_in_flight("busy_studio_generate"):
                    _draw(
                        drawing,
                        idea,
                        count=int(variants),
                        age_profile=age_profile,
                        style=style_name,
                        target=target,
                        extra=extra,
                    )
            except GeneratorError as exc:
                if exc.code in _CONNECTION_CODES:
                    open_connect_screen(
                        "studio",
                        show=drawing.service.id,
                        replace=exc.code in {"authentication", "permission"},
                        error=exc,
                    )
                    st.rerun()
                show_guidance(exc.code, detail=str(exc))
            except ValueError as exc:
                show_guidance("missing_prompt", detail=str(exc))
            else:
                st.success(
                    "Your doodles are ready. Choose one, then prepare it for print."
                )

    # Below the drawing code, so a fault shows on the run that caused it.
    render_new_problems()
    if st.session_state.candidates:
        _render_gallery()
    prompt = st.session_state.current_metadata.get("prompt")
    if prompt:
        with st.expander("Exact generation prompt"):
            st.code(prompt, language="text")


def _draw(
    drawing: _Drawing,
    idea: str,
    *,
    count: int,
    age_profile: str,
    style: str,
    target: str,
    extra: str,
) -> None:
    provider_id, spec, api_key = drawing.service
    forget_shown_problems()
    with st.spinner("Planning the alternatives…"):
        briefs = variations.build_variation_briefs(
            idea, count, provider_id=provider_id, api_key=api_key
        )
        stagings = variations.stage_scenes(
            [f"{brief} {extra.strip()}".strip() for brief in briefs],
            target=target,
            style_note=STYLE_PRESETS[style].instruction,
            provider_id=provider_id,
            api_key=api_key,
        )
    # Advanced before the seed is made from it. Recraft is the only provider
    # given a seed, and holding it fixed returned the identical set of pictures
    # every time the same idea was submitted twice.
    st.session_state.generation_nonce += 1
    with st.spinner(f"Drawing {count} doodle(s)..."):
        artworks = generators.generate_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompts=[
                build_colouring_prompt(
                    idea,
                    age_profile=age_profile,
                    style_name=style,
                    target=target,
                    extra_instructions=extra,
                    variation_brief=brief,
                    layout=staging.layout,
                )
                for brief, staging in zip(briefs, stagings, strict=True)
            ],
            model=drawing.model,
            size=spec.portrait_size if target == "A4 page" else spec.square_size,
            quality=drawing.quality,
            random_seed=seed_for(idea, style, target),
        )
    for artwork, brief, staging in zip(artworks, briefs, stagings, strict=False):
        artwork.metadata["brief"] = brief
        artwork.metadata["layout"] = staging.layout
        artwork.metadata["style"] = style
    st.session_state.candidates = artworks
    adopt_artwork(artworks[0], idea)


def _render_gallery() -> None:
    candidates = st.session_state.candidates
    st.subheader("Choose a doodle")
    gallery = st.columns(2)
    for index, candidate in enumerate(candidates):
        with gallery[index % 2]:
            st.image(candidate.image_bytes, width="stretch")
            if st.button("Use this doodle", key=f"candidate_{index}", width="stretch"):
                adopt_artwork(
                    candidate,
                    st.session_state.current_metadata.get(
                        "concept", "Generated colouring picture"
                    ),
                )
                st.rerun()
    if len(candidates) > 1:
        with st.expander("How the alternatives differ"):
            for index, candidate in enumerate(candidates, start=1):
                st.markdown(f"**Alternative {index}**")
                st.caption(candidate.metadata.get("brief", "—"))


def _render_upload() -> None:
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
            prepared = prepare_photo(uploaded.getvalue(), max_edge=MAX_ARTWORK_EDGE_PX)
        except ValueError as exc:
            st.error(str(exc))
        else:
            set_current_artwork(
                prepared,
                title=upload_title,
                metadata={"source": "Upload"},
            )
            st.rerun()


def _render_demo() -> None:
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
            set_current_artwork(
                demos[demo_name].read_bytes(),
                title=demo_name,
                metadata={"source": "Built-in demo", "demo": demo_name},
            )
            st.rerun()


def _render_clean_up() -> bytes:
    """Step 2: turn the picture into clean line art. Returns the clean one."""

    st.divider()
    st.markdown(
        '<div class="step-label">Step 2 · Prepare clean line art</div>',
        unsafe_allow_html=True,
    )
    st.subheader(st.session_state.current_title or "Selected artwork")

    shaded = is_shaded(st.session_state.current_metadata)
    if shaded or is_traced(st.session_state.current_metadata):
        st.caption(
            "A pencil drawing keeps its shading, so there is nothing to clean up."
            if shaded
            else "This was traced from a pencil drawing. Its faces hang on fine "
            "lines that cleaning would blot, so only the paper is whitened."
        )
        processed = clean_picture(
            st.session_state.current_raw, st.session_state.current_metadata
        )
    else:
        processed = cached_process(
            st.session_state.current_raw, _render_clean_up_controls()
        )

    image_left, image_right = st.columns(2)
    with image_left:
        st.caption("Original")
        st.image(st.session_state.current_raw, width="stretch")
    with image_right:
        st.caption("Print-cleaned")
        st.image(processed, width="stretch")

    render_refine_controls(key_prefix="studio")
    _render_ink(processed, shaded=shaded)
    _render_keep(processed)
    return processed


def _render_clean_up_controls() -> ProcessingOptions:
    controls_1, controls_2, controls_3 = st.columns(3)
    with controls_1:
        threshold = st.slider(
            "Black/white threshold",
            min_value=80,
            max_value=250,
            value=240,
            help="Higher values retain more faint grey marks as black.",
        )
        auto_invert = st.checkbox("Correct a dark background automatically", value=True)
    with controls_2:
        thicken_pixels = st.slider("Thicken lines", min_value=0, max_value=3, value=0)
        despeckle_label = st.selectbox("Remove tiny specks", ["Off", "Light", "Strong"])
        despeckle_size = {"Off": 0, "Light": 3, "Strong": 5}[despeckle_label]
    with controls_3:
        crop_whitespace = st.checkbox("Crop excess white space", value=True)
        padding_percent = st.slider("White padding after crop", 0.0, 20.0, 5.0, 0.5)
    return ProcessingOptions(
        threshold=threshold,
        auto_invert=auto_invert,
        crop_whitespace=crop_whitespace,
        padding_percent=padding_percent,
        despeckle_size=despeckle_size,
        thicken_pixels=thicken_pixels,
    )


def _render_ink(processed: bytes, *, shaded: bool) -> None:
    """How much of the page is black, and what to do about too much or little."""

    metrics = analyse_line_art(processed)
    metric_1, metric_2, metric_3 = st.columns(3)
    metric_1.metric("Processed width", f"{metrics['width_px']:,} px")
    metric_2.metric("Processed height", f"{metrics['height_px']:,} px")
    metric_3.metric("Black ink coverage", f"{metrics['ink_percent']:.2f}%")
    if shaded:
        # Plenty of dark is what shading is, and says nothing is wrong.
        pass
    elif metrics["ink_percent"] > 35:
        show_guidance(
            "too_much_ink",
            detail=(f"{metrics['ink_percent']:.1f}% of this picture is solid black."),
        )
    elif metrics["ink_percent"] < 0.4:
        show_guidance(
            "too_little_ink",
            detail=(
                f"Only {metrics['ink_percent']:.2f}% of this picture is black line work."
            ),
        )


def _render_keep(processed: bytes) -> None:
    png_col, save_col = st.columns([1, 1])
    with png_col:
        st.download_button(
            "Download cleaned PNG",
            data=processed,
            file_name=f"{slug(st.session_state.current_title)}-clean.png",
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
        if st.button("Add to favourites", width="stretch", icon=":material/favorite:"):
            studio_doodle_id = current_doodle_id()
            update_doodle(studio_doodle_id, title=save_title, processed_image=processed)
            set_favourite(studio_doodle_id, True)
            st.success("Added to your favourites.", icon=":material/check:")


def _render_guide() -> None:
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
