"""Making a word search: its settings, its words and its sheet."""

from __future__ import annotations

import random
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import streamlit as st

from colouring_factory import characters
from colouring_factory.characters import character_brief
from colouring_factory.generators import GeneratorError
from colouring_factory.storage import (
    change_settings,
    load_settings,
    record_doodle,
    update_doodle,
)
from colouring_factory.wordsearch import (
    WordSearchSettings,
    build_puzzle,
    parse_word_input,
    seed_that_fits,
    smallest_grid_that_fits,
)
from colouring_factory.wordsearch_clues import clue_pictures
from colouring_factory.wordsearch_pdf import create_wordsearch_pdf, preview_png
from colouring_factory.wordsearch_words import (
    meanings_for_sheet,
    title_for_sheet,
    words_for_topic,
)
from interface.artwork import clear_current_doodle, set_current_artwork
from interface.problems import forget_shown_problems
from interface.services import (
    Service,
    model_for,
    service_in_use,
)
from interface.word_search_settings import (
    grid_name,
    word_search_difficulty,
    word_search_orientation,
)


def set_out_word_sheet(sheet: dict, orientation: str) -> None:
    """Put the sheet's puzzle on the page, replacing any earlier layout.

    Separate from making the puzzle, so that turning the page keeps the same
    grid and the same pictures.
    """

    def laid_out(*, answers: bool) -> bytes:
        return create_wordsearch_pdf(
            sheet["puzzle"],
            title=sheet["title"],
            clues=sheet["clues"],
            show_pictures=sheet["pictures"],
            answers=answers,
            landscape=orientation == "Landscape",
        )

    pdf = laid_out(answers=True)
    sheet.update(
        orientation=orientation,
        pdf=pdf,
        pdf_puzzle_only=laid_out(answers=False),
        preview=preview_png(pdf),
        answers=preview_png(pdf, page=1),
    )


def _word_meanings(words: list[tuple[str, str]], topic: str) -> dict[str, str] | None:
    """What each word means on this sheet, or None if that is not known."""

    service = service_in_use()
    shown = [display for display, _letters in words]
    # Only the characters on this sheet: a child's description has no business
    # in a question about pyramids.
    on_the_sheet = {word.strip().lower() for word in shown}
    return meanings_for_sheet(
        shown,
        topic=topic,
        people=[
            f"{c.name} ({c.kind}). {c.appearance} {character_brief(c)}".strip()
            for c in characters.list_characters()
            if c.name.strip().lower() in on_the_sheet
        ],
        provider_id=service.id,
        api_key=service.key,
    )


def _build_word_sheet(
    words: list[tuple[str, str]],
    settings_dict: dict,
    seed: int,
    title: str,
    pictures: bool,
    meanings: dict[str, str] | None,
) -> dict:
    """Everything the result screen shows, built from its ingredients.

    Free of Streamlit calls so that both a fresh sheet and one reopened from
    History come through here; the pictures come back from the disk cache.
    """

    settings = WordSearchSettings.from_dict(settings_dict)
    puzzle = build_puzzle(words, settings, seed)
    service = service_in_use()
    saved = load_settings()
    model = model_for(service.id, service.spec, saved)
    clues: dict[str, bytes | None] = {}
    if pictures and puzzle.placements:
        clues = clue_pictures(
            [p.word for p in puzzle.placements],
            meanings=meanings,
            provider_id=service.id,
            model=model,
            api_key=service.key,
        )
    sheet = {
        "words": [tuple(w) for w in words],
        "settings": settings.to_dict(),
        "seed": seed,
        "title": title,
        "pictures": pictures,
        "meanings": meanings,
        "model": model,
        "puzzle": puzzle,
        "clues": clues,
        "pictures_failed": bool(
            pictures and puzzle.placements and not any(clues.values())
        ),
    }
    set_out_word_sheet(sheet, word_search_orientation(saved))
    return sheet


def _word_sheet_metadata(sheet: dict) -> dict:
    metadata = {
        "kind": "wordsearch",
        "source": "Word search",
        "model": sheet["model"] if sheet["pictures"] else "",
        "concept": sheet["title"],
        "words": [list(w) for w in sheet["words"]],
        "settings": sheet["settings"],
        "seed": sheet["seed"],
        "pictures": sheet["pictures"],
    }
    # Left out when unknown, so that opening the sheet later asks again.
    if sheet["meanings"] is not None:
        metadata["meanings"] = sheet["meanings"]
    return metadata


