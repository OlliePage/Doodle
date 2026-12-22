"""Whether a photo will help draw somebody, judged on their face.

The faces are planted rather than found: Apple's detector runs only on a Mac,
and what is being tested is what Doodle concludes from the measurements.
"""

from __future__ import annotations

from io import BytesIO

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from colouring_factory import photo_check
from colouring_factory.appearance import InTheWay
from colouring_factory.faces import Face
from colouring_factory.photo_check import (
    GREAT,
    NO_HELP,
    USABLE,
    PhotoCheck,
    best_first,
    check_photo,
    check_set,
    read_photo,
    with_a_look,
)
from colouring_factory.photos import head_close_up


def _png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _picture(width: int = 900, height: int = 1200, *, blur: float = 0) -> Image.Image:
    """Eyes, a nose and a mouth where FRONT says the face is."""

    image = Image.new("RGB", (width, height), (190, 160, 140))
    draw = ImageDraw.Draw(image)
    for x in (400, 500):
        draw.ellipse((x - 20, 460, x + 20, 490), fill=(40, 30, 30))
    draw.line((450, 500, 450, 580), fill=(90, 60, 50), width=6)
    draw.rectangle((400, 620, 500, 640), fill=(120, 40, 40))
    return image.filter(ImageFilter.GaussianBlur(blur)) if blur else image


FRONT = Face(0.35, 0.3, 0.65, 0.6, quality=0.6, eyes=((0.43, 0.4), (0.57, 0.4)))


def _planted(monkeypatch, *faces: Face) -> None:
    monkeypatch.setattr(photo_check, "find_faces", lambda photo: list(faces))


def test_a_clear_close_face_is_great(monkeypatch) -> None:
    _planted(monkeypatch, FRONT)

    check = check_photo(_png(_picture()))

    assert (check.verdict, check.notes, check.angle) == (GREAT, (), "front")


def test_a_big_photo_of_a_tiny_face_does_not_help(monkeypatch) -> None:
    """The old check passed this: it looked at the size of the file."""

    _planted(monkeypatch, Face(0.5, 0.5, 0.515, 0.52))

    check = check_photo(_png(_picture(3000, 4000)))

    assert check.verdict == NO_HELP
    assert "80 pixels tall" in check.notes[0]


@pytest.mark.parametrize(
    ("picture", "word"),
    [
        (_picture(blur=8), "blurred"),
        (_picture(blur=30), "blurred"),
        (_picture().point(lambda value: value // 8), "dark"),
        (_picture().point(lambda value: 238 + value // 16), "washed out"),
    ],
)
def test_a_spoiled_face_is_refused_and_says_why(monkeypatch, picture, word) -> None:
    _planted(monkeypatch, FRONT)

    check = check_photo(_png(picture))

    assert check.verdict == NO_HELP
    assert word in check.notes[0]


def test_a_cropped_head_is_usable_with_a_note(monkeypatch) -> None:
    _planted(monkeypatch, Face(0.3, 0.02, 0.7, 0.4))

    check = check_photo(_png(_picture()))

    assert check.verdict == USABLE
    assert "top of their head" in check.notes[0]


def test_a_photo_with_no_face_does_not_help(monkeypatch) -> None:
    _planted(monkeypatch)

    assert check_photo(_png(_picture())).verdict == NO_HELP


def test_the_parent_can_say_which_person_it_is(monkeypatch) -> None:
    big_on_the_right = Face(0.6, 0.3, 0.9, 0.6)
    small_on_the_left = Face(0.1, 0.3, 0.3, 0.5)
    _planted(monkeypatch, big_on_the_right, small_on_the_left)
    photo = _png(_picture())

    assert check_photo(photo).face == big_on_the_right
    assert check_photo(photo, which=0).face == small_on_the_left


def test_no_detector_means_no_verdict_rather_than_a_bad_one(monkeypatch) -> None:
    monkeypatch.setattr(photo_check, "find_faces", lambda photo: None)

    assert read_photo(_png(_picture())) == (None, None)


def _check(verdict: str = GREAT, yaw: float = 0.0) -> PhotoCheck:
    return PhotoCheck(verdict, (), Face(0.3, 0.3, 0.6, 0.6, yaw=yaw))


def test_the_clearest_front_view_leads_and_bad_photos_are_left_out() -> None:
    checks = [_check(yaw=70), _check(NO_HELP), _check(USABLE), _check()]

    assert best_first(checks) == [3, 2, 0]


def test_a_set_needs_one_view_from_the_front() -> None:
    assert not check_set([_check(NO_HELP)]).ready
    assert not check_set([_check(yaw=70), _check(yaw=40)]).ready
    assert check_set([_check()]).ready


def test_a_set_of_fronts_asks_for_a_turned_head() -> None:
    assert "side" in check_set([_check(), _check()]).advice
    assert not check_set([_check(), _check(yaw=70)]).advice


def _with_eyes(tilt: int) -> bytes:
    """A white head on grey with two black eyes, the right one `tilt` lower."""

    image = Image.new("RGB", (1000, 1000), (128, 128, 128))
    image.paste("white", (400, 300, 600, 600))
    image.paste("black", (440, 390, 460, 410))
    image.paste("black", (540, 390 + tilt, 560, 410 + tilt))
    return _png(image)


def test_a_close_up_levels_the_eyes() -> None:
    close_up = Image.open(
        BytesIO(
            head_close_up(
                _with_eyes(40), (0.4, 0.3, 0.6, 0.6), ((0.45, 0.4), (0.55, 0.44))
            )
        )
    ).convert("L")

    dark = np.argwhere(np.asarray(close_up) < 40)
    left = dark[dark[:, 1] < dark[:, 1].mean()]
    right = dark[dark[:, 1] >= dark[:, 1].mean()]
    assert abs(left[:, 0].mean() - right[:, 0].mean()) < 6


def test_a_close_up_at_the_edge_is_padded_and_keeps_the_face_central() -> None:
    """Sliding the crop back inside the photo is how a child's stored close-up
    came to show her dress."""

    image = Image.new("RGB", (1000, 1000), (0, 0, 200))
    close_up = Image.open(
        BytesIO(head_close_up(_png(image), (0.0, 0.0, 0.2, 0.3)))
    ).convert("RGB")

    assert close_up.size == (1024, 1024)
    assert close_up.getpixel((512, 560)) == (0, 0, 200)
    assert close_up.getpixel((20, 20)) == (255, 255, 255)


def test_sunglasses_beat_a_perfect_measurement(monkeypatch) -> None:
    """A man in dark glasses measured as Great on 21 December 2026."""

    _planted(monkeypatch, FRONT)
    measured = check_photo(_png(_picture()))

    hidden = with_a_look(measured, InTheWay("mostly", "sunglasses"))
    partly = with_a_look(measured, InTheWay("partly", "a sandwich"))
    stranger = with_a_look(measured, InTheWay(somebody_else=True))

    assert measured.verdict == GREAT
    assert hidden.verdict == NO_HELP and "sunglasses" in hidden.notes[0]
    assert partly.verdict == USABLE and "a sandwich" in partly.notes[0]
    assert stranger.verdict == NO_HELP
    assert with_a_look(measured, InTheWay()) == measured


def test_only_a_great_front_view_clears_the_photos_of_blame() -> None:
    great = PhotoCheck(GREAT, (), FRONT)
    usable = PhotoCheck(USABLE, ("Their face is a little soft.",), FRONT)

    assert check_set([great]).strong
    assert check_set([usable, usable]).ready and not check_set([usable]).strong
    assert not check_set([PhotoCheck(NO_HELP, ("No face found.",))]).strong
