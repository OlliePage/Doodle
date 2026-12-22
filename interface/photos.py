"""Photos of a character: reading them, judging them and finding the face."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import streamlit as st

from colouring_factory import appearance, faces, model_watch, photo_check
from colouring_factory.characters import (
    MAX_PHOTOS,
    load_character_faces,
    load_character_photos,
)
from colouring_factory.errors import GeneratorError
from colouring_factory.photo_check import (
    GREAT,
    NO_HELP,
    USABLE,
    PhotoCheck,
    SetCheck,
    best_first,
    check_set,
    with_a_look,
)
from colouring_factory.photos import (
    MAX_PHOTO_EDGE_PX,
    SMALL_PHOTO_EDGE_PX,
    face_close_up,
    photo_size,
    prepare_photo,
)
from colouring_factory.providers import get_provider
from interface.problems import because, forget_shown_problems
from interface.services import active_provider_id, provider_key, service_in_use

_VERDICT_LABELS = {
    GREAT: ":green[:material/check_circle: Great]",
    USABLE: ":orange[:material/info: Usable]",
    NO_HELP: ":red[:material/cancel: Won't help]",
}


_ANGLE_LABELS = {
    "front": "from the front",
    "part turned": "part turned",
    "side": "from the side",
}


_PHOTOS_PER_ROW = 3


def _read_one_photo(
    photo: bytes, which: int | None
) -> tuple[PhotoCheck | None, bytes | None]:
    try:
        return photo_check.read_photo(photo, which=which)
    except ValueError as exc:
        return PhotoCheck(NO_HELP, (str(exc),)), None


def _read_photos(
    photos: list[bytes], which: list[int | None]
) -> list[tuple[PhotoCheck | None, bytes | None]]:
    """The check and close-up for each photo, each worked out once.

    Kept for the session because every click on the form reruns the script,
    and read several at a time because opening a full-size phone photo takes a
    second or two.
    """

    cache = st.session_state.setdefault("photo_reads", {})
    keys = [
        (hashlib.sha256(photo).hexdigest(), choice)
        for photo, choice in zip(photos, which)
    ]
    waiting = {key: photo for key, photo in zip(keys, photos) if key not in cache}
    if waiting:
        with (
            st.spinner("Looking for their face…"),
            ThreadPoolExecutor(max_workers=3) as pool,
        ):
            read = pool.map(
                _read_one_photo,
                waiting.values(),
                [choice for _digest, choice in waiting],
            )
            cache.update(zip(waiting, read))
    found = [cache[key] for key in keys]
    while len(cache) > 4 * MAX_PHOTOS:
        cache.pop(next(iter(cache)))
    return found


_PHOTO_NOT_LOOKED_AT = (
    "Doodle could not check for sunglasses, hands or anything else in the way, so "
    "look for those yourself."
)


def _look_over(
    reads: list[tuple[PhotoCheck | None, bytes | None]],
) -> list[tuple[PhotoCheck | None, bytes | None]]:
    """The same checks, corrected by looking for what cannot be measured:
    sunglasses, a hand across the face, face paint, the wrong person.

    Ollie, 21 December 2026: "what if theres multiple people in the shot? what
    if the subject is far away or with a huge distraction?"
    """

    places = [
        index
        for index, (check, close_up) in enumerate(reads)
        if close_up and check and check.helps
    ]
    provider_id = active_provider_id()
    api_key, _source = provider_key(provider_id)
    if not places or not api_key or not get_provider(provider_id).text_model:
        return reads
    close_ups = [reads[index][1] for index in places]
    digest = hashlib.sha256(
        b"".join(hashlib.sha256(close_up).digest() for close_up in close_ups)
    ).hexdigest()
    looks = st.session_state.setdefault("photo_looks", {})
    if digest not in looks:
        try:
            with st.spinner("Checking nothing is in the way…"):
                looks[digest] = appearance.whats_in_the_way(
                    close_ups, provider_id=provider_id, api_key=api_key
                )
        except (GeneratorError, ValueError) as exc:
            looks[digest] = None
            model_watch.record_problem(
                "photo look", _PHOTO_NOT_LOOKED_AT, exc, provider_id
            )
    found = looks[digest]
    if found is None:
        # Never let a check that did not happen pass for one that found nothing.
        st.caption(f"{_PHOTO_NOT_LOOKED_AT}{because('photo look')}")
        return reads
    checked = list(reads)
    for index, seen in zip(places, found):
        check, close_up = reads[index]
        checked[index] = (with_a_look(check, seen), close_up)
    return checked


def _keep_the_best(
    reads: list[tuple[PhotoCheck | None, bytes | None]],
) -> list[int]:
    """Which photos to draw from, best first. With nothing good to go on, a
    poor face still beats no face at all."""

    return best_first([check for check, _close_up in reads]) or [
        index for index, (_check, close_up) in enumerate(reads) if close_up
    ]


def _photo_check(uploads, *, key: str) -> tuple[list, tuple[bytes, ...], SetCheck]:
    """Say which photos will help draw somebody, and why the others will not.

    Ollie, 21 December 2026: "there needs to be a better way of knowing whether
    the photo uploaded will help us build the drawn character". What is shown
    is the close-up the drawing is made from, so a wrong face, a hat over the
    eyes or somebody else's child is plain before anything is paid for.

    Returns the photos worth keeping, best first, their close-ups, and the
    answer for the set.
    """

    photos = [upload.getvalue() for upload in uploads]
    pick_keys = [
        f"{key}_who_{hashlib.sha256(photo).hexdigest()[:12]}" for photo in photos
    ]
    picked = [st.session_state.get(pick_key) for pick_key in pick_keys]
    reads = _look_over(
        _read_photos(photos, [place - 1 if place else None for place in picked])
    )

    for start in range(0, len(reads), _PHOTOS_PER_ROW):
        row = range(start, min(start + _PHOTOS_PER_ROW, len(reads)))
        for column, index in zip(st.columns(_PHOTOS_PER_ROW), row):
            check, close_up = reads[index]
            with column:
                if close_up is not None:
                    st.image(close_up, width="stretch")
                else:
                    st.caption(uploads[index].name)
                angle = _ANGLE_LABELS.get(check.angle, "")
                st.markdown(
                    _VERDICT_LABELS[check.verdict] + (f", {angle}" if angle else "")
                )
                for note in check.notes:
                    st.caption(note)
                if len(check.faces) > 1:
                    if not picked[index]:
                        # Two people drawn as one is nobody at all.
                        st.caption(
                            f":orange[{len(check.faces)} people are in this one. "
                            "Doodle has guessed the largest face.]"
                        )
                    st.segmented_control(
                        "Which one is them, counting from the left?",
                        list(range(1, len(check.faces) + 1)),
                        default=check.faces.index(check.face) + 1,
                        required=True,
                        key=pick_keys[index],
                    )

    checks = [check for check, _close_up in reads]
    verdict = check_set(checks)
    message = f"**{verdict.headline}** {verdict.advice}".strip()
    if verdict.ready:
        st.success(message, icon=":material/check:")
    else:
        st.warning(message, icon=":material/add_a_photo:")

    kept = _keep_the_best(reads)
    if 0 < len(kept) < len(reads):
        st.caption("The ones that won't help are left out of the drawing.")
    if not kept:
        return list(uploads), (), verdict
    return (
        [uploads[index] for index in kept],
        tuple(reads[index][1] for index in kept),
        verdict,
    )


def choose_photos(
    uploads, *, key: str, kind: str
) -> tuple[list, tuple[bytes, ...], SetCheck | None]:
    """Show the photos chosen for one character and what each one offers.

    Only a person's face can be judged this way, and only where the computer
    has a face detector. Otherwise the photos are shown as they are and a text
    model is asked where the face is, as before.
    """

    if kind == "person" and faces.can_find_faces() and 0 < len(uploads) <= MAX_PHOTOS:
        return _photo_check(uploads, key=key)
    _show_photo_set(uploads)
    return list(uploads), _face_close_ups_picker(uploads, key=key), None


def likeness_on_file(
    character,
) -> tuple[tuple[bytes, ...], tuple[bytes, ...], SetCheck | None]:
    """A saved character's photos and close-ups, cut again if they are bad.

    Close-ups saved before 21 December 2026 were cut where a text model
    guessed the face was, and one of Aria's shows her dress.
    """

    photos = load_character_photos(character.id)
    close_ups = load_character_faces(character.id)
    if character.kind != "person" or not faces.can_find_faces():
        return photos, close_ups, None

    def shows_a_face(check: PhotoCheck | None) -> bool:
        return (
            check is not None
            and check.helps
            and check.face is not None
            and check.face.bottom - check.face.top > 0.3
        )

    # Read as they are: these are close-ups already, cut from the right person.
    reads = [(_read_one_photo(face, None)[0], face) for face in close_ups]
    if not reads or not all(shows_a_face(check) for check, _face in reads):
        reads = _read_photos(list(photos), [None] * len(photos))
    reads = _look_over(reads)
    kept = _keep_the_best(reads)
    verdict = check_set([check for check, _close_up in reads])
    if verdict.strong and character.photos == "weak":
        # A close-up is enlarged, so a face too small in its photo no longer
        # looks it. What the photos themselves showed stands until they change.
        verdict = replace(verdict, strong=False, advice=character.photo_advice)
    return photos, tuple(reads[index][1] for index in kept) or close_ups, verdict


def pictures_on_file(character) -> tuple[bytes, ...]:
    """What to show a model of somebody saved: close-ups for a person, because
    the photo may hold the whole family, and the photos of anything else."""

    photos, close_ups, _verdict = likeness_on_file(character)
    if character.kind == "person" and faces.can_find_faces() and close_ups:
        return close_ups
    return photos


def photos_or_drawing(name: str, *, good: bool, advice: str) -> str:
    """What to do about a drawing that does not look like somebody.

    Ollie, 21 December 2026: "how does the user know if the issue is with the
    photo or with the model".
    """

    if good:
        return (
            f"**The photos are good enough.** If this isn't {name}, the drawing is "
            "at fault, so say what is wrong or draw it again."
        )
    return (
        f"**The photos are the weak point.** {advice} Drawing {name} again from the "
        "same photos won't get much closer."
    )


_CLOSE_UP_ROOM = {"Tighter": 0.75, "As found": 1.0, "Looser": 1.4}


def _face_close_ups_picker(uploads, *, key: str) -> tuple[bytes, ...]:
    """Find the face in every photo and offer a close-up of each.

    Ollie, 2 December 2026: crop to head and shoulders automatically, with a
    way to adjust it, and from every photo, not only the first. The faces are
    found in one request by the same vision model that describes the photos,
    because no face-detection library is installed. Each close-up is cut from
    its full-size upload, so the face keeps every pixel the phone gave it. A
    photo whose face is not found gets no close-up; with none found there is
    nothing to show, and the portrait is drawn from the photos alone.
    """

    if not uploads or len(uploads) > MAX_PHOTOS:
        return ()
    provider_id, spec, api_key = service_in_use()
    if not (api_key and spec.text_model):
        return ()

    originals = [upload.getvalue() for upload in uploads]
    digest = hashlib.sha256(
        b"".join(hashlib.sha256(original).digest() for original in originals)
    ).hexdigest()
    found = st.session_state.get(f"{key}_found")
    if not found or found[0] != digest:
        forget_shown_problems()
        try:
            # The shrunk copies: a box is in fractions of its picture, so it
            # fits the full-size original just as well, and a 34 MB phone PNG
            # would otherwise be sent whole just to be measured.
            boxes = appearance.locate_faces(
                [_prepared_photo(original) for original in originals],
                provider_id=provider_id,
                api_key=api_key,
            )
        except (ValueError, GeneratorError) as exc:
            boxes = [None] * len(originals)
            model_watch.record_problem(
                "close-ups",
                "No close-up of the face was cut from the photos, so the portrait may "
                "be less like them.",
                exc,
                provider_id,
            )
        found = (digest, tuple(boxes))
        st.session_state[f"{key}_found"] = found
    pairs = [(original, box) for original, box in zip(originals, found[1]) if box]
    if not pairs:
        return ()

    choice = st.segmented_control(
        "Face close-ups",
        [*_CLOSE_UP_ROOM, "Don't use"],
        default="As found",
        required=True,
        key=key,
        help=(
            "Their portrait copies the face from these close-ups and their "
            "hair, build and colouring from the full photos. Make them tighter "
            "or looser if a head is cut off or lost in the background."
        ),
    )
    if choice == "Don't use":
        return ()
    room = _CLOSE_UP_ROOM[choice]
    close_ups: list[bytes] = []
    for original, box in pairs:
        try:
            close_ups.append(_cut_close_up(original, box, room))
        except ValueError:
            continue
    for column, close_up in zip(st.columns(MAX_PHOTOS + 2), close_ups):
        column.image(close_up, width="stretch")
    if len(pairs) < len(originals):
        st.caption(
            f"No face was found in {len(originals) - len(pairs)} of the photos, "
            "so those are used whole."
        )
    return tuple(close_ups)


def prepared_photos(uploads) -> tuple[bytes, ...]:
    """Every chosen photo, stripped and sized, or a plain refusal of too many."""

    if len(uploads) > MAX_PHOTOS:
        raise ValueError(
            f"Choose up to six photos of one person. You chose {len(uploads)}."
        )
    return tuple(_prepared_photo(upload.getvalue()) for upload in uploads)


# Cached because every click on the form reruns the script, and shrinking or
# cropping a 34 MB phone PNG each time made the form crawl.
@st.cache_data(max_entries=12, show_spinner=False)
def _prepared_photo(photo: bytes) -> bytes:
    return prepare_photo(photo)


@st.cache_data(max_entries=12, show_spinner=False)
def _cut_close_up(photo: bytes, box: tuple[float, ...], room: float) -> bytes:
    return face_close_up(photo, box, room=room)


def _show_photo_set(uploads) -> None:
    """Show every chosen photo, so it is plain that all of them are used.

    Ollie, 2 December 2026: with three photos chosen, the screen showed only
    the close-up of the first, which read as the other two being ignored.
    Small photos get one quiet line rather than a yellow warning each: his
    480 × 640 photos of Aria had her face clear and large enough to draw,
    and three warnings made a usable set look broken. The size of the photo
    says little about the size of the face in it.
    """

    if not uploads:
        return
    # Shown from the very copies the drawing is sent, at full width in narrow
    # columns, so opening one full screen shows exactly what the AI receives.
    # A fixed pixel width had Streamlit shrink them to thumbnails, and Ollie
    # could not tell whether the model was sent those (2 December 2026).
    for column, upload in zip(st.columns(MAX_PHOTOS + 2), uploads):
        with column:
            try:
                column.image(_prepared_photo(upload.getvalue()), width="stretch")
            except ValueError:
                column.caption(f"{upload.name} could not be read.")
    note = (
        "All of these are used for the drawing."
        if len(uploads) > 1
        else "This photo is used for the drawing."
    )
    note += (
        f" Each is sent at up to {MAX_PHOTO_EDGE_PX:,} pixels on its long side,"
        " and the face close-up below is cut from the full-size original."
    )
    sizes = [photo_size(upload.getvalue()) for upload in uploads]
    if any(size and max(size) < SMALL_PHOTO_EDGE_PX for size in sizes):
        note += (
            " Some are small, which is fine when the face is clear; a larger "
            "photo gives the drawing a little more detail."
        )
    st.caption(note)