def _adopt_word_sheet(sheet: dict) -> None:
    clear_current_doodle()
    st.session_state.ws_sheet = sheet
    metadata = _word_sheet_metadata(sheet)
    doodle_id = record_doodle(
        raw_image=sheet["preview"],
        processed_image=sheet["preview"],
        title=sheet["title"],
        metadata=metadata,
    )
    set_current_artwork(
        sheet["preview"], title=sheet["title"], metadata=metadata, doodle_id=doodle_id
    )
    st.session_state.generation_idea = sheet["title"]
    st.session_state.screen = "wordsearch_result"


def open_word_search(item_id: str, loaded: dict) -> bool:
    metadata = loaded.get("metadata", {})
    title = str(loaded.get("title", "Find these words"))
    try:
        words = [tuple(w) for w in metadata["words"]]
        pictures = bool(metadata.get("pictures", True))
        meanings = metadata.get("meanings")
        # Sheets made before 21 December 2026 have pictures drawn from the word
        # alone, so they are put right, once, when they are next opened.
        newly_known = False
        if pictures and meanings is None:
            with st.spinner("Checking what the words mean..."):
                meanings = _word_meanings(words, title)
            newly_known = meanings is not None
        with st.spinner("Setting out the word search..."):
            sheet = _build_word_sheet(
                words,
                metadata["settings"],
                int(metadata["seed"]),
                title,
                pictures,
                meanings,
            )
    except (KeyError, TypeError, ValueError, GeneratorError):
        return False
    page = loaded["raw"]
    if newly_known:
        metadata = {**metadata, "meanings": meanings, "old_page": True}
    # The old page stands until every picture is there, and opening it again has
    # another go. The meanings are kept meanwhile: asked for again they come back
    # worded differently, and pictures already paid for would not match.
    if metadata.get("old_page") and all(sheet["clues"].values()):
        page = sheet["preview"]
        metadata = {k: v for k, v in metadata.items() if k != "old_page"}
        update_doodle(item_id, raw_image=page, processed_image=page, metadata=metadata)
    elif newly_known:
        update_doodle(item_id, metadata=metadata)
    clear_current_doodle()
    st.session_state.ws_sheet = sheet
    set_current_artwork(
        page,
        title=str(loaded.get("title", "")),
        metadata=metadata,
        doodle_id=item_id,
    )
    st.session_state.generation_idea = str(loaded.get("title", ""))
    st.session_state.candidates = []
    st.session_state.screen = "wordsearch_result"
    return True


class _CannotMake(Exception):
    """Why no sheet can be made, in words for the homepage. `grid_size` is the
    size of grid that would put it right, where one would."""

    def __init__(self, reason: str, *, grid_size: int = 0) -> None:
        super().__init__(reason)
        self.grid_size = grid_size


def submit_word_search() -> None:
    prompt = st.session_state.home_prompt.strip()
    if not prompt:
        return
    forget_shown_problems()
    st.session_state.generation_idea = prompt
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.ws_fit_size = 0
    try:
        sheet = _make_word_sheet(prompt)
    except _CannotMake as exc:
        st.session_state.home_error = str(exc)
        st.session_state.ws_fit_size = exc.grid_size
    except GeneratorError as exc:
        st.session_state.home_error = str(exc)
        st.session_state.home_error_code = exc.code
    except ValueError as exc:
        st.session_state.home_error = (
            f"That word search could not be prepared for printing: {exc}"
        )
    else:
        _adopt_word_sheet(sheet)


