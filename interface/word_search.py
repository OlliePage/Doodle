"""Making a word search: its settings, its words and its sheet."""

from __future__ import annotations

import random
import re
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from colouring_factory import characters
from colouring_factory.characters import character_brief
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import get_provider
from colouring_factory.storage import (
    change_settings,
    load_settings,
    record_doodle,
    update_doodle,
)
from colouring_factory.wordsearch import PRESETS as WORD_SEARCH_PRESETS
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
from interface.services import active_provider_id, model_for, provider_key

# ---------------------------------------------------------------------------
# Word searches. A switch on the homepage turns the idea box into a topic or a
# list of words, and the sheet that comes back is a PDF rather than a drawing.
# The pieces that build it live in colouring_factory/wordsearch*.py; this is
# only the screens and the settings that choose between them.
# ---------------------------------------------------------------------------

COLOURING_MODE = "Colouring page"


WORD_SEARCH_MODE = "Word search"


WORD_DIRECTIONS = ("across", "down", "diagonal", "backwards")


ORIENTATIONS = ("Landscape", "Portrait")


def home_mode() -> str:
    chosen = st.session_state.get("home_mode") or load_settings().get("home_mode")
    return WORD_SEARCH_MODE if chosen == WORD_SEARCH_MODE else COLOURING_MODE


def choose_home_mode() -> None:
    chosen = st.session_state.get("home_mode")
    # A segmented control returns None when its selection is cleared, which
    # must not overwrite the saved mode with a null.
    if chosen:
        change_settings({"home_mode": chosen})


def word_search_favourites(settings: dict) -> list[dict]:
    kept = []
    for entry in settings.get("wordsearch_favourites") or []:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and isinstance(entry.get("settings"), dict)
        ):
            kept.append(entry)
    return kept


def default_word_search_level(settings: dict) -> str:
    level = str(settings.get("quick_age_profile") or "")
    return level if level in WORD_SEARCH_PRESETS else next(iter(WORD_SEARCH_PRESETS))


def word_search_difficulty(settings: dict) -> tuple[str, str, WordSearchSettings]:
    """The chosen difficulty as (stored value, label, settings)."""

    default = default_word_search_level(settings)
    value = str(settings.get("wordsearch_difficulty") or default)
    if value in WORD_SEARCH_PRESETS:
        return value, value, WORD_SEARCH_PRESETS[value]
    try:
        if value.startswith("fav:"):
            for entry in word_search_favourites(settings):
                if entry["name"] == value[4:]:
                    return (
                        value,
                        entry["name"],
                        WordSearchSettings.from_dict(entry["settings"]),
                    )
        elif value == "custom":
            return (
                value,
                "Custom",
                WordSearchSettings.from_dict(
                    settings.get("wordsearch_custom")
                    or WORD_SEARCH_PRESETS[default].to_dict()
                ),
            )
    except (KeyError, TypeError, ValueError):
        pass
    return default, default, WORD_SEARCH_PRESETS[default]


def custom_word_search_from_state() -> dict:
    size = int(st.session_state.ws_custom_size)
    chosen = [d for d in WORD_DIRECTIONS if d in st.session_state.ws_custom_dirs]
    longest = min(int(st.session_state.ws_custom_maxlen), size)
    return WordSearchSettings(
        rows=size,
        cols=size,
        word_count=int(st.session_state.ws_custom_words),
        min_len=min(3, longest),
        max_len=longest,
        directions=frozenset(chosen or ["across"]),
        uppercase=bool(st.session_state.ws_custom_caps),
    ).to_dict()


def word_search_orientation(settings: dict) -> str:
    # Landscape unless told otherwise: the word searches are done on a car
    # tray, which is wider than it is deep.
    saved = settings.get("wordsearch_orientation")
    return saved if saved in ORIENTATIONS else ORIENTATIONS[0]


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

    provider_id = active_provider_id()
    api_key, _source = provider_key(provider_id)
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
        provider_id=provider_id,
        api_key=api_key,
    )


