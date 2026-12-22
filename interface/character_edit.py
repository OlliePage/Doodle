"""Putting a saved character right: their words, their photos, their portrait.

Before this, Delete was the only control, and it destroys the photograph, so
fixing a spelling mistake cost a fresh upload and a paid drawing.
"""

from __future__ import annotations

import streamlit as st

from colouring_factory import appearance
from colouring_factory.browser_drop import DROP_EXTENSIONS
from colouring_factory.characters import (
    DETAIL_FIELDS,
    Character,
    load_character_photos,
    update_character,
    update_character_photos,
)
from colouring_factory.generators import GeneratorError
from interface.character_fields import description_boxes, kind_picker
from interface.photos import choose_photos, pictures_on_file, prepared_photos
from interface.portraits import redraw_character, remember_photos
from interface.problems import show_guidance
from interface.services import Service
from interface.session import drawing_already_in_flight, mark_in_flight


def render_character_edit(
    character: Character, sheets: tuple[bytes, ...], service: Service
) -> None:
    _render_what_is_on_file(character, sheets)
    _render_words(character)
    if not character.appearance.strip():
        _render_describe(character, service)
    if service.key and not service.can_draw_from_pictures:
        # The key is there, so this is what the service cannot do: said in
        # advance rather than after a click that could only fail.
        st.caption(
            f"{service.spec.label} cannot draw from a picture of "
            "someone. Connect OpenAI or Google Gemini to "
            "redraw a portrait."
        )
    _render_change_photos(character)
    if st.button(
        "Redraw their portrait",
        key=f"redraw_character_{character.id}",
        width="stretch",
        icon=":material/auto_awesome:",
        disabled=not service.can_draw_from_pictures,
        help=(
            "Draws them afresh from the photos already on "
            "file, character sheets included, for you to "
            "choose from. Costs one generation each."
        ),
    ):
        redraw_character(character)


def _render_what_is_on_file(character: Character, sheets: tuple[bytes, ...]) -> None:
    """The photos and sheets, so it is plain which ones Doodle holds (Ollie,
    2 December 2026)."""

    try:
        photos = load_character_photos(character.id)
    except FileNotFoundError:
        photos = ()
    if photos:
        st.image(list(photos), width=90)
        st.caption(
            f"Their photo{'s' if len(photos) > 1 else ''} "
            "on file, used for every redraw."
        )
    for sheet in sheets:
        st.image(sheet, width="stretch")
    if sheets:
        st.caption(
            "Their character sheets. Every picture they are in is drawn from these."
        )


def _render_words(character: Character) -> None:
    name = st.text_input("Name", value=character.name, key=f"edit_name_{character.id}")
    kind = kind_picker(key=f"edit_kind_{character.id}", kind=character.kind)
    words = description_boxes(
        lambda field: f"edit_{field}_{character.id}",
        character,
        looks_help=(
            "Used to keep their hair, eyes and skin "
            "right when Doodle draws and colours them in."
        ),
    )
    if st.button(
        "Save changes",
        key=f"save_character_{character.id}",
        width="stretch",
        icon=":material/save:",
    ):
        if not name.strip():
            st.error("Give them a name.")
        else:
            update_character(character.id, name=name, kind=kind, **words)
            st.rerun()


def _render_describe(character: Character, service: Service) -> None:
    """For a character with no description, one from the photo on file."""

    busy_key = f"busy_describe_{character.id}"
    if not st.button(
        "Fill in from their photo",
        key=f"describe_character_{character.id}",
        width="stretch",
        icon=":material/auto_fix_high:",
        disabled=not service.can_describe_pictures,
        help=(
            "Drafts their hair, eyes and skin from "
            "the photo already on file. Costs one "
            "short text description."
        ),
    ) or drawing_already_in_flight(busy_key):
        return
    try:
        first, *others = pictures_on_file(character)
        with mark_in_flight(busy_key), st.spinner(f"Describing {character.name}…"):
            looks = appearance.describe_appearance(
                first,
                provider_id=service.id,
                api_key=service.key,
                more_photos=others,
            )
    except GeneratorError as exc:
        show_guidance(exc.code, detail=str(exc))
        return
    update_character(
        character.id,
        name=character.name,
        kind=character.kind,
        marks=character.marks,
        appearance=looks,
        **{field: getattr(character, field) for field in DETAIL_FIELDS},
    )
    st.rerun()


def _render_change_photos(character: Character) -> None:
    """How a character saved from small photos gets full-size ones without
    being deleted and added again."""

    # Behind a button so the add form's uploader stays the first on the screen,
    # which is where a dropped photo goes.
    open_key = f"changing_photos_{character.id}"
    if st.button(
        "Change their photos",
        key=f"change_photos_{character.id}",
        width="stretch",
        icon=":material/photo_library:",
    ):
        st.session_state[open_key] = True
    if not st.session_state.get(open_key):
        return

    uploads = st.file_uploader(
        f"Up to six photos of {character.name}",
        type=list(DROP_EXTENSIONS),
        accept_multiple_files=True,
        key=f"new_photos_{character.id}",
    )
    uploads, close_ups, verdict = choose_photos(
        uploads or [], key=f"close_up_{character.id}", kind=character.kind
    )
    if not st.button(
        "Use these photos",
        key=f"save_photos_{character.id}",
        width="stretch",
        disabled=not uploads,
        help=(
            "Replaces the photos on file. Their "
            "portrait stays as it is until you "
            "redraw it."
        ),
    ):
        return
    try:
        prepared = prepared_photos(uploads)
    except ValueError as exc:
        st.error(str(exc))
        return
    update_character_photos(character.id, prepared, faces=close_ups)
    remember_photos(character.id, verdict)
    st.session_state[open_key] = False
    st.session_state.character_notice = (
        f"{character.name}'s photos are changed. Redraw their portrait to use them."
    )
    st.rerun()
