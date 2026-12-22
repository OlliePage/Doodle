from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from itertools import zip_longest
from typing import Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .generators import GOOGLE_ENDPOINT, GeneratorError
from .model_watch import ask_text, record_problem
from .models import GeneratedArtwork
from .providers import get_provider

VARIATION_AXES: dict[str, tuple[str, ...]] = {
    "moment": (
        "the busiest moment of the action",
        "the quiet moment just before it begins",
        "the moment just after it is finished",
        "an unexpected small mishap in the middle of it",
    ),
    "framing": (
        "a wide view showing the whole scene",
        "a close view of the main character's face and hands",
        "a low view looking up at the subject",
        "a side view showing the whole body in profile",
    ),
    "setting": (
        "outdoors on a sunny day",
        "indoors in a cosy room",
        "in a garden with simple large plants",
        "beside water, with simple wide ripples",
    ),
    "mood": (
        "cheerful and energetic",
        "calm and sleepy",
        "proud and pleased",
        "surprised and curious",
    ),
}

_AXIS_ORDER = ("moment", "framing", "setting", "mood")


def axis_briefs(concept: str, count: int) -> tuple[str, ...]:
    """Compose distinct scene briefs by varying four axes independently.

    Each axis advances by a different stride so that four briefs never repeat a
    combination, and a request for fewer alternatives is a prefix of a request
    for more — pressing "another" must not reshuffle pictures already seen.
    """

    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")
    if count < 1 or count > 4:
        raise ValueError("Between one and four alternatives can be produced.")

    strides = (1, 3, 2, 3)
    offset = sum(ord(character) for character in concept)

    briefs: list[str] = []
    for index in range(count):
        parts = []
        for axis_position, axis_name in enumerate(_AXIS_ORDER):
            values = VARIATION_AXES[axis_name]
            chosen = values[(offset + (index * strides[axis_position])) % len(values)]
            parts.append(chosen)
        moment, framing, setting, mood = parts
        briefs.append(
            f"{concept}, showing {moment}, drawn as {framing}, {setting}, feeling {mood}."
        )
    return tuple(briefs)


_BRIEF_INSTRUCTION = (
    "You plan children's colouring-book pictures. Given one picture idea, write {count} "
    "different scenes that all show that idea. Each scene must differ from the others in the "
    "moment of the story it captures, the camera framing, the setting, and the mood. Never "
    "simply restate the idea. Keep each scene to one sentence a five-year-old could picture, "
    "with no colour words and no text or lettering in the scene, and never put the same "
    "character in one scene twice unless the idea asks for it.\n\n"
    "Picture idea: {concept}\n\n"
    "{cast}"
    'Reply with only a JSON array of exactly {count} strings, for example ["...", "..."].'
)


# Rob and Aria were ticked for "planting a tree together" and the alternatives
# starred a rabbit and a hedgehog: the idea named nobody, so the text model made
# somebody up.
_BRIEF_CAST = (
    "Already chosen, and in every scene: {cast}. Whoever the idea is about, it is "
    "about them, so call them by those names in each scene and never put anybody "
    "else in their place. Add others only where the idea asks for them.\n\n"
)


