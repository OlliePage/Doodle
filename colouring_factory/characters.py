from __future__ import annotations

import json
import shutil
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, NamedTuple

from PIL import Image, UnidentifiedImageError

from .storage import data_root

# A person gets the rules about faces and hair; a toy gets told to keep its worn
# patches and its odd button; a character (an existing design, such as a
# cartoon) gets told to keep its own particular design rather than a generic
# version of the idea of it. See TOY_LIKENESS_RULE and NAMED_CHARACTER_RULE
# in prompts.py.
CHARACTER_KINDS = ("person", "toy", "character")


@dataclass(frozen=True)
class Character:
    id: str
    name: str
    kind: str
    marks: str
    created_at: str
    # What a model saw in the photograph the one time it was asked: hair,
    # eyes, skin and the like. Kept apart from `marks`, which a parent types
    # freely and which drives likeness (shape) rather than colour — see
    # colouring_factory/appearance.py and build_colour_suggestion_prompt.
    appearance: str = ""
    # Short fields a parent fills in (Ollie, 2 December 2026). `marks` is shown
    # as "Always has". Age and height set sizes in a group scene; "usually"
    # may give way to the scene, "never" may not. All blank on a character
    # saved before they existed.
    age: str = ""
    height: str = ""
    usually: str = ""
    never: str = ""
    other: str = ""
    # Whether their photos were good enough when they were last drawn: "good",
    # "weak", or empty for anybody never checked. With what would help, if weak.
    photos: str = ""
    photo_advice: str = ""


DETAIL_FIELDS = ("age", "height", "usually", "never", "other")


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    return text if text[-1] in ".!?" else text + "."


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def compose_brief(
    name: str,
    marks: str,
    *,
    age: str = "",
    height: str = "",
    usually: str = "",
    never: str = "",
    other: str = "",
) -> str:
    """Everything a parent typed about a character, as plain sentences.

    Passed in the slot every prompt builder already reads a character's marks
    from, so the scene, portrait and caricature builders all receive it
    without each needing to know about the separate fields.
    """

    parts = []
    age = age.strip()
    if age:
        parts.append(
            f"{name} is {age} years old." if age.isdigit() else f"Age: {_sentence(age)}"
        )
    if height.strip():
        parts.append(f"Height: {_sentence(_lower_first(height.strip()))}")
    if marks.strip():
        parts.append(marks.strip())
    if usually.strip():
        parts.append(
            f"Usually wears or carries {_lower_first(usually.strip().rstrip('.'))}; "
            "draw it when the scene allows."
        )
    if never.strip():
        parts.append(f"Never draw them with {_sentence(_lower_first(never.strip()))}")
    if other.strip():
        parts.append(_sentence(other))
    # What a parent typed is passed on exactly as typed unless another sentence
    # follows it, which needs a full stop between them.
    return " ".join([_sentence(part) for part in parts[:-1]] + parts[-1:])


def character_brief(character: "Character") -> str:
    return compose_brief(
        character.name,
        character.marks,
        **{field: getattr(character, field) for field in DETAIL_FIELDS},
    )


def characters_root() -> Path:
    path = data_root() / "characters"
    path.mkdir(parents=True, exist_ok=True)
    return path


# save_character writes photo.png, portrait.png and character.json in that
# order under a folder named with this prefix, then moves the whole folder
# into place under the character's own id with one atomic rename. A crash
# between any two of those writes therefore never leaves a folder holding
# the child's photo under the id list_characters and the delete button both
# resolve by — it leaves one under this prefix instead, which _sweep_stray
# below clears out the next time anyone reads the store.
_STAGING_PREFIX = ".incoming-"


def _sweep_stray_saves(root: Path) -> None:
    """Clear a staging folder an earlier save never finished moving into
    place — the process-killed half of the atomic-save guarantee that the
    `except` in save_character cannot cover, since a kill leaves no
    exception to catch. A script run in this app is single-threaded, so a
    folder still here when this runs is a crash, never a save genuinely in
    flight."""

    for entry in root.iterdir():
        if entry.is_dir() and entry.name.startswith(_STAGING_PREFIX):
            shutil.rmtree(entry, ignore_errors=True)


# One photo is one angle and one expression standing in for a whole person, so
# a portrait may be drawn from several: three from 2 December 2026, six from 21
# December, when the photo check began asking for other angles. The first
# stays photo.png, which everything older already reads; the rest sit beside it
# as photo-2.png, photo-3.png and so on, so a character saved with one photo needs no
# migration.
MAX_PHOTOS = 6


