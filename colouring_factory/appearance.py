from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .generators import GOOGLE_ENDPOINT, GeneratorError, ask_text_model, mime_for
from .providers import get_provider

# What actually gets asked for, once, when a character is added: a plain,
# respectful description a person would give a friend drawing them, not a
# system logging attributes. Everything downstream — the line art and the
# colour suggestion alike — reads this one sentence rather than the photo.
_APPEARANCE_INSTRUCTION = (
    "Look at the attached photograph and describe, in one or two plain, "
    "factual sentences, what this person or thing actually looks like: "
    "hair colour and texture, eye colour, skin tone, and any other feature "
    "that would matter to someone drawing and colouring a picture of them "
    "— glasses, freckles, or a toy's worn patches and ribbon colour. Leave "
    "out a person's clothes: they change from day to day, and each picture "
    "dresses them for its own scene. Write the way a person would describe a friend to "
    "someone drawing them, not the way a system logs attributes. Reply "
    "with only the description, nothing else."
)

# Read before the instruction above when there is more than one photo, so the
# model treats them as one subject seen several times rather than describing
# the first and ignoring the rest, or describing three different people.
_SEVERAL_PHOTOS_NOTE = (
    "The attached photographs all show the same person or thing, from different "
    "angles or on different days. Describe that one subject, trusting what the "
    "photographs agree on. "
)


def _instruction(photo_count: int) -> str:
    if photo_count > 1:
        return _SEVERAL_PHOTOS_NOTE + _APPEARANCE_INSTRUCTION.replace(
            "the attached photograph", "them"
        )
    return _APPEARANCE_INSTRUCTION


def _openai_vision_text(
    model: str, api_key: str, photos: Sequence[bytes], instruction: str
) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, timeout=60.0, max_retries=1)
    content: list[dict[str, Any]] = [
        {"type": "text", "text": instruction}
    ]
    for photo in photos:
        encoded = base64.b64encode(photo).decode("ascii")
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_for(photo)};base64,{encoded}"},
            }
        )
    completion = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": content}],
    )
    return str(completion.choices[0].message.content or "")


