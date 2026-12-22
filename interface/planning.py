"""Deciding what a batch of pictures will be, before any is drawn."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import replace

import streamlit as st

from colouring_factory import appearance, model_watch, variations
from colouring_factory.characters import CastMember
from colouring_factory.generators import GeneratorError
from colouring_factory.prompts import (
    STYLE_PRESETS,
    build_caricature_prompt,
    build_character_scene_prompt,
    build_colouring_prompt,
)
from colouring_factory.providers import ProviderSpec, get_provider
from colouring_factory.storage import (
    GROWN_UP_LEVEL,
    load_settings,
    quick_drawing_options,
)
from interface.cast import Likenesses, cast_for_drawing, cast_likenesses
from interface.dropped_picture import (
    DROPPED_PICTURE_IDEA,
    dropped_picture_idea,
    dropped_picture_scene,
    the_dropped_picture,
)
from interface.home_styles import CARICATURE_STYLE
from interface.services import Service, active_provider_id, service_in_use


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

    _keep_plan([])
    st.session_state.generation_stop_requested = False


def _keep_plan(
    jobs: list[dict],
    *,
    references: tuple[bytes, ...] = (),
    people: tuple[tuple[str, bytes], ...] = (),
    chosen_ids: Iterable[str] = (),
    pairing: bool = False,
    seed: int = 0,
) -> None:
    """Hold what is to be drawn, with nothing of it drawn yet.

    One picture is drawn on each run of the script, so everything they need has
    to be here: `references` are the pictures sent with every request, and
    `people` the real people in it, whose pages are traced.
    """

    st.session_state.generation_jobs = jobs
    st.session_state.generation_collected = []
    st.session_state.generation_seconds = []
    st.session_state.generation_references = references
    st.session_state.generation_people = people
    st.session_state.generation_draft = None
    st.session_state.generation_chosen_ids = list(chosen_ids)
    st.session_state.generation_pairing = pairing
    st.session_state.generation_random_seed_base = seed


def seed_for(*asked_for: str) -> int:
    """The same request drawn again gives the same number, until it is asked
    for afresh and generation_nonce moves on."""

    text = "|".join([*asked_for, str(st.session_state.generation_nonce)])
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def plan_drawing(idea: str) -> None:
    """Decide which pictures to draw and what each one is asked for.

    Kept apart from the drawing so that each picture can be drawn on its own
    run of the script (see draw_next_picture), with the page coming back to
    life, stop button and all, between them.
    """

    service = service_in_use()
    if not service.key:
        raise GeneratorError(
            f"Connect {service.spec.label} before generating artwork.",
            provider=service.spec.label,
            code="missing_key",
        )
    options = quick_drawing_options(load_settings())
    level, style = str(options["age_profile"]), str(options["style"])

    idea = _see_dropped_picture(idea, service)
    dropped = the_dropped_picture()
    # With no words typed, the idea is already what the picture shows.
    wordless = bool(dropped) and idea == dropped_picture_idea()
    in_picture = "" if wordless else _what_the_picture_shows()

    chosen = cast_for_drawing()
    briefs = _scene_briefs(
        idea, int(options["alternatives"]), chosen, in_picture, service
    )

    # A caricature is one picture of one thing on a square, so none of the
    # scene machinery applies: alternatives would come out identical, and a
    # grown-up version would be the same face twice.
    if dropped and st.session_state.get("home_style") == CARICATURE_STYLE:
        prompt = build_caricature_prompt(
            "", "object", "", _dropped_appearance(), age_profile=level
        )
        job = {"prompt": prompt, "level": level, "brief": "", "square": True}
        _keep_plan([job], references=(dropped,))
        return

    if dropped:
        chosen = _cast_beside_a_picture(chosen, service.spec)
    pairing = wants_grown_up_versions(options)
    stagings = variations.stage_scenes(
        [
            f"{brief or idea}" + (f" (It is about {in_picture})" if in_picture else "")
            for brief in briefs
        ],
        [member.name for member in chosen],
        looks=[member.appearance for member in chosen],
        style_note=STYLE_PRESETS[style].instruction,
        provider_id=service.id,
        api_key=service.key,
    )
    if wordless:
        # The picture is drawn as it is, and a layout made up from its
        # description would only argue with it.
        stagings = [replace(staging, layout="") for staging in stagings]

    # A dropped picture has no portrait, so it is the only reference there is;
    # a saved character goes as the drawing the parent approved, because one
    # made from the photograph again is close but not the same child.
    likenesses = cast_likenesses(
        chosen, limit=service.spec.max_reference_images - (1 if dropped else 0)
    )
    # Each scene at every level before the next is begun, so a batch stopped
    # partway leaves whole scenes.
    levels = [level, GROWN_UP_LEVEL] if pairing else [level]
    jobs = [
        {
            "prompt": _page_prompt(
                idea, level, style, brief, staging, chosen, likenesses, dropped
            ),
            "level": level,
            "brief": brief,
            "layout": staging.layout,
            "faces": staging.faces,
            "style": style,
            # A scene's grown-up sheet is drawn from the children's one just
            # before it, so its own prompt is made then.
            "pair_partner": pairing and level == GROWN_UP_LEVEL,
        }
        for brief, staging in zip(briefs, stagings, strict=True)
        for level in levels
    ]
    _keep_plan(
        jobs,
        # In the order build_character_scene_prompt introduces them: the words
        # "the second picture" are all that ties a picture to who it shows.
        references=(
            *likenesses.leads,
            *((dropped,) if dropped else ()),
            *likenesses.close_ups,
        ),
        # A page to colour with a real person in it is drawn in pencil and then
        # traced. A pencil picture is finished as it is.
        people=() if STYLE_PRESETS[style].shaded else likenesses.people,
        chosen_ids=[member.id for member in chosen],
        pairing=pairing,
        seed=seed_for(idea),
    )


def _page_prompt(
    idea: str,
    level: str,
    style: str,
    brief: str,
    staging: variations.Staging,
    chosen: Sequence[CastMember],
    likenesses: Likenesses,
    dropped: bytes | None,
) -> str:
    if not (chosen or dropped):
        return build_colouring_prompt(
            idea,
            age_profile=level,
            style_name=style,
            target="A4 page",
            extra_instructions=(
                ""
                if STYLE_PRESETS[style].shaded
                else "One clear subject or action, generous white space, no caption or text."
            ),
            variation_brief=brief,
            layout=staging.layout,
        )
    return build_character_scene_prompt(
        # The introduction reads the picture's description out, so the scene is
        # the errand rather than a second copy of the words.
        dropped_picture_scene(idea) if dropped else idea,
        [member.introduction for member in chosen],
        dropped_appearance=_dropped_appearance() if dropped else None,
        age_profile=level,
        style_name=style,
        target="A4 page",
        variation_brief=brief,
        layout=staging.layout,
        faces=staging.faces,
        close_ups=likenesses.close_up_counts,
        sheets=likenesses.sheet_counts,
    )


def _scene_briefs(
    idea: str,
    wanted: int,
    chosen: Sequence[CastMember],
    in_picture: str,
    service: Service,
) -> list[str]:
    """What sets each alternative apart. One on its own needs nothing."""

    if wanted <= 1:
        return [""]
    cast = [f"{member.name} (a {member.kind})" for member in chosen]
    return list(
        variations.build_variation_briefs(
            idea,
            wanted,
            provider_id=service.id,
            api_key=service.key,
            cast=[*cast, in_picture] if in_picture else cast,
        )
    )


def _dropped_appearance() -> str:
    return str(st.session_state.dropped_picture_appearance)


def _what_the_picture_shows() -> str:
    """For whoever plans the scenes, who cannot see a dropped picture."""

    shown = _dropped_appearance().strip()
    if not (the_dropped_picture() and shown):
        return ""
    return f"what is in the reader's own picture ({shown})"


def _see_dropped_picture(idea: str, service: Service) -> str:
    """The last chance to find out what a dropped picture shows.

    A parent who drops one before connecting anything goes from the homepage to
    the connection screen and then straight here, so without this the drawing
    was planned from the placeholder phrase. Returns the idea, which is the
    description where nothing was typed.
    """

    picture = the_dropped_picture()
    if not picture or st.session_state.dropped_picture_described:
        return idea
    try:
        described = appearance.describe_appearance(
            picture, provider_id=service.id, api_key=service.key
        )
    except (GeneratorError, ValueError) as exc:
        described = ""
        model_watch.record_problem(
            "picture",
            "Your picture was not described to the artist, only attached.",
            exc,
            service.id,
        )
    st.session_state.dropped_picture_appearance = described
    st.session_state.dropped_picture_described = True
    if idea == DROPPED_PICTURE_IDEA:
        idea = dropped_picture_idea()
        st.session_state.generation_idea = idea
    return idea


def _cast_beside_a_picture(
    chosen: list[CastMember], spec: ProviderSpec
) -> list[CastMember]:
    """As many of the cast as fit with a dropped picture in one request.

    The picker gives a place back while a picture is attached, but nothing
    unticks anyone when the picture arrives after the ticking, and one picture
    too many would be refused and lose the whole batch.
    """

    room = spec.max_reference_images - 1
    if len(chosen) <= room:
        return chosen
    picture = st.session_state.dropped_picture_name or "your picture"
    st.session_state.generation_notice = (
        f"{spec.label} looks at {spec.max_reference_images} pictures at "
        f"once, so this drawing uses {picture} and the first "
        f"{room} of your characters."
    )
    return chosen[:room]