# Head-and-shoulders crops of the photos, one per photo whose face was
# found, each cut from its full-size original before it was shrunk, so a
# portrait can copy the face from more pixels than a whole photo gives it.
# Optional: a character added before they existed has none. The first keeps
# the name it had when there was only one.
_FACE_NAMES = tuple(
    "face.png" if position == 1 else f"face-{position}.png"
    for position in range(1, MAX_PHOTOS + 1)
)


def load_character_faces(character_id: str) -> tuple[bytes, ...]:
    folder = _folder_for(character_id)
    return tuple(
        (folder / name).read_bytes() for name in _FACE_NAMES if (folder / name).exists()
    )


# A person's character sheets: shaded pencil studies of their head from four
# sides, and of six expressions, which every scene is drawn from. Absent for a
# toy, and for anyone saved before 21 December 2026 until they are redrawn.
_SHEET_NAMES = ("angles.png", "expressions.png")


def load_character_sheets(character_id: str) -> tuple[bytes, ...]:
    """The sheets on file, angles first. Expressions never come alone: they are
    drawn from the angles and mean little without them."""

    folder = _folder_for(character_id)
    sheets = []
    for name in _SHEET_NAMES:
        if not (folder / name).exists():
            break
        sheets.append((folder / name).read_bytes())
    return tuple(sheets)


def _write_sheets(folder: Path, sheets: Sequence[bytes]) -> None:
    if len(sheets) > len(_SHEET_NAMES) or not all(sheets):
        raise ValueError("A character has at most an angle and an expression sheet.")
    for name, sheet in zip(_SHEET_NAMES, sheets):
        (folder / name).write_bytes(sheet)
    # An expression sheet drawn from an older angle sheet is a second opinion
    # of the same face, and two opinions average into neither.
    for name in _SHEET_NAMES[len(sheets) :]:
        (folder / name).unlink(missing_ok=True)


def _write_faces(folder: Path, faces: Sequence[bytes]) -> None:
    if len(faces) > MAX_PHOTOS or not all(faces):
        raise ValueError("At most one close-up per photo.")
    for name, face in zip(_FACE_NAMES, faces):
        (folder / name).write_bytes(face)
    # Close-ups of photos that have been replaced must not outlive them, or
    # a redraw would take the face from a photo that is no longer on file.
    for name in _FACE_NAMES[len(faces) :]:
        (folder / name).unlink(missing_ok=True)


def _extra_photo_name(position: int) -> str:
    return f"photo-{position}.png"


def _check_photo_count(count: int) -> None:
    if count < 1:
        raise ValueError("A character needs a picture.")
    if count > MAX_PHOTOS:
        raise ValueError(f"A character can have up to {MAX_PHOTOS} photos.")


