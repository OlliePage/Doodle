from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from colouring_factory.wordsearch_pdf import (
    create_wordsearch_pdf,
    grid_layout,
    preview_png,
)

DINO = (
    Path(__file__).resolve().parents[1] / "assets" / "demo_dinosaur.png"
).read_bytes()


@dataclass
class FakePlacement:
    display: str
    letters: str
    start: tuple[int, int]
    step: tuple[int, int]


@dataclass
class FakePuzzle:
    grid: tuple[str, ...]
    placements: list[FakePlacement]


def _puzzle() -> FakePuzzle:
    return FakePuzzle(
        grid=("CATXYZ", "QWDOGE", "RTYUIO", "FISHAS", "PLKJHG", "MNBVCX"),
        placements=[
            FakePlacement("Cat", "CAT", (0, 0), (0, 1)),
            FakePlacement("Dog", "DOG", (1, 2), (0, 1)),
            FakePlacement("Fish", "FISH", (3, 0), (0, 1)),
            FakePlacement("Cow", "CRP", (0, 0), (1, 0)),
            FakePlacement("Owl", "OIS", (1, 3), (1, 1)),
        ],
    )


def _clues(puzzle: FakePuzzle) -> dict[str, bytes | None]:
    return {p.display: DINO for p in puzzle.placements}


def test_two_pages_with_title_and_every_word() -> None:
    puzzle = _puzzle()
    pdf = create_wordsearch_pdf(
        puzzle, title="Farm friends", clues=_clues(puzzle), show_pictures=True
    )
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 2
    text = reader.pages[0].extract_text()
    assert "Farm friends" in text
    for placement in puzzle.placements:
        assert placement.display.upper() in text
    assert "Answers" in reader.pages[1].extract_text()


def test_renders_without_pictures() -> None:
    puzzle = _puzzle()
    all_none = create_wordsearch_pdf(
        puzzle,
        title="T",
        clues={p.display: None for p in puzzle.placements},
        show_pictures=True,
    )
    text_only = create_wordsearch_pdf(
        puzzle, title="T", clues=_clues(puzzle), show_pictures=False
    )
    for pdf in (all_none, text_only):
        assert len(PdfReader(BytesIO(pdf)).pages) == 2
        assert preview_png(pdf).startswith(b"\x89PNG")
    assert "OWL" in PdfReader(BytesIO(text_only)).pages[0].extract_text()


def test_preview_png_for_each_page() -> None:
    puzzle = _puzzle()
    pdf = create_wordsearch_pdf(
        puzzle, title="T", clues=_clues(puzzle), show_pictures=True
    )
    assert preview_png(pdf, page=1, zoom=1.0).startswith(b"\x89PNG")


def test_small_grid_letters_stay_large() -> None:
    # Reserve the height of two rows of picture clues, as the real page does.
    _, letter = grid_layout(6, 6, reserved_height=250)
    assert letter >= 24


def test_big_grid_still_fits_the_page() -> None:
    cell, _ = grid_layout(15, 15, reserved_height=250)
    assert cell * 15 <= 595.27 - 2 * 42


def test_the_sheet_uses_the_childrens_typefaces() -> None:
    # The page's look depends on Andika and Sniglet being embedded; a missing
    # font file would otherwise fall back silently to Helvetica.
    puzzle = _puzzle()
    pdf = create_wordsearch_pdf(
        puzzle, title="Farm friends", clues=_clues(puzzle), show_pictures=True
    )
    fonts = {
        str(font.get_object()["/BaseFont"])
        for page in PdfReader(BytesIO(pdf)).pages
        for font in page["/Resources"]["/Font"].values()
    }
    assert any("Andika" in name for name in fonts)
    assert any("Sniglet" in name for name in fonts)


def test_no_title_is_ever_wider_than_the_frame() -> None:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    from colouring_factory.wordsearch_pdf import (
        DISPLAY,
        _content_box,
        _register_fonts,
        title_layout,
    )

    # Making a sheet does this first. Left out, the test passed only when an
    # earlier one in the same process had made a sheet.
    _register_fonts()
    left, _bottom, right, _top = _content_box()
    width = right - left
    for title in (
        "Pets",
        "Teddy bears naomi aria daddy mummy families",
        "Supercalifragilisticexpialidociousandmoreandmoreandmore",
        "a " * 60,
    ):
        lines, size = title_layout(title, width)
        assert 1 <= len(lines) <= 2
        assert all(stringWidth(line, DISPLAY, size) <= width for line in lines)
    assert title_layout("Pets", width)[0] == ["Pets"]


