"""The saved characters, and the pictures that show a drawing who they are."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import NamedTuple

import streamlit as st

from colouring_factory import characters
from colouring_factory.characters import (
    CastMember,
    Character,
    character_portrait_mtime,
    characters_signature,
    load_character_faces,
    load_character_image,
    load_character_portrait,
    load_character_sheets,
    resolve_cast,
)


@st.cache_data(show_spinner=False)
def _cached_characters(signature: tuple) -> list[Character]:
    return characters.list_characters()


def saved_characters() -> list[Character]:
    """The saved cast, re-parsed from disk only when something about it has
    actually changed (FB-19/ARCH-02): every other disk-heavy read in this
    file is cached, but this one used to re-read and re-parse every
    character's JSON on every interaction anywhere on the screen it renders
    into, including one that has nothing to do with the cast."""

    return _cached_characters(characters_signature())


@st.cache_data(show_spinner=False, max_entries=128)
def _cached_character_portrait(
    character_id: str, portrait_mtime_ns: int
) -> bytes | None:
    return load_character_portrait(character_id)


def character_portrait(character_id: str) -> bytes | None:
    """A character's portrait, decoded once and reused until that specific
    portrait file is rewritten — a redraw changes its own mtime and busts
    only its own cache entry, leaving every other character's untouched."""

    return _cached_character_portrait(
        character_id, character_portrait_mtime(character_id)
    )


def find_cast(character_ids: Iterable[str]) -> list[CastMember]:
    """These characters, leaving out any deleted since."""

    return resolve_cast(list(character_ids), saved_characters())


# Angles of the same face past this add weight, not information.
_MAX_SCENE_CLOSE_UPS = 3


class Likenesses(NamedTuple):
    """The pictures that show who is in a scene, in the order the drawing
    instructions introduce them."""

    # Everyone's sheets, or their portrait, in cast order.
    leads: tuple[bytes, ...]
    # Then everyone's photo close-ups, in the same order.
    close_ups: tuple[bytes, ...]
    # How many of each belong to each character. No sheets means a portrait.
    sheet_counts: tuple[int, ...]
    close_up_counts: tuple[int, ...]
    # The people drawn from sheets, each with their head from four sides.
    people: tuple[tuple[str, bytes], ...]

    @property
    def pictures(self) -> tuple[bytes, ...]:
        return (*self.leads, *self.close_ups)


def cast_likenesses(cast: Sequence[CastMember], *, limit: int) -> Likenesses:
    """What each character is drawn from, within what the service will look at.

    A person with character sheets is drawn from those; anybody else from the
    portrait in the library, which is the drawing the parent was shown. Room
    goes first to one picture each, then a close-up each, then expressions,
    then further close-ups, so nobody goes short while another has spares.
    """

    leads: list[list[bytes]] = []
    expressions: list[tuple[bytes, ...]] = []
    faces: list[tuple[bytes, ...]] = []
    has_sheet: list[bool] = []
    for member in cast:
        sheets = load_character_sheets(member.id) if member.kind == "person" else ()
        has_sheet.append(bool(sheets))
        leads.append(
            [sheets[0] if sheets else load_character_image(member.id, portrait=True)]
        )
        expressions.append(sheets[1:])
        faces.append(load_character_faces(member.id)[:_MAX_SCENE_CLOSE_UPS])

    room = limit - len(leads)
    counts = [0] * len(leads)

    def add_close_ups(up_to: int) -> None:
        nonlocal room
        for index, found in enumerate(faces):
            if room > 0 and counts[index] < min(up_to, len(found)):
                counts[index] += 1
                room -= 1

    add_close_ups(1)
    for index, sheet in enumerate(expressions):
        if sheet and room > 0:
            leads[index].append(sheet[0])
            room -= 1
    for up_to in range(2, _MAX_SCENE_CLOSE_UPS + 1):
        add_close_ups(up_to)
    return Likenesses(
        leads=tuple(picture for own in leads for picture in own),
        close_ups=tuple(
            picture for own, count in zip(faces, counts) for picture in own[:count]
        ),
        sheet_counts=tuple(
            len(own) if drawn_from_sheet else 0
            for own, drawn_from_sheet in zip(leads, has_sheet)
        ),
        close_up_counts=tuple(counts),
        people=tuple(
            (member.name, own[0])
            for member, own, drawn_from_sheet in zip(cast, leads, has_sheet)
            if drawn_from_sheet
        ),
    )


def cast_for_drawing() -> list[CastMember]:
    """The ticked ids, resolved against who is actually still saved."""

    return find_cast(st.session_state.get("chosen_characters", []))


def recorded_cast() -> list[CastMember]:
    """Who a doodle was actually drawn with, not who is ticked now.

    finish_drawing records the cast a scene was drawn with on the artwork's
    own metadata, under "generation" -> "characters". Reading that back here,
    rather than the live tick list cast_for_drawing reads, is what stops a
    redraw putting a character into a picture — a sample, or an ordinary
    idea drawn with no cast at all — that never had them. A picture drawn
    without a recorded cast falls back to none, whatever is ticked now.
    """

    recorded_ids = (
        st.session_state.get("current_metadata", {})
        .get("generation", {})
        .get("characters", [])
    )
    return find_cast(recorded_ids)