def save_character(
    *,
    photo: bytes,
    portrait: bytes,
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    extra_photos: Sequence[bytes] = (),
    age: str = "",
    height: str = "",
    usually: str = "",
    never: str = "",
    other: str = "",
    faces: Sequence[bytes] = (),
    sheets: Sequence[bytes] = (),
) -> str:
    name = name.strip()
    if not name:
        raise ValueError("A character needs a name.")
    if kind not in CHARACTER_KINDS:
        raise ValueError(f"Unknown kind of character: {kind}")
    if not photo or not portrait or not all(extra_photos):
        raise ValueError("A character needs both a picture and a portrait.")
    _check_photo_count(1 + len(extra_photos))

    # Microseconds, not seconds: three characters added in one second still sort.
    character_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    root = characters_root()
    staging = root / f"{_STAGING_PREFIX}{character_id}"
    staging.mkdir(parents=True, exist_ok=False)
    try:
        (staging / "photo.png").write_bytes(photo)
        for position, extra in enumerate(extra_photos, start=2):
            (staging / _extra_photo_name(position)).write_bytes(extra)
        (staging / "portrait.png").write_bytes(portrait)
        _write_faces(staging, faces)
        _write_sheets(staging, sheets)
        (staging / "character.json").write_text(
            json.dumps(
                {
                    "id": character_id,
                    "name": name,
                    "kind": kind,
                    "marks": marks.strip(),
                    "appearance": appearance.strip(),
                    "age": age.strip(),
                    "height": height.strip(),
                    "usually": usually.strip(),
                    "never": never.strip(),
                    "other": other.strip(),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        staging.replace(root / character_id)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return character_id


def update_character(
    character_id: str,
    *,
    name: str,
    kind: str,
    marks: str,
    appearance: str = "",
    age: str = "",
    height: str = "",
    usually: str = "",
    never: str = "",
    other: str = "",
) -> None:
    """Correct a saved character's words without touching either picture.

    The id and created_at are read from the existing file and kept as they
    are: this is a repair to what a parent typed, not a new character. That
    includes appearance: a model's guess about a child's colouring must be
    as correctable as any word the parent typed themselves, and filling one
    in for a character saved before this field existed is this same repair,
    not a fresh upload.
    """

    name = name.strip()
    if not name:
        raise ValueError("A character needs a name.")
    if kind not in CHARACTER_KINDS:
        raise ValueError(f"Unknown kind of character: {kind}")

    folder = _folder_for(character_id)
    path = folder / "character.json"
    try:
        payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileNotFoundError(f"Character {character_id} was not found.") from exc

    payload["name"] = name
    payload["kind"] = kind
    payload["marks"] = marks.strip()
    payload["appearance"] = appearance.strip()
    for field, value in zip(DETAIL_FIELDS, (age, height, usually, never, other)):
        payload[field] = value.strip()
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def note_photo_check(character_id: str, *, good: bool, advice: str = "") -> None:
    """Remember whether somebody's photos are good enough, so that a poor
    likeness later can be put down to the photos or to the drawing."""

    path = _folder_for(character_id) / "character.json"
    try:
        payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FileNotFoundError(f"Character {character_id} was not found.") from exc
    payload["photos"] = "good" if good else "weak"
    payload["photo_advice"] = "" if good else advice
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def update_character_portrait(
    character_id: str,
    portrait: bytes,
    *,
    sheets: Sequence[bytes] = (),
    faces: Sequence[bytes] = (),
) -> None:
    """Replace a character's drawings, the photograph and everything else
    about them left untouched — the redraw half of the repair, for when a
    drawing misses rather than the words describing it. The sheets and
    close-ups on file stay unless the redraw made new ones."""

    if not portrait:
        raise ValueError("A character needs a portrait.")
    folder = _folder_for(character_id)
    if not folder.exists():
        raise FileNotFoundError(f"Character {character_id} was not found.")
    (folder / "portrait.png").write_bytes(portrait)
    if sheets:
        _write_sheets(folder, sheets)
    if faces:
        _write_faces(folder, faces)


def _read(folder: Path) -> Character | None:
    try:
        payload: dict[str, Any] = json.loads(
            (folder / "character.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return None
    if not (folder / "portrait.png").exists():
        return None

    # Read through, the way quick_drawing_options does, so a hand-edited file
    # still yields something drawable rather than crashing the homepage.
    kind = str(payload.get("kind", "person"))
    return Character(
        # The folder name, not the JSON's own "id" field: _folder_for,
        # delete_character and every path lookup resolve by folder name, so
        # a hand-edited id that disagrees with it must never be trusted —
        # that disagreement is exactly how DATA-03 made a record vanish from
        # every listing with no error.
        id=folder.name,
        name=str(payload.get("name", "")).strip() or "Someone",
        kind=kind if kind in CHARACTER_KINDS else "person",
        marks=str(payload.get("marks", "")),
        created_at=str(payload.get("created_at", "")),
        # Missing on every character saved before this field existed, so a
        # blank default is the ordinary case, not a corrupt record.
        appearance=str(payload.get("appearance", "")),
        **{field: str(payload.get(field, "")) for field in DETAIL_FIELDS},
        photos=str(payload.get("photos", "")),
        photo_advice=str(payload.get("photo_advice", "")),
    )


def list_characters() -> list[Character]:
    root = characters_root()
    _sweep_stray_saves(root)
    found: list[Character] = []
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        character = _read(folder)
        if character is not None:
            found.append(character)
    return sorted(found, key=lambda character: character.created_at, reverse=True)


def _mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def characters_signature() -> tuple[tuple[str, int, int], ...]:
    """A cheap fingerprint of the whole store's current state.

    Streamlit reruns whichever screen lists or thumbnails characters on every
    interaction anywhere on it — Streamlit's own model, not a bug in this
    feature — so caching those reads (a full JSON parse and, for a
    thumbnail, a full PNG decode, per character) needs a way to know when to
    invalidate that costs far less than the read itself. One stat() call per
    file, no open, no parse, no decode, changes on exactly the occasions
    that matter: a folder's own timestamp on an add or a delete,
    character.json's or portrait.png's on an edit or a redraw. Trusting the
    real filesystem here rather than a counter this module would have to
    remember to bump at every call site also means a character saved
    directly (as every test in this file does, and as a future caller might)
    is picked up correctly with no extra wiring.
    """

    root = characters_root()
    signature = []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir():
            continue
        signature.append(
            (
                folder.name,
                _mtime_ns(folder / "character.json"),
                _mtime_ns(folder / "portrait.png"),
            )
        )
    return tuple(signature)


def load_character(character_id: str) -> Character:
    character = _read(_folder_for(character_id))
    if character is None:
        raise FileNotFoundError(f"Character {character_id} was not found.")
    return character


def load_character_image(character_id: str, *, portrait: bool = True) -> bytes:
    chosen = _folder_for(character_id) / ("portrait.png" if portrait else "photo.png")
    if not chosen.exists():
        raise FileNotFoundError(f"Character {character_id} has no such picture.")
    return chosen.read_bytes()


def load_character_photos(character_id: str) -> tuple[bytes, ...]:
    """Every photo on file for a character, the first one first."""

    folder = _folder_for(character_id)
    first = folder / "photo.png"
    if not first.exists():
        raise FileNotFoundError(f"Character {character_id} has no such picture.")
    photos = [first.read_bytes()]
    for position in range(2, MAX_PHOTOS + 1):
        extra = folder / _extra_photo_name(position)
        if extra.exists():
            photos.append(extra.read_bytes())
    return tuple(photos)


def update_character_photos(
    character_id: str, photos: Sequence[bytes], *, faces: Sequence[bytes] = ()
) -> None:
    """Replace a character's photos as a set, leaving the portrait and words
    alone: a better photo is a reason to redraw, which stays its own step."""

    _check_photo_count(len(photos))
    if not all(photos):
        raise ValueError("A character needs a picture.")
    folder = _folder_for(character_id)
    if not folder.exists():
        raise FileNotFoundError(f"Character {character_id} was not found.")
    names = ["photo.png"] + [
        _extra_photo_name(position) for position in range(2, MAX_PHOTOS + 1)
    ]
    for name, photo in zip(names, photos):
        (folder / name).write_bytes(photo)
    # Going from three photos to two must not leave the old third to creep
    # back into the next portrait.
    for name in names[len(photos) :]:
        (folder / name).unlink(missing_ok=True)
    _write_faces(folder, faces)


def character_portrait_mtime(character_id: str) -> int:
    """The portrait file's own modification time, for cache-busting a
    decoded copy of it without reading or decoding the file to check."""

    return _mtime_ns(_folder_for(character_id) / "portrait.png")


def load_character_portrait(character_id: str) -> bytes | None:
    """The portrait's bytes, or None when they cannot be shown as a picture.

    A cloud-sync client can leave a zero-byte placeholder for a file it has
    not finished downloading, and a disk fault can truncate one outright.
    Either way the bytes exist but Pillow cannot decode them, and that
    decode used to happen for the first time deep inside st.image, where the
    resulting exception took the whole characters screen down with it —
    every character sorted after the bad one, and the add form, gone. This
    is the one place that check belongs, so the screen can degrade one card
    to a placeholder instead.
    """

    try:
        data = load_character_image(character_id)
    except FileNotFoundError:
        return None
    try:
        with Image.open(BytesIO(data)) as image:
            image.load()
    except (UnidentifiedImageError, OSError):
        return None
    return data


def delete_character(character_id: str) -> None:
    folder = _folder_for(character_id)
    if folder.exists():
        shutil.rmtree(folder)


class CastMember(NamedTuple):
    """Somebody in a scene, as the drawing instructions need them."""

    id: str
    name: str
    kind: str
    brief: str
    appearance: str

    @property
    def introduction(self) -> tuple[str, str, str, str]:
        return self.name, self.kind, self.brief, self.appearance


def resolve_cast(
    character_ids: Sequence[str], characters: Sequence[Character]
) -> list[CastMember]:
    """Character ids resolved against who is actually still saved.

    Read-through, the same discipline quick_drawing_options applies to the
    saved settings: an id that no longer matches a character (because it was
    deleted since) is dropped here rather than reaching load_character_image
    and breaking the caller. `characters` is supplied by the caller rather
    than read here, so a cached or uncached list works identically.
    """

    by_id = {character.id: character for character in characters}
    return [
        CastMember(
            id=character.id,
            name=character.name,
            kind=character.kind,
            brief=character_brief(character),
            appearance=character.appearance,
        )
        for character_id in character_ids
        if (character := by_id.get(character_id)) is not None
    ]


def toggle_chosen(
    chosen: Sequence[str], character_id: str, *, ticked: bool
) -> list[str]:
    """One id added or removed from a chosen list, order otherwise kept.

    Keyed by id, not name: two characters can share a name (a girl and her
    teddy both called Ida), and a name-keyed widget key raised a duplicate-
    key error that took the whole homepage down with it.
    """

    updated = list(chosen)
    if ticked:
        if character_id not in updated:
            updated.append(character_id)
    elif character_id in updated:
        updated.remove(character_id)
    return updated


def _folder_for(character_id: str) -> Path:
    root = characters_root().resolve()
    folder = (characters_root() / character_id).resolve()
    if root not in folder.parents:
        raise ValueError("Invalid character path.")
    return folder