def _build_word_sheet(
    words: list[tuple[str, str]],
    settings_dict: dict,
    seed: int,
    title: str,
    pictures: bool,
    left_out: list[tuple[str, str]],
    meanings: dict[str, str] | None,
) -> dict:
    """Everything the result screen shows, built from its ingredients.

    Free of Streamlit calls so that both a fresh sheet and one reopened from
    History come through here; the pictures come back from the disk cache.
    """

    settings = WordSearchSettings.from_dict(settings_dict)
    puzzle = build_puzzle(words, settings, seed)
    provider_id = active_provider_id()
    spec = get_provider(provider_id)
    saved = load_settings()
    model = model_for(provider_id, spec, saved)
    api_key, _source = provider_key(provider_id)
    clues: dict[str, bytes | None] = {}
    if pictures and puzzle.placements:
        clues = clue_pictures(
            [p.word for p in puzzle.placements],
            meanings=meanings,
            provider_id=provider_id,
            model=model,
            api_key=api_key,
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
        "left_out": list(left_out),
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
                [],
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


def submit_word_search() -> None:
    prompt = str(st.session_state.get("home_prompt", "")).strip()
    if not prompt:
        return
    forget_shown_problems()
    st.session_state.generation_idea = prompt
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    st.session_state.ws_fit_size = 0

    settings = load_settings()
    _value, _label, level = word_search_difficulty(settings)
    pictures = bool(settings.get("wordsearch_pictures", True))
    provider_id = active_provider_id()
    spec = get_provider(provider_id)
    model = model_for(provider_id, spec, settings)
    api_key, _source = provider_key(provider_id)
    if pictures and not api_key:
        # The pictures are drawn by the connected image model, so say what to
        # do rather than sending the sheet off to draw nothing.
        st.session_state.home_error = (
            f"{spec.label} is not connected yet, and the pictures beside the "
            "words need it. Connect it from the model setting, or switch off "
            "Pictures beside the words in the difficulty setting."
        )
        return

    parsed = parse_word_input(prompt)
    words: list[tuple[str, str]] = []
    left_out: list[tuple[str, str]] = []
    try:
        if parsed.kind == "topic":
            with st.spinner("Thinking of words..."):
                shown = words_for_topic(
                    parsed.topic,
                    word_count=level.word_count,
                    min_len=level.min_len,
                    max_len=level.max_len,
                    provider_id=provider_id,
                    api_key=api_key,
                )
            seen: set[str] = set()
            for display in shown:
                letters = re.sub(r"[^A-Z]", "", display.upper())
                if letters and letters not in seen:
                    seen.add(letters)
                    words.append((display, letters))
            words = words[: level.word_count]
        else:
            # Words a parent typed are the ones they chose on purpose, so the
            # preset's word count and lengths, which exist to pick from a
            # topic, do not apply. Only a word the grid cannot hold is left
            # out, and build_puzzle names it.
            words = list(parsed.words)
        if not words:
            skipped = ", ".join(f"{w} ({why})" for w, why in left_out)
            st.session_state.home_error = (
                "None of those words fit this difficulty."
                + (f" Left out: {skipped}." if skipped else "")
                + " Try other words, or pick a bigger setting."
            )
            return
        # Checked before any picture is paid for: a list that cannot all fit
        # is reported with the smallest grid that would hold it.
        seed = seed_that_fits(words, level, random.SystemRandom().randrange(1, 2**31))
        if seed is None and parsed.kind == "words":
            size = smallest_grid_that_fits(words, level)
            if size:
                st.session_state.home_error = (
                    f"Those {len(words)} words will not all fit on a "
                    f"{level.rows} × {level.cols} grid. {grid_name(size).capitalize()} "
                    "holds every one."
                )
                st.session_state.ws_fit_size = size
            else:
                st.session_state.home_error = (
                    f"Those {len(words)} words will not fit even on the biggest "
                    "grid, 15 × 15. Take some out and try again."
                )
            return
        if seed is None:
            # A topic's words are interchangeable, so a word that will not fit
            # is simply left out and named on the result.
            seed = random.SystemRandom().randrange(1, 2**31)
        topic = parsed.topic if parsed.kind == "topic" else ""
        # Two questions to the same model, neither needing the other's answer.
        with (
            st.spinner("Thinking about the words..."),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            naming = pool.submit(
                title_for_sheet,
                topic=topic,
                words=[display for display, _letters in words],
                provider_id=provider_id,
                api_key=api_key,
            )
            meanings = _word_meanings(words, topic) if pictures else None
            title = naming.result()
        spinner_text = (
            f"Drawing picture clues with {model}..."
            if pictures
            else "Making your word search..."
        )
        with st.spinner(spinner_text):
            sheet = _build_word_sheet(
                words,
                level.to_dict(),
                seed,
                title,
                pictures,
                left_out,
                meanings,
            )
    except GeneratorError as exc:
        st.session_state.home_error = str(exc)
        st.session_state.home_error_code = exc.code
        return
    except ValueError as exc:
        st.session_state.home_error = (
            f"That word search could not be prepared for printing: {exc}"
        )
        return
    _adopt_word_sheet(sheet)


def grid_name(size: int) -> str:
    # "An 8 × 8 grid", "an 11 × 11 grid": the article follows the sound.
    article = "an" if size in (8, 11) else "a"
    return f"{article} {size} × {size} grid"


def grow_word_search_grid(size: int) -> None:
    """Move to a grid big enough for the typed words, and make the sheet."""

    settings = load_settings()
    _value, _label, level = word_search_difficulty(settings)
    grown = WordSearchSettings(
        rows=size,
        cols=size,
        word_count=level.word_count,
        min_len=level.min_len,
        max_len=max(level.max_len, size),
        directions=level.directions,
        uppercase=level.uppercase,
    )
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
        seed = random.SystemRandom().randrange(1, 2**31)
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
                sheet["left_out"],
                meanings,
            )
    except (GeneratorError, ValueError) as exc:
        st.error(f"That word search could not be made: {exc}")
        return
    _adopt_word_sheet(fresh)
    st.rerun()
