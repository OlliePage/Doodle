"""Drawing a character's portraits and sheets, and choosing between them."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import streamlit as st
from PIL import Image

from colouring_factory import faces, generators, model_watch
from colouring_factory.characters import (
    character_brief,
    character_portrait_mtime,
    load_character_image,
    load_character_sheets,
    note_photo_check,
    save_character,
    update_character_portrait,
)
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.photo_check import SetCheck
from colouring_factory.prompts import (
    DEFAULT_PORTRAIT_EXPRESSION,
    PORTRAIT_EXPRESSIONS,
    build_angle_sheet_prompt,
    build_caricature_prompt,
    build_character_portrait_prompt,
    build_expression_sheet_prompt,
    build_traced_portrait_prompt,
)
from colouring_factory.sheets import cut_heads
from colouring_factory.storage import load_settings
from interface.artwork import adopt_artwork, prepare_outputs, prepare_pair_outputs
from interface.photos import likeness_on_file, photos_or_drawing, pictures_on_file
from interface.problems import forget_shown_problems, render_new_problems, show_guidance
from interface.services import (
    DEFAULT_QUALITY,
    PORTRAIT_QUALITY,
    model_for,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight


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


def cost_of(drawings: int) -> str:
    return f"Costs {'one generation' if drawings == 1 else f'{drawings} generations'}"


def portrait_choice_count() -> int:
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

    provider_id, spec, api_key = service_in_use()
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
            model=model_for(provider_id, spec, settings),
            size=spec.square_size,
            # A portrait is drawn once and copied into every picture after
            # it, so it always gets the most careful drawing (Ollie, 2
            # December 2026, asking for more effort on the expressions).
            quality=PORTRAIT_QUALITY,
        )

    if count <= 1:
        return [
            (
                "",
                generators.refine_with_provider(**request(DEFAULT_PORTRAIT_EXPRESSION)),
            )
        ]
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
            (label, pool.submit(generators.refine_with_provider, **request))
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

    provider_id, spec, api_key = service_in_use()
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
                    model=model_for(provider_id, spec, load_settings()),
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

    forget_shown_problems()
    provider_id, spec, api_key = service_in_use()
    name, close_ups = pending["name"], tuple(pending["faces"])
    shared = dict(
        provider_id=provider_id,
        api_key=api_key,
        model=model_for(provider_id, spec, load_settings()),
        size=spec.landscape_size,
        quality=PORTRAIT_QUALITY,
    )
    last = tuple(pending.get("sheets", ()))[:1] if correction.strip() else ()
    seen = close_ups[: spec.max_reference_images - len(last)]
    with st.spinner("1 of 3: four sides…", show_time=True):
        angles = generators.refine_with_provider(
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
                generators.refine_with_provider(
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
            artworks = _trace_portraits(pending, count=portrait_choice_count())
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


def draw_and_offer(pending: dict, *, spinner: str) -> None:
    """Draw somebody the best way their photos allow, and offer the result."""

    if pending["kind"] == "person" and pending["faces"] and faces.can_find_faces():
        pending, artworks = _draw_character_sheets(pending)
    else:
        with st.spinner(spinner):
            artworks = _draw_character_portraits(
                pending["photos"],
                pending["name"],
                pending["kind"],
                pending["brief"],
                pending["appearance"],
                count=portrait_choice_count(),
                faces=pending["faces"],
            )
    _offer_or_use_portraits(pending, artworks)


def redraw_character(character) -> None:
    busy_key = f"busy_redraw_{character.id}"
    if drawing_already_in_flight(busy_key):
        return
    try:
        with mark_in_flight(busy_key):
            photos, close_ups, verdict = likeness_on_file(character)
            draw_and_offer(
                {
                    "target": character.id,
                    "name": character.name,
                    "kind": character.kind,
                    "brief": character_brief(character),
                    "appearance": character.appearance,
                    "photos": photos,
                    "faces": close_ups,
                    "verdict": verdict,
                },
                spinner=f"Redrawing {character.name}…",
            )
    except GeneratorError as exc:
        show_guidance(exc.code, detail=str(exc))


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


def sheet_previews(character_id: str) -> tuple[bytes, ...]:
    """A character's sheets, small. Their portrait is always saved with them,
    so its date says when these need reading again."""

    return _cached_sheet_previews(character_id, character_portrait_mtime(character_id))


def remember_photos(character_id: str, verdict: SetCheck | None) -> None:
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
    remember_photos(character_id, pending.get("verdict"))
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
        remember_photos(pending["target"], pending.get("verdict"))
        # A repair to the cast, like "Save changes" beside it, not a doodle:
        # stay here, naming who was redrawn.
        st.session_state.character_notice = (
            f"{pending['name']}'s portrait has been redrawn."
        )
    else:
        _save_new_character(pending, portrait)


def portrait_choices(
    pending: dict, artworks: list[tuple[str, GeneratedArtwork]]
) -> dict:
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
        st.session_state.portrait_choices = portrait_choices(pending, artworks)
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
    render_new_problems()
    verdict = pending.get("verdict")
    if verdict is not None:
        message = photos_or_drawing(name, good=verdict.strong, advice=verdict.advice)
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
            help=f"{cost_of(2 + portrait_choice_count())}.",
        )
    if again and not drawing_already_in_flight("busy_more_portraits"):
        try:
            with mark_in_flight("busy_more_portraits"):
                redrawn, artworks = _draw_character_sheets(
                    pending, correction=correction
                )
        except GeneratorError as exc:
            show_guidance(exc.code, detail=str(exc))
        else:
            st.session_state.portrait_choices = portrait_choices(redrawn, artworks)
            st.rerun()


def render_portrait_choices() -> bool:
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
    wanted = len(candidates) or portrait_choice_count()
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
            help=f"{cost_of(wanted)}.",
        ) and not drawing_already_in_flight("busy_more_portraits"):
            try:
                with mark_in_flight("busy_more_portraits"):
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
                show_guidance(exc.code, detail=str(exc))
            else:
                st.session_state.portrait_choices = portrait_choices(pending, artworks)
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


def draw_character_caricature_as_doodle(character) -> None:
    """Draw a fun caricature from their photos and open it as a new doodle.

    Kept as its own button when the saved portrait became a faithful likeness
    (Ollie, 2 December 2026). It never replaces the portrait, which is what
    every scene copies their face from.
    """

    provider_id, spec, api_key = service_in_use()
    settings = load_settings()
    photos = pictures_on_file(character)[: spec.max_reference_images]
    with st.spinner(f"Drawing a caricature of {character.name}…"):
        artwork = generators.refine_with_provider(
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
            model=model_for(provider_id, spec, settings),
            size=spec.square_size,
            quality=str(settings.get("openai_quality", DEFAULT_QUALITY)),
        )
    concept = f"A caricature of {character.name}"
    st.session_state.generation_idea = concept
    adopt_artwork(artwork, concept, characters=[character.id])
    prepare_outputs()
    st.session_state.screen = "result"
    st.rerun()


def open_character_portrait_as_doodle(character) -> None:
    """Adopt an already-drawn portrait as the current doodle.

    Reads the picture already on disk rather than drawing anything new, so
    this costs nothing: adding someone to the cast and getting a printable
    cartoon of their photograph are two different things a parent can want,
    and this is the deliberate route to the second one, for a character
    added just now or weeks ago alike.
    """

    forget_shown_problems()
    portrait_bytes = load_character_image(character.id, portrait=True)
    concept = f"{character.name}, drawn by Doodle"
    # A portrait has no scene idea behind it, but "Draw this idea again" on
    # the result screen always reads generation_idea: leaving it empty made
    # that button raise missing_prompt the first time this route was used.
    st.session_state.generation_idea = concept
    adopt_artwork(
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
    prepare_outputs()
    prepare_pair_outputs()
    st.session_state.screen = "result"
    st.rerun()
