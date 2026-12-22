"""Whether a photograph will help draw a true likeness, and why not.

The only check used to be the size of the file, which says little about the
face in it: a 12-megapixel photo of a beach holds a worse likeness than a small
one of a face. These verdicts are about the face. The limits were set on 21
December 2026 by spoiling five good photographs (a child, two adults, light and
dark skin) with blur, darkness and shrinking, and reading where the measurements
parted: clear faces scored 0.50 to 0.82 for sharpness and blurred ones 0.04 to
0.08.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image

from .appearance import InTheWay
from .faces import Face, find_faces
from .photos import head_close_up, upright_rgb

GREAT = "Great"
USABLE = "Usable"
NO_HELP = "Won't help"
_ORDER = (GREAT, USABLE, NO_HELP)

# Height of the face, eyebrows to chin, in the photograph as it was uploaded.
_CLEAR_FACE_PX = 180
_SMALLEST_FACE_PX = 90
_BLURRED = 0.15
_SOFT = 0.3
_TOO_DARK = 40
_WASHED_OUT = 235
_POOR_QUALITY = 0.3

# How far a head can turn and still show both sides of the face.
_FRONT_DEGREES = 25
_SIDE_DEGREES = 60
_TIPPED_DEGREES = 28


@dataclass(frozen=True)
class PhotoCheck:
    verdict: str
    # Empty when nothing is wrong. Each one says what to do about it.
    notes: tuple[str, ...]
    # Whose face this check is about, and everyone found, from left to right.
    face: Face | None = None
    faces: tuple[Face, ...] = ()

    @property
    def helps(self) -> bool:
        return self.verdict != NO_HELP

    @property
    def angle(self) -> str:
        if self.face is None:
            return ""
        turned = abs(self.face.yaw)
        if turned <= _FRONT_DEGREES:
            return "front"
        return "side" if turned >= _SIDE_DEGREES else "part turned"


@dataclass(frozen=True)
class SetCheck:
    ready: bool
    headline: str
    advice: str = ""
    # Good enough that a poor likeness is the drawing's fault, not theirs. This
    # is what tells somebody whether to draw again or find a better photo.
    strong: bool = False


def _measure(image: Image.Image, face: Face) -> tuple[float, float]:
    """How sharp the face is, whatever its size or contrast, and how light."""

    width, height = image.size
    grey = image.crop(
        (
            round(max(face.left, 0) * width),
            round(max(face.top, 0) * height),
            round(min(face.right, 1) * width),
            round(min(face.bottom, 1) * height),
        )
    ).convert("L")
    # Shrunk in floating point. Rounded back to whole greys, a badly blurred
    # face has so little contrast left that the rounding itself reads as detail.
    pixels = np.asarray(grey.convert("F").resize((128, 128), Image.LANCZOS))
    edges = (
        pixels[:-2, 1:-1]
        + pixels[2:, 1:-1]
        + pixels[1:-1, :-2]
        + pixels[1:-1, 2:]
        - 4 * pixels[1:-1, 1:-1]
    )
    return float(edges.std() / max(pixels.std(), 1.0)), float(pixels.mean())


def check_photo(
    photo: bytes | Image.Image, *, which: int | None = None
) -> PhotoCheck | None:
    """The verdict on one photograph, or None where faces cannot be measured.

    `which` picks a face by its place from the left when there are several;
    without it the largest is taken to be the person meant.
    """

    image = upright_rgb(photo)
    found = find_faces(image)
    if found is None:
        return None
    if not found:
        return PhotoCheck(
            NO_HELP,
            ("No face found. Choose one where their face is clear and uncovered.",),
        )
    in_order = tuple(sorted(found, key=lambda face: face.left))
    face = (
        in_order[which]
        if which is not None and 0 <= which < len(in_order)
        else found[0]
    )

    face_px = (face.bottom - face.top) * image.height
    sharpness, light = _measure(image, face)

    fatal: list[str] = []
    minor: list[str] = []
    # Smallness first: a tiny face also measures as soft and poor, and only one
    # of those is something a parent can act on.
    if face_px < _SMALLEST_FACE_PX:
        fatal.append(
            f"Their face is only {round(face_px)} pixels tall. Use a closer photo, "
            "or the full-size original."
        )
    elif sharpness < _BLURRED:
        fatal.append("Their face is blurred. Use one where the eyes are sharp.")
    elif light < _TOO_DARK:
        fatal.append("Their face is too dark. Use one taken in daylight.")
    elif light > _WASHED_OUT:
        fatal.append("Their face is washed out. Use one out of direct flash or sun.")
    elif min(face.left, face.top) < -0.01 or max(face.right, face.bottom) > 1.01:
        fatal.append("Their face runs off the edge of the photo.")
    elif face.quality < _POOR_QUALITY:
        fatal.append("Their face is hard to make out. Use a clearer photo.")
    else:
        if face_px < _CLEAR_FACE_PX:
            minor.append("Their face is a little small. A closer photo shows more.")
        elif sharpness < _SOFT:
            minor.append("Their face is a little soft.")
        if face.top - (face.bottom - face.top) * 0.38 < 0:
            minor.append("The top of their head is cut off.")
        if abs(face.pitch) > _TIPPED_DEGREES:
            minor.append(
                "Their head is tipped "
                + ("down." if face.pitch > 0 else "back.")
                + " One at eye level shows their real face shape."
            )
    verdict = NO_HELP if fatal else USABLE if minor else GREAT
    return PhotoCheck(verdict, tuple(fatal or minor), face, in_order)


def with_a_look(check: PhotoCheck, seen: InTheWay) -> PhotoCheck:
    """The measured verdict, corrected by what a look at the face found.

    A man in dark sunglasses measures as a sharp, close, well-lit face.
    """

    if seen.somebody_else:
        return replace(
            check,
            verdict=NO_HELP,
            notes=(
                "This looks like somebody else than the other photos. Pick the "
                "right person, or leave it out.",
            ),
        )
    if seen.hidden not in ("partly", "mostly"):
        return check
    note = (
        f"In the way: {seen.by or 'something across their face'}. Use one with "
        "nothing over their face."
    )
    if seen.hidden == "mostly":
        return replace(check, verdict=NO_HELP, notes=(note,))
    return replace(
        check,
        verdict=NO_HELP if check.verdict == NO_HELP else USABLE,
        notes=(note, *check.notes),
    )


def read_photo(
    photo: bytes, *, which: int | None = None
) -> tuple[PhotoCheck | None, bytes | None]:
    """The verdict, and the close-up a drawing would be made from."""

    image = upright_rgb(photo)
    check = check_photo(image, which=which)
    if check is None or check.face is None:
        return check, None
    return check, head_close_up(image, check.face.box, check.face.eyes)


def best_first(checks: Sequence[PhotoCheck | None]) -> list[int]:
    """The order to hand photographs to the drawing, by position: the clearest
    front view leads, and any that would mislead it are left out."""

    def rank(position: int) -> tuple:
        check = checks[position]
        size = check.face.bottom - check.face.top if check.face else 0
        return (check.angle != "front", _ORDER.index(check.verdict), -size)

    helping = [i for i, check in enumerate(checks) if check and check.helps]
    return sorted(helping, key=rank)


def check_set(checks: Sequence[PhotoCheck]) -> SetCheck:
    """One answer for the whole set: will these make a drawing that is them?"""

    helping = [check for check in checks if check.helps]
    if not helping:
        return SetCheck(
            False,
            "These photos won't make a drawing that looks like them.",
            "Add one clear, close photo of their face, looking towards the camera.",
        )
    fronts = [check for check in helping if check.angle == "front"]
    if not fronts:
        return SetCheck(
            False,
            "Doodle can't see their face from the front yet.",
            "Add one photo where they look towards the camera.",
        )
    if not any(check.verdict == GREAT for check in fronts):
        return SetCheck(
            True,
            "This will do." if len(helping) == 1 else "These will do.",
            "A clear, close photo from the front, with nothing in the way, would "
            "help most.",
        )
    if len(helping) == 1:
        return SetCheck(
            True,
            "This is enough to start.",
            "One or two more, from another angle or with another expression, "
            "bring the drawing closer to them.",
            strong=True,
        )
    return SetCheck(
        True,
        "These will make a good likeness.",
        ""
        if any(check.angle != "front" for check in helping)
        else "A photo with their head turned to the side would help next: "
        "until then Doodle works out their profile for itself.",
        strong=True,
    )