def test_without_answers_the_sheet_is_one_page_that_never_mentions_them() -> None:
    pdf = create_wordsearch_pdf(
        _puzzle(), title="Pets", clues={}, show_pictures=False, answers=False
    )

    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 1
    assert "Answers" not in reader.pages[0].extract_text()


def test_the_answer_list_wraps_inside_the_frame() -> None:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    from colouring_factory.wordsearch_pdf import TEXT_BOLD, _content_box, answer_lines

    # Ollie's sheet: ten Christmas words ran off both sides on one line.
    words = [
        "SANTA",
        "ANGEL",
        "TREE",
        "STAR",
        "BELL",
        "GIFT",
        "SNOW",
        "SLED",
        "TOYS",
        "BOW",
    ]
    left, _bottom, right, _top = _content_box()
    lines = answer_lines(words, right - left)

    assert len(lines) >= 2
    assert all(stringWidth(line, TEXT_BOLD, 13) <= right - left for line in lines)
    assert " ".join(lines).replace("·", " ").split() == words


CHRISTMAS = [
    "santa",
    "tree",
    "snow",
    "bell",
    "gift",
    "star",
    "elf",
    "candy",
    "sleigh",
    "wreath",
]
LONG = ["caterpillar", "strawberry", "helicopter", "watermelon", "dragonfly"]


def _real_puzzle(size: int, words: list[str]):
    from colouring_factory.wordsearch import WordSearchSettings, build_puzzle

    settings = WordSearchSettings(
        size, size, len(words), 2, 15, frozenset({"across", "down"})
    )
    return build_puzzle([(w, w.upper()) for w in words], settings, 3)