def _google_vision_text(
    model: str, api_key: str, photos: Sequence[bytes], instruction: str
) -> str:
    # The same endpoint and input shape refine_with_google already sends: a
    # text block followed by an image block, rather than the plain string
    # _google_text uses when there is no picture to attach.
    body = {
        "model": model,
        "input": [
            {"type": "text", "text": instruction},
            *(
                {
                    "type": "image",
                    "mime_type": mime_for(photo),
                    "data": base64.b64encode(photo).decode("ascii"),
                }
                for photo in photos
            ),
        ],
    }
    request = Request(
        GOOGLE_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    for step in payload.get("steps") or ():
        for block in step.get("content") or ():
            if isinstance(block, dict) and block.get("type") == "text":
                return str(block.get("text", ""))
    return ""


def describe_appearance(
    photo: bytes,
    *,
    provider_id: str,
    api_key: str,
    more_photos: Sequence[bytes] = (),
) -> str:
    """Ask the connected provider what this person or thing actually looks like.

    One call, made when a character is added, so the colouring a photograph
    could have carried survives into the black-and-white portrait's prompt
    and, later, into the finished colour suggestion. Recraft has no text
    model at all, so it is refused here the same way written_briefs refuses
    it for scene planning, rather than being asked and failing lower down.
    """

    if not photo or not all(more_photos):
        raise ValueError("A photograph is required.")
    photos = (photo, *more_photos)
    spec = _vision_provider(provider_id, api_key)

    description = _ask_about_photos(
        spec, api_key, photos, _instruction(len(photos)), "describe"
    ).strip()
    if not description:
        raise GeneratorError(
            f"{spec.label} returned no description.", code="appearance_failed"
        )
    return description


def _vision_provider(provider_id: str, api_key: str):
    spec = get_provider(provider_id)
    if not spec.text_model:
        raise GeneratorError(f"{spec.label} has no text model.", code="no_text_model")
    if not api_key.strip():
        raise GeneratorError(f"{spec.label} is not connected.", code="missing_key")
    return spec


def _ask_about_photos(
    spec, api_key: str, photos: Sequence[bytes], instruction: str, verb: str
) -> str:
    try:
        # Named here, not held in a variable, so each is looked up when called.
        if spec.id == "google":
            return ask_text_model(
                spec,
                lambda model: _google_vision_text(
                    model, api_key.strip(), photos, instruction
                ),
            )
        return ask_text_model(
            spec,
            lambda model: _openai_vision_text(
                model, api_key.strip(), photos, instruction
            ),
        )
    except GeneratorError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise GeneratorError(
            f"Could not reach {spec.label} to {verb} the photograph.",
            code="network",
        ) from exc
    except Exception as exc:
        raise GeneratorError(
            f"{spec.label} could not {verb} the photograph: {exc}",
            code="appearance_failed",
        ) from exc


# Asked once, of the first photo, when photos are chosen: no face-detection
# library is installed, and the vision model that describes the photos can say
# where the face is well enough for a head-and-shoulders crop. The face alone,
# not the head and hair: tried on Ollie's three characters on 2 December 2026,
# a head-and-hair box came back about twice the head's real size (half the
# picture wide for Ollie), so the crop barely zoomed in. The face box was
# close to the real face, and the crop adds the hair and shoulders around it.
_LOCATE_FACE_INSTRUCTION = (
    "Find the main person's face in the attached photograph: from the top of "
    "the forehead to the bottom of the chin, and from one cheek to the other, "
    "not their hair, ears or neck. Reply with only a JSON object giving a tight "
    "box around it as fractions of the picture's width and height, measured "
    'from the top-left corner: {"left": 0.0, "top": 0.0, "right": 0.0, '
    '"bottom": 0.0}. If there is no face to find, reply {"found": false}.'
)


_SEVERAL_FACES_INSTRUCTION = (
    "The {count} attached photographs all show the same person. In each one, "
    "find their face: from the top of the forehead to the bottom of the chin, "
    "and from one cheek to the other, not their hair, ears or neck. Reply with "
    'only a JSON object, {{"faces": [...]}}, holding one entry per photograph '
    "in the order they are attached: a tight box around the face as fractions "
    "of that picture's width and height, measured from its top-left corner, "
    '{{"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}}, or '
    '{{"found": false}} for a photograph with no face to find.'
)

Box = tuple[float, float, float, float]


def _box(entry: object) -> Box | None:
    try:
        box = tuple(float(entry[side]) for side in ("left", "top", "right", "bottom"))
    except (ValueError, TypeError, KeyError):
        return None
    left, top, right, bottom = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        return None
    return box


def locate_faces(
    photos: Sequence[bytes], *, provider_id: str, api_key: str
) -> list[Box | None]:
    """Where the face is in each photo, as (left, top, right, bottom) fractions.

    One request for every photo (Ollie, 2 December 2026: a close-up from the
    first photo alone wasted the other two). An entry is None when its part
    of the reply cannot be used; the close-ups are an extra, so the portrait
    is then drawn from the photos alone, as before.
    """

    if not photos or not all(photos):
        raise ValueError("A photograph is required.")
    spec = _vision_provider(provider_id, api_key)
    instruction = (
        _LOCATE_FACE_INSTRUCTION
        if len(photos) == 1
        else _SEVERAL_FACES_INSTRUCTION.format(count=len(photos))
    )
    reply = _ask_about_photos(spec, api_key, tuple(photos), instruction, "read")

    nothing: list[Box | None] = [None] * len(photos)
    start, end = reply.find("{"), reply.rfind("}")
    try:
        payload = json.loads(reply[start : end + 1]) if start >= 0 else None
    except ValueError:
        return nothing
    if not isinstance(payload, dict):
        return nothing
    entries = payload.get("faces")
    if entries is None and len(photos) == 1:
        entries = [payload]
    # Boxes that cannot be matched to photos one for one are not trusted.
    if not isinstance(entries, list) or len(entries) != len(photos):
        return nothing
    return [_box(entry) for entry in entries]


# Ollie, 21 December 2026: "what if theres multiple people in the shot? what if
# the subject is far away or with a huge distraction?" Distance and blur are
# measured in photo_check.py. What is across a face, and whose face it is, has
# to be looked at.
_IN_THE_WAY_INSTRUCTION = (
    "An artist will draw one person's portrait from the attached close-up "
    "photographs ({count} of them), numbered from 1 in the order attached. For "
    "each one, look at the largest face and say whether anything stops the "
    "artist seeing its real shape and features: sunglasses, a hat or hair over "
    "the eyes, a hand, food, a toy, a mask, another person, face paint, a phone "
    "filter, or hard shadow or glare across it. Ordinary glasses, a beard, "
    "everyday make-up, any expression, and a hat that leaves the face clear are "
    "all fine and count as no.\n"
    'Reply with only a JSON object: {{"photographs": [{{"hidden": "no", "by": '
    '""}}], "somebody_else": []}}. Give one entry per photograph, in order. '
    '"hidden" is "no", "partly" when some of the face is lost but the eyes and '
    'most of it can be seen, or "mostly" when the eyes or most of the face '
    'cannot be seen as they really are. "by" names what is in the way in a few '
    'plain words, such as "sunglasses" or "a hand over the mouth". '
    '"somebody_else" lists the numbers of any photographs that plainly show a '
    "different person from the others, such as an adult among pictures of a "
    "child. A different day, haircut, light or expression is not a different "
    "person."
)


@dataclass(frozen=True)
class InTheWay:
    """What a look at one close-up found between the artist and the face."""

    hidden: str = "no"
    by: str = ""
    somebody_else: bool = False


def whats_in_the_way(
    close_ups: Sequence[bytes], *, provider_id: str, api_key: str
) -> list[InTheWay]:
    """Look at each close-up for anything measurements cannot see. One request
    for all of them. Raises GeneratorError when no usable answer comes back:
    calling a face clear that nobody has looked at is the fault this exists to
    prevent."""

    if not close_ups or not all(close_ups):
        raise ValueError("A photograph is required.")
    spec = _vision_provider(provider_id, api_key)
    reply = _ask_about_photos(
        spec,
        api_key,
        tuple(close_ups),
        _IN_THE_WAY_INSTRUCTION.format(count=len(close_ups)),
        "check",
    )
    try:
        payload = json.loads(reply[reply.find("{") : reply.rfind("}") + 1])
        entries = payload["photographs"]
        others = {int(number) for number in payload.get("somebody_else") or ()}
        found = [
            InTheWay(
                hidden=str(entry["hidden"]).strip().lower(),
                by=str(entry.get("by") or "").strip().rstrip("."),
                somebody_else=number in others,
            )
            for number, entry in enumerate(entries, start=1)
        ]
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise GeneratorError(
            f"{spec.label} gave no clear answer about the photographs.",
            code="appearance_failed",
        ) from exc
    if len(found) != len(close_ups):
        raise GeneratorError(
            f"{spec.label} did not answer about every photograph.",
            code="appearance_failed",
        )
    return found


def locate_face(photo: bytes, *, provider_id: str, api_key: str) -> Box | None:
    return locate_faces([photo], provider_id=provider_id, api_key=api_key)[0]
