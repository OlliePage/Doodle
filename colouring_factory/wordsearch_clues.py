from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from colouring_factory import generators
from colouring_factory.generators import GeneratorError
from colouring_factory.image_processing import normalise_line_art
from colouring_factory.model_watch import record_problem
from colouring_factory.models import ProcessingOptions
from colouring_factory.providers import get_provider
from colouring_factory.storage import data_root

# The same cleaning the result screen applies to a first drawing.
_CLEAN = ProcessingOptions(despeckle_size=3)
_MAX_AT_ONCE = 4


def clue_prompt(subject: str) -> str:
    return (
        f"A single {subject}, centred, as a simple colouring-book drawing for a young "
        "child. Thick, clean black outlines on a plain white background. No "
        "background scenery, no text or letters, no shading, no grey."
    )


def _slug(text: str) -> str:
    # Provider and model ids can hold slashes and colons; a word can hold
    # spaces or punctuation. All of them become one path component.
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "clue"


def _cache_path(subject: str, provider_id: str, model: str) -> Path:
    return (
        data_root()
        / "clue_cache"
        / _slug(provider_id)
        / _slug(model)
        / f"{_slug(subject)}.png"
    )


def clue_picture(subject: str, *, provider_id: str, model: str, api_key: str) -> bytes:
    path = _cache_path(subject, provider_id, model)
    if path.is_file():
        return path.read_bytes()

    spec = get_provider(provider_id)
    # Clues are drawn small on the sheet, so the cheapest quality will do.
    # Providers other than OpenAI ignore the argument.
    artworks = generators.generate_with_provider(
        provider_id=provider_id,
        api_key=api_key,
        prompts=[clue_prompt(subject)],
        model=model,
        size=spec.square_size,
        quality="low",
    )
    cleaned = normalise_line_art(artworks[0].image_bytes, _CLEAN)

    path.parent.mkdir(parents=True, exist_ok=True)
    # Written then renamed so a concurrent reader never sees half a PNG.
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(cleaned)
    temporary.replace(path)
    return cleaned


def clue_pictures(
    words: list[str],
    *,
    meanings: dict[str, str] | None = None,
    provider_id: str,
    model: str,
    api_key: str,
) -> dict[str, bytes | None]:
    """A picture for each word, drawn and kept by what the word means.

    Kept by spelling, the first MUMMY ever drawn was the picture for every
    later one, whichever kind the sheet was about.
    """

    faults: dict[str, Exception] = {}

    def draw(subject: str) -> bytes | None:
        try:
            return clue_picture(
                subject, provider_id=provider_id, model=model, api_key=api_key
            )
        except (GeneratorError, ValueError) as exc:
            # One missing picture must not stop the sheet being made.
            faults[subject] = exc
            return None

    subject_of = {word: (meanings or {}).get(word, word) for word in words}
    # Each once, so two words meaning the same are not both paid for.
    subjects = list(dict.fromkeys(subject_of.values()))
    with ThreadPoolExecutor(max_workers=_MAX_AT_ONCE) as pool:
        pictures = dict(zip(subjects, pool.map(draw, subjects)))
    if faults:
        missing = [word for word, subject in subject_of.items() if subject in faults]
        record_problem(
            "pictures",
            f"There is no picture for {', '.join(missing)}.",
            next(iter(faults.values())),
            provider_id,
        )
    return {word: pictures[subject] for word, subject in subject_of.items()}