def _extract_json_array(text: str) -> list[str]:
    stripped = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.+?)\s*```", stripped, re.DOTALL)
    if fenced:
        stripped = fenced.group(1).strip()
    if not stripped.startswith("["):
        bracketed = re.search(r"\[.*\]", stripped, re.DOTALL)
        if not bracketed:
            raise GeneratorError(
                "The text model did not return a list of scenes.", code="brief_format"
            )
        stripped = bracketed.group(0)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise GeneratorError(
            "The text model returned unreadable scenes.", code="brief_format"
        ) from exc
    if not isinstance(parsed, list):
        raise GeneratorError(
            "The text model did not return a list of scenes.", code="brief_format"
        )
    return [str(item).strip() for item in parsed]


def _google_text(model: str, api_key: str, instruction: str) -> str:
    # A plain string rather than the block list used for image generation. The
    # Interactions API types `input` as "Content or array(Content) or
    # array(Step) or string", so both forms are valid; the string is the
    # documented shape for a plain text request.
    request = Request(
        GOOGLE_ENDPOINT,
        data=json.dumps({"model": model, "input": instruction}).encode("utf-8"),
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


def _openai_text(model: str, api_key: str, instruction: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, timeout=60.0, max_retries=1)
    completion = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": instruction}],
    )
    return str(completion.choices[0].message.content or "")


def written_briefs(
    concept: str,
    count: int,
    *,
    provider_id: str,
    api_key: str,
    cast: Sequence[str] = (),
) -> tuple[str, ...]:
    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")

    spec = get_provider(provider_id)
    if not spec.text_model:
        raise GeneratorError(f"{spec.label} has no text model.", code="no_text_model")
    if not api_key.strip():
        raise GeneratorError(f"{spec.label} is not connected.", code="missing_key")

    instruction = _BRIEF_INSTRUCTION.format(
        count=count,
        concept=concept,
        cast=_BRIEF_CAST.format(cast="; ".join(cast)) if cast else "",
    )
    try:
        ask = _google_text if spec.id == "google" else _openai_text
        reply = ask_text(spec, lambda model: ask(model, api_key.strip(), instruction))
    except GeneratorError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise GeneratorError(
            f"Could not reach {spec.label} to plan the scenes.", code="network"
        ) from exc
    except Exception as exc:
        raise GeneratorError(
            f"{spec.label} could not plan the scenes: {exc}", code="brief_failed"
        ) from exc

    briefs = _extract_json_array(reply)
    if len(briefs) != count or any(not brief for brief in briefs):
        raise GeneratorError(
            "The text model returned the wrong number of scenes.", code="brief_format"
        )

    normalised = {re.sub(r"[^a-z0-9]+", " ", brief.lower()).strip() for brief in briefs}
    if len(normalised) != count:
        raise GeneratorError("The text model repeated a scene.", code="brief_format")

    return tuple(briefs)


def build_variation_briefs(
    concept: str,
    count: int,
    *,
    provider_id: str,
    api_key: str,
    cast: Sequence[str] = (),
) -> tuple[str, ...]:
    """Return `count` distinct scene briefs, preferring a written plan.

    A weaker variation beats no picture at all, so every provider failure falls
    back to the deterministic axes rather than propagating.
    """

    concept = concept.strip()
    if not concept:
        raise ValueError("A picture idea is required.")
    if count < 1 or count > 4:
        raise ValueError("Between one and four alternatives can be produced.")
    if count == 1:
        return (concept,)

    try:
        return written_briefs(
            concept, count, provider_id=provider_id, api_key=api_key, cast=cast
        )
    except (GeneratorError, ValueError) as exc:
        record_problem(
            "alternatives",
            "The alternatives follow Doodle's own set variations, so they may look "
            "more alike.",
            exc,
            provider_id,
        )
        return axis_briefs(concept, count)


def split_pairing_results(
    artworks: Sequence[GeneratedArtwork | None], *, pairing: bool
) -> list[GeneratedArtwork]:
    """The children's pictures, each holding the grown-up sheet drawn from it.

    With pairing on, the pictures arrive scene by scene: the children's sheet,
    then its grown-up version, or None where that one could not be drawn. A
    batch stopped between the two leaves that last scene without one, never
    with another scene's.
    """

    if not pairing:
        return list(artworks)
    grown_up = [sheet.image_bytes if sheet else None for sheet in artworks[1::2]]
    return [
        replace(scene, grown_up=sheet)
        for scene, sheet in zip_longest(artworks[::2], grown_up)
    ]


# Ollie, 2 December 2026: when a scene's idea says nothing about faces, the
# image model fell back on the portrait's smile, or a mild pleasant look.
#
# Ollie, 22 December 2026, of Aria feeding the ducks: "she'd be dropping her food
# on the grass... There needs to be something there about logical rendering
# rather than just lifelike drawing". The drawing model had been told her face
# and nothing about where she stood, so she faced the viewer with the pond behind
# her and reached along the bank. It draws a sound scene when it is told one, so
# a text model works the scene out first. Telling the drawing model only that
# everything must make sense changed little, and a vision model shown that
# picture afterwards passed it ten times out of ten.
#
# Nothing here is about any particular scene, and nothing should be: it goes
# into every scene Doodle draws. One request covers every scene in a batch.
_STAGING_INSTRUCTION = (
    "You plan the pictures in a children's colouring book before an artist "
    "draws them, the way a film director places the actors and the camera. "
    "Each picture is {shape}. Work out each scene below in this order.\n\n"
    "The place: picture it from above. Where are the ground, water, walls, "
    "furniture and other main things, where do the edges between them run, where "
    "is everybody, and how big is each thing really beside the others?\n"
    "The action: follow it through as it would really happen. Whatever is held, "
    "dropped, poured, thrown, pushed, aimed or reached for must end up where it "
    "is meant to go. So whoever is doing it is close enough, has their whole "
    "body turned towards it and reaches straight at it, with their hands on the "
    "part that is really used. Vehicles, animals and tools point the way they "
    "are going or working. Everybody and everything stands on, leans against or "
    "hangs from something that would hold it, and really touches it.\n"
    "The view: put the camera where the action, what it is aimed at and the main "
    "character's face can all be seen, with the main character large in the "
    "picture. That is usually from the side or a little in front. If a face and "
    "the action pull different ways, move the camera; never bend the action to "
    "suit the view. People watch what they are doing, not the viewer, unless the "
    "scene says otherwise.\n\n"
    "If a scene is make-believe, such as an animal driving a bus or a castle in "
    "the clouds, that part is true and everything else still has to work. If a "
    "scene already says how something is, keep to what it says. Each character "
    "appears in a scene once, unless the scene itself asks for more.{style}\n\n"
    "Characters: {names}\n{everybody}\n"
    "Scenes:\n{scenes}\n\n"
    "Reply with only a JSON array of exactly {count} objects, one per scene in "
    "order, each with these three strings:\n"
    '"from_above": the place and the action, in two or three short sentences.\n'
    '"layout": the picture as the artist should draw it, in three to five plain '
    "sentences: what is on the left and right, nearer and further away, which "
    "way each body faces, what each busy hand does, what touches what, and "
    "exactly where anything falling, poured or thrown lands. Say only what is "
    "there, never what is not. Add nothing the scene does not need. Leave out hair, looks, clothes, "
    "colours and drawing style: the artist has those already.\n"
    '"faces": {faces}'
)

_FACES_WANTED = (
    "what each of the characters named above would be feeling at that moment and "
    "how it shows on their face: mouth, eyes, eyebrows and where they are "
    "looking, which has to agree with the layout. Be bold and specific, give "
    "different characters different reactions where it suits the scene, and "
    "keep it to one short sentence per character, starting with their name. If "
    "the scene already says how someone looks or feels, keep to what it says. "
    "If the scene needs anybody who is not named above, such as friends or a "
    "crowd, add who they are: for each one in the foreground a few words giving "
    "their age, hair colour, length and texture, face shape and build, all "
    "clearly different from one another and from how the characters look. Add "
    "nobody the scene does not call for."
)

_EVERYBODY = (
    "All of them are in every scene. A scene that does not name them is still "
    "about them: put each one in by name, with nobody else in their place.\n"
)

_SHAPES = {
    "A4 page": "an upright page",
    "Round badge": (
        "a square that will be cut into a circle, so everything that matters is "
        "close to the middle"
    ),
    "Flexible": "a square",
}

_UNPLANNED = (
    "Nobody worked out how the scene fits together, so things may be in odd "
    "places and the faces may look alike."
)


@dataclass(frozen=True)
class Staging:
    """What the artist is told about one scene besides the idea itself."""

    layout: str = ""
    faces: str = ""


def _staging_objects(reply: str) -> list[Staging]:
    payload = json.loads(reply[reply.index("[") : reply.rindex("]") + 1])
    staged = [
        Staging(
            layout=str(entry["layout"] or "").strip(),
            faces=str(entry.get("faces") or "").strip(),
        )
        for entry in payload
    ]
    if not all(staging.layout for staging in staged):
        raise ValueError("A scene came back without a layout.")
    return staged


def stage_scenes(
    scenes: Sequence[str],
    names: Sequence[str] = (),
    *,
    provider_id: str,
    api_key: str,
    looks: Sequence[str] = (),
    target: str = "A4 page",
    style_note: str = "",
) -> tuple[Staging, ...]:
    """Where everything is in each scene, and the faces of the named cast.

    Empty when the text model cannot be reached or answers badly: a drawing
    without this direction is still a drawing, so it never stops one.
    """

    nothing = tuple(Staging() for _ in scenes)
    spec = get_provider(provider_id)
    if not scenes or not spec.text_model or not api_key.strip():
        return nothing
    instruction = _STAGING_INSTRUCTION.format(
        shape=_SHAPES.get(target, _SHAPES["Flexible"]),
        style=f" {style_note.strip()}" if style_note.strip() else "",
        names="; ".join(
            f"{name} ({looks[index].strip()})"
            if index < len(looks) and looks[index].strip()
            else name
            for index, name in enumerate(names)
        )
        or "nobody named",
        scenes="\n".join(
            f"{index}. {scene.strip()}" for index, scene in enumerate(scenes, start=1)
        ),
        count=len(scenes),
        everybody=_EVERYBODY if names else "",
        faces=_FACES_WANTED if names else "an empty string.",
    )
    try:
        ask = _google_text if spec.id == "google" else _openai_text
        staged = _staging_objects(
            ask_text(spec, lambda model: ask(model, api_key.strip(), instruction))
        )
    except Exception as exc:
        record_problem("staging", _UNPLANNED, exc, provider_id)
        return nothing
    if len(staged) != len(scenes):
        record_problem("staging", _UNPLANNED, None, provider_id)
        return nothing
    return tuple(staged)
