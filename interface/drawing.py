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
from colouring_factory.storage import load_settings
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


def quality_for_plan() -> str:
    """How carefully the planned pictures are drawn, which is also how long
    they take: the waiting screen asks here too, so it compares like with like."""

    shaded = any(
        is_shaded({"generation": job}) for job in st.session_state.generation_jobs
    )
    if shaded or st.session_state.generation_chosen_ids:
        return CAST_SCENE_QUALITY
    # Medium rather than low: low quality renders more fine detail as pale
    # grey that the black/white pass then breaks up.
    return str(load_settings().get("openai_quality", DEFAULT_QUALITY))


def draw_next_picture(job_index: int) -> GeneratedArtwork:
    """Draw exactly one picture from the plan: one page, on one run."""

    service = service_in_use()
    job = st.session_state.generation_jobs[job_index]
    request = {
        "provider_id": service.id,
        "api_key": service.key,
        "model": model_for(service.id, service.spec, load_settings()),
        "size": service.spec.portrait_size,
        "quality": quality_for_plan(),
    }
    references = st.session_state.generation_references
    people = st.session_state.generation_people

    # Timed around the drawing alone. Timing the whole run would fold in the
    # planning before a batch's first picture and the PDFs after its last.
    started = time.monotonic()
    if people:
        artwork = _draw_people(job, request)
    elif job.get("pair_partner"):
        artwork = _draw_grown_up_version(job, job_index, request)
    elif references:
        # A caricature is framed with clear space all round rather than
        # composed for a portrait page.
        if job.get("square"):
            request["size"] = service.spec.square_size
        artwork = generators.refine_with_provider(
            **request, prompt=job["prompt"], reference_images=references
        )
    else:
        (artwork, *_others) = generators.generate_with_provider(
            **request,
            prompts=[job["prompt"]],
            # A place in the batch each, or every picture would be the same.
            random_seed=st.session_state.generation_random_seed_base + job_index,
        )
    drawn_in = time.monotonic() - started
    record_timing(
        seconds=drawn_in,
        settings_key=timings.settings_key(
            provider=service.id,
            model=request["model"],
            quality=request["quality"],
            size=service.spec.portrait_size,
            with_references=bool(references),
            traced=bool(people),
        ),
    )
    st.session_state.generation_seconds = [
        *st.session_state.generation_seconds,
        drawn_in,
    ]

    artwork.metadata.update(
        brief=job["brief"],
        layout=job.get("layout", ""),
        faces=job.get("faces", ""),
        detail_level=job["level"],
        # Decides, now and whenever it is reopened, whether its greys are kept.
        style=job.get("style", ""),
        # Who a later redraw draws, whoever is ticked by then (recorded_cast).
        characters=list(st.session_state.generation_chosen_ids),
    )
    return artwork


def _draw_people(job: dict, request: dict) -> GeneratedArtwork:
    """A page with real people in it, traced from a pencil drawing.

    Both versions of a scene are traced from the one drawing, which is what
    makes them the same picture.
    """

    references = st.session_state.generation_references
    draft = st.session_state.generation_draft if job["pair_partner"] else None
    if draft is None:
        draft = pencil_draft(
            # Not the prompt: planning it again words the faces differently.
            ("page", idea_being_drawn(), job["style"], job["level"], references),
            **request,
            prompt=job["prompt"],
            reference_images=references,
        )
        if st.session_state.generation_pairing:
            st.session_state.generation_draft = draft
    return trace_page(
        draft,
        st.session_state.generation_people,
        level=job["level"],
        style=job["style"],
        model=request["model"],
        quality=request["quality"],
    )


def _draw_grown_up_version(
    job: dict, job_index: int, request: dict
) -> GeneratedArtwork:
    """A scene's grown-up sheet, drawn from the children's one before it.

    Drawn from the same words instead, the two were different pictures under a
    caption promising the same scene (Ollie, 31 August 2026).
    """

    childrens = st.session_state.generation_collected[job_index - 1].image_bytes
    # The children's sheet leads, and the cast is trimmed to leave it room.
    room = max(0, service_in_use().spec.max_reference_images - 1)
    cast = find_cast(st.session_state.generation_chosen_ids)
    return generators.refine_with_provider(
        **request,
        prompt=build_paired_sheet_prompt(
            # The scene's own description, as the children's sheet had it.
            job["brief"] or idea_being_drawn(),
            [member.introduction for member in cast],
            age_profile=job["level"],
            style_name=job["style"],
        ),
        reference_images=(childrens, *st.session_state.generation_references[:room]),
    )


def finish_drawing() -> None:
    """Adopt whatever has been drawn and land on the result screen.

    Called both when a batch finishes on its own and when a parent stops it
    partway through: either way, whatever is in generation_collected is
    everything that gets kept, exactly as if that many had been asked for.
    """

    scenes = split_pairing_results(
        st.session_state.generation_collected,
        pairing=st.session_state.generation_pairing,
    )
    st.session_state.candidates = scenes if len(scenes) > 1 else []
    adopt_artwork(
        scenes[0],
        st.session_state.generation_idea,
        characters=st.session_state.generation_chosen_ids,
    )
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

    if st.session_state.generation_collected:
        finish_drawing()
        return
    st.session_state.home_prompt = st.session_state.generation_idea
    st.session_state.screen = "home"
    clear_plan()


def keep_partial_batch_progress(message: str) -> bool:
    """A failure partway through a batch should keep what already
    succeeded, the way a parent-pressed Stop does — those pictures were
    already drawn and already charged for. Returns False, doing nothing,
    when nothing has been collected yet: there is nothing to keep, so the
    caller falls through to its usual failure routing unchanged.
    """

    if not st.session_state.generation_collected:
        return False
    done = sum(1 for sheet in st.session_state.generation_collected if sheet)
    total = len(st.session_state.generation_jobs)
    st.session_state.generation_notice = (
        f"Doodle drew {done} of the {total} pictures you asked for; the "
        f"rest could not be drawn: {message} What worked is ready below."
    )
    finish_drawing()
    return True