def _make_word_sheet(prompt: str) -> dict:
    settings = load_settings()
    _value, _label, level = word_search_difficulty(settings)
    pictures = bool(settings.get("wordsearch_pictures", True))
    service = service_in_use()
    if pictures and not service.key:
        # The pictures are drawn by the connected image model, so say what to
        # do rather than sending the sheet off to draw nothing.
        raise _CannotMake(
            f"{service.spec.label} is not connected yet, and the pictures beside the "
            "words need it. Connect it from the model setting, or switch off "
            "Pictures beside the words in the difficulty setting."
        )

    asked = parse_word_input(prompt)
    if asked.kind == "topic":
        words = _words_about(asked.topic, level, service)
    else:
        # Words a parent typed are the ones they chose on purpose, so the word
        # count and lengths, which exist to pick from a topic, do not apply.
        words = list(asked.words)
    if not words:
        raise _CannotMake(
            "None of those words fit this difficulty. Try other words, or pick a "
            "bigger setting."
        )
    # Before any picture is paid for.
    seed = _seed_for(words, level, chosen_by_hand=asked.kind == "words")

    # Two questions to the same model, neither needing the other's answer.
    with (
        st.spinner("Thinking about the words..."),
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        naming = pool.submit(
            title_for_sheet,
            topic=asked.topic,
            words=[display for display, _letters in words],
            provider_id=service.id,
            api_key=service.key,
        )
        meanings = _word_meanings(words, asked.topic) if pictures else None
        title = naming.result()
    model = model_for(service.id, service.spec, settings)
    with st.spinner(
        f"Drawing picture clues with {model}..."
        if pictures
        else "Making your word search..."
    ):
        return _build_word_sheet(
            words, level.to_dict(), seed, title, pictures, meanings
        )


def _words_about(
    topic: str, level: WordSearchSettings, service: Service
) -> list[tuple[str, str]]:
    """Each word as it is shown, and the letters of it that go in the grid."""

    with st.spinner("Thinking of words..."):
        shown = words_for_topic(
            topic,
            word_count=level.word_count,
            min_len=level.min_len,
            max_len=level.max_len,
            provider_id=service.id,
            api_key=service.key,
        )
    by_letters: dict[str, str] = {}
    for display in shown:
        letters = re.sub(r"[^A-Z]", "", display.upper())
        if letters:
            by_letters.setdefault(letters, display)
    words = [(display, letters) for letters, display in by_letters.items()]
    return words[: level.word_count]


def _seed_for(
    words: list[tuple[str, str]], level: WordSearchSettings, *, chosen_by_hand: bool
) -> int:
    seed = seed_that_fits(words, level, _new_seed())
    if seed is not None:
        return seed
    if not chosen_by_hand:
        # A topic's words are interchangeable, so one that will not fit is
        # simply left out and named on the result.
        return _new_seed()
    size = smallest_grid_that_fits(words, level)
    if size:
        raise _CannotMake(
            f"Those {len(words)} words will not all fit on a "
            f"{level.rows} × {level.cols} grid. {grid_name(size).capitalize()} "
            "holds every one.",
            grid_size=size,
        )
    raise _CannotMake(
        f"Those {len(words)} words will not fit even on the biggest "
        "grid, 15 × 15. Take some out and try again."
    )


def _new_seed() -> int:
    return random.SystemRandom().randrange(1, 2**31)


def grow_word_search_grid(size: int) -> None:
    """Move to a grid big enough for the typed words, and make the sheet."""

    settings = load_settings()
    _value, _label, level = word_search_difficulty(settings)
    grown = replace(level, rows=size, cols=size, max_len=max(level.max_len, size))
    change_settings(
        {"wordsearch_custom": grown.to_dict(), "wordsearch_difficulty": "custom"}
    )
    st.session_state.ws_custom_size = size
    st.session_state.ws_custom_maxlen = grown.max_len
    submit_word_search()


def make_another_word_search() -> None:
    forget_shown_problems()
    sheet = st.session_state.ws_sheet
    seed = sheet["seed"]
    while seed == sheet["seed"]:
        seed = _new_seed()
    try:
        with st.spinner("Making another grid..."):
            meanings = sheet["meanings"]
            if sheet["pictures"] and meanings is None:
                meanings = _word_meanings(sheet["words"], sheet["title"])
            fresh = _build_word_sheet(
                sheet["words"],
                sheet["settings"],
                seed,
                sheet["title"],
                sheet["pictures"],
                meanings,
            )
    except (GeneratorError, ValueError) as exc:
        st.error(f"That word search could not be made: {exc}")
        return
    _adopt_word_sheet(fresh)
    st.rerun()
