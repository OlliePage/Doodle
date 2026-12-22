"""Deciding what a batch of pictures will be, before any is drawn."""

from __future__ import annotations

import hashlib
from dataclasses import replace

import streamlit as st

from colouring_factory import appearance, model_watch, variations
from colouring_factory.generators import GeneratorError
from colouring_factory.prompts import (
    STYLE_PRESETS,
    build_caricature_prompt,
    build_character_scene_prompt,
    build_colouring_prompt,
)
from colouring_factory.providers import get_provider
from colouring_factory.storage import (
    GROWN_UP_LEVEL,
    load_settings,
    quick_drawing_options,
)
from interface.cast import cast_for_drawing, cast_likenesses
from interface.dropped_picture import (
    DROPPED_PICTURE_IDEA,
    dropped_picture_idea,
    dropped_picture_scene,
    the_dropped_picture,
)
from interface.home_options import CARICATURE_STYLE
from interface.services import active_provider_id, service_in_use


def idea_being_drawn() -> str:
    idea = str(st.session_state.get("generation_idea", "")).strip()
    if not idea:
        raise GeneratorError(
            "Describe what Doodle should draw first.", code="missing_prompt"
        )
    return idea


def wants_grown_up_versions(options: dict) -> bool:
    """Whether each scene is to be drawn a second time at grown-up detail.

    That sheet is drawn from the children's one, so a provider that takes no
    reference pictures cannot make it, whatever the saved setting says.
    """

    spec = get_provider(active_provider_id())
    return bool(options["pair_grown_up"]) and spec.max_reference_images >= 1


def pictures_wanted() -> int:
    """How many pictures this batch will draw, before the plan exists.

    Known from the settings alone: the number of scenes, doubled when each
    gets a grown-up version as well. Used only to show
    a true "drawing 1 of N" on the very first render, before
    plan_drawing has resolved the actual list of jobs.
    """

    options = quick_drawing_options(load_settings())
    return int(options["alternatives"]) * (2 if wants_grown_up_versions(options) else 1)


def clear_plan() -> None:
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


def seed_for(*asked_for: str) -> int:
    """The same request drawn again gives the same number, until it is asked
    for afresh and generation_nonce moves on."""

    nonce = st.session_state.generation_nonce
    text = "|".join([*asked_for, str(nonce)])
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def plan_drawing(idea: str) -> None:
    """One-time setup for a batch: which pictures to draw, and their prompts.

    Everything here used to happen inside one call that then drew the whole
    batch in the same breath. Splitting the plan out means each picture can
    be drawn on its own script run — see draw_next_picture — with the
    page coming back to life, stop button and all, between each one.
    """

    provider_id, spec, api_key = service_in_use()
    if not api_key:
        raise GeneratorError(
            f"Connect {spec.label} before generating artwork.",
            provider=spec.label,
            code="missing_key",
        )

    settings = load_settings()
    options = quick_drawing_options(settings)
    pairing = wants_grown_up_versions(options)
    wanted = int(options["alternatives"])

    # The last chance to find out what a dropped picture shows. A parent who
    # drops one before connecting anything is sent from the homepage to the
    # connection screen and then straight here, never passing a drop well
    # again, so without this their drawing is planned from the placeholder
    # phrase and the alternatives are pulled apart along axes derived from
    # words nobody wrote.
    if the_dropped_picture() and not st.session_state.get("dropped_picture_described"):
        try:
            st.session_state.dropped_picture_appearance = (
                appearance.describe_appearance(
                    the_dropped_picture(), provider_id=provider_id, api_key=api_key
                )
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
            idea = dropped_picture_idea()
            st.session_state.generation_idea = idea

    chosen = cast_for_drawing()
    dropped = the_dropped_picture()
    # Whoever plans the scenes cannot see a dropped picture, so they are told
    # what is in it. With no words typed the idea is already that description.
    wordless = bool(dropped) and idea == dropped_picture_idea()
    shown = str(st.session_state.get("dropped_picture_appearance", "")).strip()
    in_picture = (
        f"what is in the reader's own picture ({shown})"
        if dropped and shown and not wordless
        else ""
    )

    # One alternative needs no brief: it exists to pull several drawings of one
    # idea apart from each other.
    briefs = [""]
    if wanted > 1:
        briefs = list(
            variations.build_variation_briefs(
                idea,
                wanted,
                provider_id=provider_id,
                api_key=api_key,
                cast=[
                    *(f"{member.name} (a {member.kind})" for member in chosen),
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
        likenesses = cast_likenesses(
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
            for staging in variations.stage_scenes(
                [
                    f"{brief or idea}"
                    + (f" (It is about {in_picture})" if in_picture else "")
                    for brief in briefs
                ],
                [member.name for member in chosen],
                looks=[member.appearance for member in chosen],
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
                dropped_picture_scene(idea) if dropped else idea,
                [member.introduction for member in chosen],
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
        stagings = variations.stage_scenes(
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
    st.session_state.generation_chosen_ids = [member.id for member in chosen]
    st.session_state.generation_pairing = pairing
    st.session_state.generation_random_seed_base = seed_for(idea)
