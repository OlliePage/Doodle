"""Drawing the planned pictures, one paid request at a time."""

from __future__ import annotations

import time

import streamlit as st

from colouring_factory import generators, timings
from colouring_factory.credentials import delete_provider_key
from colouring_factory.demo import list_demo_artwork
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.prompts import build_paired_sheet_prompt
from colouring_factory.storage import load_settings, quick_drawing_options
from colouring_factory.timings import record_timing
from colouring_factory.variations import split_pairing_results
from interface.artwork import (
    adopt_artwork,
    is_shaded,
    prepare_outputs,
    prepare_pair_outputs,
    set_current_artwork,
    start_version_chain,
)
from interface.cast import find_cast
from interface.planning import clear_plan, idea_being_drawn, seed_for
from interface.services import (
    CAST_SCENE_QUALITY,
    DEFAULT_QUALITY,
    active_provider_id,
    model_for,
    open_connect_screen,
    provider_key,
    service_in_use,
)
from interface.tracing import pencil_draft, trace_page


def draw_sample(idea: str) -> None:
    """The built-in-sample path: one picture, chosen from disk, no charge.

    Drawn in a single call with no stop button, unlike the AI path below:
    there is nothing paid in flight to stop, and nothing already drawn to
    keep if a parent changed their mind partway through.
    """

    demos = list(list_demo_artwork().items())
    demo_name, demo_path = demos[seed_for(idea) % len(demos)]
    raw = demo_path.read_bytes()
    set_current_artwork(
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
    start_version_chain(sample)
    st.session_state.candidates = []
    prepare_outputs()
    prepare_pair_outputs()


def _quality_for_plan(settings: dict) -> str:
    """How carefully the planned pictures are drawn, which is also how long
    they take: the waiting screen asks here too, so it compares like with like."""

    shaded = any(
        is_shaded({"generation": job})
        for job in st.session_state.get("generation_jobs") or []
    )
    if shaded or st.session_state.get("generation_chosen_ids"):
        return CAST_SCENE_QUALITY
    # Medium rather than low: low quality renders more fine detail as pale
    # grey that the black/white pass then breaks up.
    return str(settings.get("openai_quality", DEFAULT_QUALITY))


def draw_next_picture(job_index: int) -> GeneratedArtwork:
    """Draw exactly one picture from the frozen plan: one paid call.

    Whichever provider is connected, generate_with_provider and
    refine_with_provider each make one request per prompt they are handed,
    so passing a single-item prompt list is what keeps this to one call.
    """

    provider_id, spec, api_key = service_in_use()
    settings = load_settings()
    model = model_for(provider_id, spec, settings)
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
            draft = pencil_draft(
                # Not the prompt: planning it again words the faces differently.
                (
                    "page",
                    idea_being_drawn(),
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
        artwork = trace_page(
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
        artwork = generators.refine_with_provider(
            provider_id=provider_id,
            api_key=api_key,
            prompt=build_paired_sheet_prompt(
                # The scene's own description, as the children's sheet had it.
                job["brief"] or idea_being_drawn(),
                [member.introduction for member in find_cast(chosen_ids)],
                age_profile=str(job["level"]),
                style_name=str(quick_drawing_options(settings)["style"]),
            ),
            reference_images=references,
            model=model,
            size=spec.portrait_size,
            quality=quality,
        )
    elif st.session_state.generation_uses_references:
        artwork = generators.refine_with_provider(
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
        artworks = generators.generate_with_provider(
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
        settings_key=timings.settings_key(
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
    # pressed — see recorded_cast.
    artwork.metadata["characters"] = chosen_ids
    return artwork


def finish_drawing() -> None:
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
    adopt_artwork(scenes[0], idea, characters=chosen_ids)
    st.session_state.pair_raw = scenes[0].grown_up

    clear_plan()
    prepare_outputs()
    prepare_pair_outputs()
    st.session_state.screen = "result"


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


def route_generation_failure(exc: GeneratorError) -> None:
    """Send a failed drawing attempt to the screen its kind of failure needs.

    A failure about the picture or the cast Doodle was asked to draw, not
    about the connection: routing these to the Connect screen showed "such-
    and-such is connected" next to a message naming no provider at all, and
    on a provider the Connect screen's stale-provider filter did not match
    (Google Gemini, reached only through this feature's reference-image
    call), the parent was moved there with nothing shown at all.
    """

    provider_id = active_provider_id()
    _key, source = provider_key(provider_id)
    if exc.code in _PICTURE_OR_CAST_CODES:
        st.session_state.home_error = str(exc)
        st.session_state.home_error_code = exc.code
        st.session_state.home_prompt = st.session_state.generation_idea
        st.session_state.screen = "home"
    else:
        st.session_state.home_error_code = ""
        if exc.code == "authentication":
            session_keys = dict(st.session_state.get("session_provider_keys", {}))
            session_keys.pop(provider_id, None)
            st.session_state.session_provider_keys = session_keys
            if source == "this Mac":
                delete_provider_key(provider_id)
        open_connect_screen(
            "generate",
            replace=exc.code in {"authentication", "permission"},
            error=exc,
        )


def route_generation_value_error(exc: ValueError) -> None:
    # Undecodable image bytes, or artwork the layout cannot place. Without
    # this the user sees a traceback and the screen stays on "generate", so
    # every rerun fires another paid generation.
    st.session_state.home_error = (
        f"That picture could not be prepared for printing: {exc}"
    )
    st.session_state.home_error_code = ""
    st.session_state.home_prompt = st.session_state.generation_idea
    st.session_state.screen = "home"


def stop_drawing() -> None:
    """Handle a press of Stop: keep whatever is drawn, or go home with
    nothing lost if nothing has been drawn yet.

    The request already sent for the picture in flight, if any, still
    finishes and is still charged — this only stops the ones after it, by
    never starting them.
    """

    if st.session_state.get("generation_collected"):
        finish_drawing()
        return
    st.session_state.home_prompt = st.session_state.get("generation_idea", "")
    st.session_state.screen = "home"
    clear_plan()


def keep_partial_batch_progress(message: str) -> bool:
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
    finish_drawing()
    return True
