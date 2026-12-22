"""The form that adds somebody to the cast."""

from __future__ import annotations

import hashlib

import streamlit as st

from colouring_factory import appearance, faces, model_watch
from colouring_factory.browser_drop import DROP_EXTENSIONS
from colouring_factory.characters import DETAIL_FIELDS, Character, compose_brief
from colouring_factory.generators import GeneratorError
from interface.character_fields import description_boxes, kind_picker
from interface.photos import choose_photos, prepared_photos
from interface.portraits import cost_of, draw_and_offer, portrait_choice_count
from interface.problems import render_new_problems, show_guidance
from interface.services import Service, open_connect_screen
from interface.session import drawing_already_in_flight, mark_in_flight


def render_add_character(characters: list[Character], service: Service) -> None:
    st.subheader("Add a character")
    # The only screen that asks for a photograph of a child, so what happens to
    # it is said right here. Kept true: it has twice described an older version
    # of what is sent (31 August and 21 December 2026).
    st.caption(
        (
            "Doodle finds and checks their face on this Mac. "
            if faces.can_find_faces()
            else ""
        )
        + "Close-ups of it are then sent to the drawing service you have "
        "connected, to describe their hair, eyes and skin, to draw them, and "
        "again with each picture they appear in, so it stays them. A toy or "
        "anything else sends the photos themselves when it is first drawn. "
        "Removing a character deletes the copies Doodle holds."
    )
    kind = kind_picker(key="character_kind")
    # In the container the drop script looks for, so a photograph dragged
    # anywhere on this screen fills this uploader.
    with st.container(key="doodle-drop-well"):
        chosen = st.file_uploader(
            "Add up to six photos",
            type=list(DROP_EXTENSIONS),
            accept_multiple_files=True,
            help=(
                "Clear, recent, full-size photos of their face. The best set "
                "is one from the front, one with their head turned to the "
                "side, and one laughing."
            ),
        )
    uploads, close_ups, verdict = choose_photos(
        chosen or [], key="character_close_up", kind=kind
    )
    checked = kind == "person" and faces.can_find_faces() and bool(close_ups)
    if uploads and service.can_describe_pictures:
        _draft_how_they_look(uploads, close_ups if checked else (), service)
    render_new_problems(already_said=("photo look",))

    name = st.text_input("Name", key="character_name").strip()
    words = description_boxes(
        lambda field: f"character_{field}",
        looks_help=(
            "Drafted from the photo, so the drawing and the colouring both "
            "match them. Correct anything it gets wrong."
        ),
    )

    if not service.can_draw_from_pictures:
        _explain_what_is_missing(service)
        return
    # A press while the last one is still drawing is a queued replay of it.
    # Drawing again from here once bought six identical characters.
    if not st.button(
        "Draw them",
        type="primary",
        width="stretch",
        icon=":material/auto_awesome:",
        help=(
            "Draws them for you to look over before anything is saved. "
            f"{cost_of(portrait_choice_count() + (2 if checked else 0))}, plus "
            "one short text description from their photos."
        ),
    ) or drawing_already_in_flight("busy_add_character"):
        return
    if not chosen:
        st.error("Add a photo first.")
        return
    if not name:
        st.error("Give them a name.")
        return
    try:
        photos = prepared_photos(uploads)
    except ValueError as exc:
        st.error(str(exc))
        return

    details = {field: words[field] for field in DETAIL_FIELDS}
    pending = {
        "target": "",
        "name": name,
        "kind": kind,
        "marks": words["marks"],
        "appearance": words["appearance"],
        "details": details,
        "brief": compose_brief(name, words["marks"], **details),
        "photos": photos,
        "faces": close_ups,
        "verdict": verdict,
        "duplicate": name.casefold() in {known.name.casefold() for known in characters},
    }
    try:
        with mark_in_flight("busy_add_character"):
            draw_and_offer(pending, spinner=f"Drawing {name}…")
    except GeneratorError as exc:
        # Nothing is saved on a decline: a character with no portrait must
        # never reach the store.
        show_guidance(exc.code, detail=str(exc))


def _draft_how_they_look(
    uploads: list, close_ups: tuple[bytes, ...], service: Service
) -> None:
    """Fill the description in from the photos, once for each new set.

    From the close-ups where there are some: they are of the right person even
    when the photo is of the whole family.
    """

    # Every control on this form reruns it, and Streamlit gives no other sign
    # that the photos, rather than some other field, are what changed.
    fingerprint = hashlib.sha256(
        b"".join(
            hashlib.sha256(picture).digest()
            for picture in close_ups or [upload.getvalue() for upload in uploads]
        )
    ).hexdigest()
    if st.session_state.get("character_appearance_draft_hash") == fingerprint:
        return
    try:
        first, *others = close_ups or prepared_photos(uploads)
        draft = appearance.describe_appearance(
            first, provider_id=service.id, api_key=service.key, more_photos=others
        )
    except (ValueError, GeneratorError) as exc:
        # Not a reason to block the form: the box is still there to fill in.
        draft = ""
        model_watch.record_problem(
            "description",
            "The photo could not be described, so the description is blank.",
            exc,
            service.id,
        )
    st.session_state.character_appearance = draft
    st.session_state.character_appearance_draft_hash = fingerprint


def _explain_what_is_missing(service: Service) -> None:
    """Instead of a button that could only fail, or a dead one with no reason."""

    if service.spec.max_reference_images < 1:
        st.caption(
            f"{service.spec.label} cannot draw from a picture of someone. Connect "
            "OpenAI or Google Gemini to add a character."
        )
        return
    st.caption(
        f"Connect {service.spec.label}, or another provider, to add a character."
    )
    if st.button("Connect a provider", width="stretch", icon=":material/link:"):
        open_connect_screen("characters")
        st.rerun()