def _spans(pdf: bytes, page: int = 0) -> list[dict]:
    import pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        return [
            span
            for block in document[page].get_text("dict")["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
            if span["text"].strip()
        ]


def _grid_letter_size(pdf: bytes) -> float:
    return max(s["size"] for s in _spans(pdf) if len(s["text"].strip()) == 1)


def test_a_landscape_sheet_is_wider_than_tall_and_still_whole() -> None:
    puzzle = _real_puzzle(10, CHRISTMAS)
    pdf = create_wordsearch_pdf(
        puzzle,
        title="Merry Christmas Word Hunt",
        clues=dict.fromkeys(CHRISTMAS, DINO),
        show_pictures=True,
        landscape=True,
    )

    pages = PdfReader(BytesIO(pdf)).pages
    assert len(pages) == 2
    for page in pages:
        assert (round(page.mediabox.width), round(page.mediabox.height)) == (842, 595)
        # Turned by its own shape, never by a rotation flag a printer may drop.
        assert page.get("/Rotate", 0) == 0
    text = pages[0].extract_text()
    assert "Merry Christmas Word Hunt" in text
    for word in CHRISTMAS:
        assert word.upper() in text
        assert word.upper() in pages[1].extract_text()


def test_landscape_puts_the_words_beside_the_grid() -> None:
    puzzle = _real_puzzle(10, CHRISTMAS)
    spans = _spans(
        create_wordsearch_pdf(
            puzzle, title="T", clues={}, show_pictures=False, landscape=True
        )
    )
    letters = [s["bbox"] for s in spans if s["text"].strip() in set("ABCDEFGHIJKLM")]
    words = [s["bbox"] for s in spans if s["text"].strip().lower() in CHRISTMAS]
    assert len(words) == len(CHRISTMAS)
    # The first letters drawn are the title "T" and the grid; the grid is the
    # whole left side, so every word starts to the right of every letter.
    assert min(w[0] for w in words) > max(box[2] for box in letters)


def test_landscape_letters_are_no_smaller_than_upright_ones_on_her_grid() -> None:
    # Her usual sheet: a 10 x 10 grid and ten words with pictures. Turning the
    # page must not cost her any letter size.
    puzzle = _real_puzzle(10, CHRISTMAS)
    clues = dict.fromkeys(CHRISTMAS, DINO)
    upright, sideways = (
        create_wordsearch_pdf(
            puzzle, title="T", clues=clues, show_pictures=True, landscape=landscape
        )
        for landscape in (False, True)
    )
    assert _grid_letter_size(sideways) >= _grid_letter_size(upright)


def test_nothing_on_a_landscape_sheet_overlaps_or_leaves_the_frame() -> None:
    from colouring_factory.wordsearch_pdf import FRAME_INSET

    cases = [
        (5, ["cat", "dog", "hen"]),
        (6, ["tree", "star", "gift", "santa", "bells"]),
        (10, CHRISTMAS),
        (15, [*LONG, *CHRISTMAS]),
    ]
    for size, words in cases:
        puzzle = _real_puzzle(size, words)
        assert puzzle.skipped == ()
        for show_pictures in (True, False):
            pdf = create_wordsearch_pdf(
                puzzle,
                title="Teddy bears naomi aria daddy mummy families",
                clues=dict.fromkeys(words, DINO),
                show_pictures=show_pictures,
                landscape=True,
            )
            for page in (0, 1):
                boxes = [s["bbox"] for s in _spans(pdf, page)]
                assert min(b[0] for b in boxes) >= FRAME_INSET
                assert max(b[2] for b in boxes) <= 841.89 - FRAME_INSET
                assert max(b[3] for b in boxes) <= 595.28 - FRAME_INSET
            listed = [
                s["bbox"]
                for s in _spans(pdf)
                if s["text"].strip().lower() in set(words)
            ]
            assert len(listed) == len(words)
            for i, a in enumerate(listed):
                for b in listed[i + 1 :]:
                    same_row = abs(a[1] - b[1]) < 2
                    assert not (same_row and a[0] < b[2] and b[0] < a[2])


def _listed_words(pdf: bytes, words: list[str]) -> list[tuple]:
    wanted = {w.upper() for w in words}
    return [s["bbox"] for s in _spans(pdf) if s["text"].strip() in wanted]


def _none_touch(boxes: list[tuple]) -> bool:
    # Line boxes carry empty space above and below the letters, so only the
    # middle half of each is compared vertically. The tick-box is part of the
    # word: it stands just to the left, with a gap between.
    def core(b):
        quarter = (b[3] - b[1]) / 4
        return b[0] - 8, b[1] + quarter, b[2], b[3] - quarter

    cores = [core(b) for b in boxes]
    return not any(
        a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
        for i, a in enumerate(cores)
        for b in cores[i + 1 :]
    )


def test_one_long_word_does_not_shrink_every_picture_beside_the_grid() -> None:
    import pymupdf

    words = [
        *CHRISTMAS,
        "father christmas",
        "robin",
        "angel",
        "holly",
        "sack",
    ]
    letters = [(w, w.upper().replace(" ", "")) for w in words]
    from colouring_factory.wordsearch import WordSearchSettings, build_puzzle

    puzzle = build_puzzle(
        letters,
        WordSearchSettings(15, 15, 15, 2, 15, frozenset({"across", "down"})),
        3,
    )
    assert puzzle.skipped == ()
    pdf = create_wordsearch_pdf(
        puzzle,
        title="T",
        clues=dict.fromkeys(words, DINO),
        show_pictures=True,
        landscape=True,
    )

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        pictures = [i["bbox"] for i in document[0].get_image_info()]
    assert len(pictures) == len(words)
    # About 9 mm: small, but still something a child can recognise and colour.
    assert min(max(b[2] - b[0], b[3] - b[1]) for b in pictures) >= 25
    listed = _listed_words(pdf, words)
    assert len(listed) == len(words)
    assert _none_touch(listed)


def test_a_very_long_list_drops_the_pictures_rather_than_piling_up() -> None:
    import itertools

    import pymupdf

    words = ["".join(t) for t in itertools.product("bcdfg", "aeiou", "nt")]
    assert len(words) == 50
    puzzle = _real_puzzle(15, words)
    pdf = create_wordsearch_pdf(
        puzzle,
        title="T",
        clues=dict.fromkeys(words, DINO),
        show_pictures=True,
        landscape=True,
    )

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        assert document[0].get_image_info() == []
    listed = _listed_words(pdf, words)
    assert len(listed) == len(puzzle.placements)
    assert _none_touch(listed)


def test_long_words_do_not_run_into_each_other_on_an_upright_sheet() -> None:
    words = [*LONG, *CHRISTMAS][:14]
    pdf = create_wordsearch_pdf(
        _real_puzzle(14, words),
        title="T",
        clues=dict.fromkeys(words, DINO),
        show_pictures=True,
    )

    listed = _listed_words(pdf, words)
    assert len(listed) == len(words)
    assert _none_touch(listed)
