from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Protocol

import pymupdf
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.pagesizes import landscape as sideways
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .layouts import mm_to_pt
from .pdf_export import _draw_image_contain

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
# Andika was drawn for children learning to read: single-storey a and g, the
# shapes they are taught, and generous spacing. Sniglet is the rounded display
# face for titles, printed as an outline so the title is something to colour.
DISPLAY = "Sniglet-ExtraBold"
TEXT = "Andika"
TEXT_BOLD = "Andika-Bold"

FRAME_INSET = mm_to_pt(9)
FRAME_RADIUS = mm_to_pt(7)
CONTENT_PAD = mm_to_pt(9)
# Big enough that a 6 x 6 grid spans the page: the grid is the puzzle.
MAX_CELL_PT = mm_to_pt(34)
LETTER_FRACTION = 0.58
GRID_PAD = mm_to_pt(3)
SECTION_GAP = mm_to_pt(7)
# Pictures are the key to the puzzle, not the puzzle, so they stay small.
MAX_PICTURE = mm_to_pt(24)
INK = colors.Color(0.08, 0.08, 0.1)
SOFT_INK = colors.Color(0.32, 0.33, 0.36)
HAIRLINE = colors.Color(0.8, 0.8, 0.82)

HEADER_H = mm_to_pt(9)
TITLE_MAX = 46.0
INSTRUCTION_H = mm_to_pt(8)
FOOTER_H = mm_to_pt(6)
PANEL_LABEL_H = mm_to_pt(9)
BANK_PAD = mm_to_pt(5)
WORD_LINE_H = mm_to_pt(9)
PICTURE_GAP = mm_to_pt(4)
CHECKBOX_ROOM = mm_to_pt(9)
SMALLEST_WORD = 9.0
# Only for a word too long for its place, which would otherwise run into the
# next one's tick-box; the rest of the list keeps its size.
SQUEEZED_WORD = 4.0
# Smaller than this a picture is a smudge, and no use as a clue.
MIN_PICTURE = mm_to_pt(7)

PageSize = tuple[float, float]


class PlacementLike(Protocol):
    display: str
    letters: str
    start: tuple[int, int]
    step: tuple[int, int]


class PuzzleLike(Protocol):
    grid: tuple[str, ...]
    placements: Sequence[PlacementLike]


@lru_cache(maxsize=1)
def _register_fonts() -> None:
    for name, file in (
        (DISPLAY, "Sniglet-ExtraBold.ttf"),
        (TEXT, "Andika-Regular.ttf"),
        (TEXT_BOLD, "Andika-Bold.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))


def _content_box(page: PageSize = A4) -> tuple[float, float, float, float]:
    """Left, bottom, right, top of the area inside the frame's padding."""

    inset = FRAME_INSET + CONTENT_PAD
    return inset, inset, page[0] - inset, page[1] - inset


def grid_layout(
    rows: int,
    cols: int,
    *,
    page_width: float = A4[0],
    page_height: float = A4[1],
    reserved_height: float = 0.0,
) -> tuple[float, float]:
    """Return (cell size, letter size) in points."""

    inset = 2 * (FRAME_INSET + CONTENT_PAD + GRID_PAD)
    width_cap = (page_width - inset) / cols
    height_cap = (page_height - inset - reserved_height) / rows
    # The cap stops a 5x5 grid for a toddler becoming a page of huge squares
    # with nothing left over for the pictures she actually needs.
    cell = min(width_cap, height_cap, MAX_CELL_PT)
    return cell, cell * LETTER_FRACTION


def _cells(placement: PlacementLike) -> list[tuple[int, int]]:
    r, c = placement.start
    dr, dc = placement.step
    return [(r + i * dr, c + i * dc) for i in range(len(placement.letters))]


def _star(pdf: canvas.Canvas, cx: float, cy: float, radius: float) -> None:
    path = pdf.beginPath()
    for i in range(10):
        r = radius if i % 2 == 0 else radius * 0.45
        angle = math.pi / 2 + i * math.pi / 5
        x, y = cx + r * math.cos(angle), cy + r * math.sin(angle)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.close()
    pdf.drawPath(path, stroke=1, fill=1)


def _draw_frame(pdf: canvas.Canvas, page: PageSize) -> None:
    width, height = page
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(2.4)
    pdf.roundRect(
        FRAME_INSET,
        FRAME_INSET,
        width - 2 * FRAME_INSET,
        height - 2 * FRAME_INSET,
        FRAME_RADIUS,
    )
    gap = mm_to_pt(2.2)
    pdf.setLineWidth(0.7)
    pdf.roundRect(
        FRAME_INSET + gap,
        FRAME_INSET + gap,
        width - 2 * (FRAME_INSET + gap),
        height - 2 * (FRAME_INSET + gap),
        FRAME_RADIUS - gap,
    )
    # Outline stars over the corners: the cheapest decoration that makes the
    # page look finished, and four more things for a child to colour.
    pdf.setFillColor(colors.white)
    pdf.setLineWidth(1.4)
    pdf.setLineJoin(1)
    offset = FRAME_INSET + mm_to_pt(2.5)
    for cx, cy in (
        (offset, offset),
        (width - offset, offset),
        (offset, height - offset),
        (width - offset, height - offset),
    ):
        _star(pdf, cx, cy, mm_to_pt(6.5))


def _fit(text: str, font: str, size: float, width: float, floor: float) -> float:
    while size > floor and stringWidth(text, font, size) > width:
        size -= 0.5
    return size


def _draw_header(pdf: canvas.Canvas, page: PageSize) -> None:
    left, _bottom, right, top = _content_box(page)
    baseline = top - mm_to_pt(5)
    pdf.setFillColor(SOFT_INK)
    pdf.setStrokeColor(SOFT_INK)
    pdf.setLineWidth(0.8)
    pdf.setFont(TEXT, 11)
    pdf.drawString(left, baseline, "Name")
    name_start = left + stringWidth("Name", TEXT, 11) + mm_to_pt(2)
    date_label_x = right - mm_to_pt(48)
    pdf.line(name_start, baseline - 2, date_label_x - mm_to_pt(8), baseline - 2)
    pdf.drawString(date_label_x, baseline, "Date")
    date_start = date_label_x + stringWidth("Date", TEXT, 11) + mm_to_pt(2)
    pdf.line(date_start, baseline - 2, right, baseline - 2)


TITLE_FLOOR = 22.0


def _clip(text: str, font: str, size: float, width: float) -> str:
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def title_layout(text: str, width: float) -> tuple[list[str], float]:
    """The title's lines and type size, guaranteed to fit `width`.

    One line if it fits at a readable size, otherwise two lines split at the
    space that balances them best, and only past that is the end cut off.
    Nothing is ever drawn beyond the frame.
    """

    text = " ".join(text.split()) or "Word search"
    size = _fit(text, DISPLAY, TITLE_MAX, width, TITLE_FLOOR)
    if stringWidth(text, DISPLAY, size) <= width:
        return [text], size
    words = text.split(" ")
    if len(words) > 1:
        splits = [
            (" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))
        ]
        first, second = min(
            splits,
            key=lambda pair: max(stringWidth(p, DISPLAY, 10) for p in pair),
        )
        longer = max((first, second), key=lambda p: stringWidth(p, DISPLAY, 10))
        size = _fit(longer, DISPLAY, TITLE_MAX * 0.75, width, TITLE_FLOOR)
        return [
            _clip(first, DISPLAY, size, width),
            _clip(second, DISPLAY, size, width),
        ], size
    return [_clip(text, DISPLAY, TITLE_FLOOR, width)], TITLE_FLOOR


def _title_height(lines: list[str], size: float) -> float:
    return size * 1.25 + (len(lines) - 1) * size * 1.05


def _draw_title(
    pdf: canvas.Canvas, text: str, top: float, page: PageSize, *, outline: bool
) -> float:
    """Draw the title below `top` and return its height."""

    left, _bottom, right, _top = _content_box(page)
    lines, size = title_layout(text, right - left)
    pdf.saveState()
    pdf.setFillColor(INK)
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(1.5)
    pdf.setLineJoin(1)
    for index, line in enumerate(lines):
        baseline = top - size * 0.95 - index * size * 1.05
        text_object = pdf.beginText()
        text_object.setFont(DISPLAY, size)
        # Render mode 1 strokes the letter outlines without filling them,
        # which turns the title into bubble letters a child can colour in.
        text_object.setTextRenderMode(1 if outline else 0)
        text_object.setTextOrigin(
            (page[0] - stringWidth(line, DISPLAY, size)) / 2, baseline
        )
        text_object.textOut(line)
        pdf.drawText(text_object)
    pdf.restoreState()
    return _title_height(lines, size)


def _draw_instruction(
    pdf: canvas.Canvas, centre: float, width: float, top: float
) -> None:
    text = "Find each word, tick it off, then colour the pictures!"
    pdf.setFillColor(SOFT_INK)
    pdf.setFont(TEXT, _fit(text, TEXT, 13, width, SMALLEST_WORD))
    pdf.drawCentredString(centre, top - mm_to_pt(5.5), text)


def _draw_grid(
    pdf: canvas.Canvas, grid: Sequence[str], cell: float, top: float, centre: float
) -> float:
    """Draw the framed grid with its frame's top edge at `top`; return the
    left x of the first cell."""

    rows, cols = len(grid), len(grid[0])
    left = centre - cols * cell / 2
    cells_top = top - GRID_PAD
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(2.2)
    pdf.roundRect(
        left - GRID_PAD,
        cells_top - rows * cell - GRID_PAD,
        cols * cell + 2 * GRID_PAD,
        rows * cell + 2 * GRID_PAD,
        mm_to_pt(4),
    )
    # Faint lines keep a young child's eye on one row without the page reading
    # as a spreadsheet.
    pdf.setStrokeColor(HAIRLINE)
    pdf.setLineWidth(0.6)
    for r in range(1, rows):
        y = cells_top - r * cell
        pdf.line(left, y, left + cols * cell, y)
    for c in range(1, cols):
        x = left + c * cell
        pdf.line(x, cells_top, x, cells_top - rows * cell)
    size = cell * LETTER_FRACTION
    ascent = pdfmetrics.getFont(TEXT_BOLD).face.ascent / 1000
    pdf.setFillColor(INK)
    pdf.setFont(TEXT_BOLD, size)
    for r, row in enumerate(grid):
        for c, letter in enumerate(row):
            # Andika's capitals stand about 0.66 of its ascent; half of that
            # below the centre line sits the glyph in the middle of its square.
            pdf.drawCentredString(
                left + (c + 0.5) * cell,
                cells_top - (r + 0.5) * cell - size * ascent * 0.33,
                letter,
            )
    return left


def _bank_layout(
    count: int, width: float, show_pictures: bool
) -> tuple[int, int, float]:
    """Items per row, rows, and picture size for the words-to-find panel."""

    if count == 0:
        return 0, 0, 0.0
    if not show_pictures:
        per_row = min(count, 3)
        return per_row, math.ceil(count / per_row), 0.0
    # One strip where it fits, so the key takes as little height as it can.
    if count <= 6:
        per_row = count
        picture = min(width / per_row * 0.62, MAX_PICTURE)
    else:
        # More than six in one strip shrinks the words below what a child can
        # read, so they go in two rows, and the pictures shrink instead to
        # keep the grid's share of the page.
        per_row = math.ceil(count / 2)
        picture = min(width / per_row * 0.5, mm_to_pt(16))
    rows = math.ceil(count / per_row)
    return per_row, rows, picture


def _bank_row_height(picture: float, show_pictures: bool) -> float:
    if show_pictures:
        return picture + WORD_LINE_H + PICTURE_GAP
    return WORD_LINE_H + mm_to_pt(2)


def _bank_height(rows: int, picture: float, show_pictures: bool) -> float:
    if rows == 0:
        return 0.0
    row_h = _bank_row_height(picture, show_pictures)
    return PANEL_LABEL_H + rows * row_h + BANK_PAD


def _word_size(words: Sequence[str], width: float, largest: float) -> float:
    # One size for every word, set by the longest: words in mixed sizes read as
    # a mistake, and a short word printed bigger looks more important.
    return min(_fit(word, TEXT_BOLD, largest, width, SMALLEST_WORD) for word in words)


def _side_bank_layout(
    words: Sequence[str], width: float, height: float, show_pictures: bool
) -> tuple[int, float, float]:
    """Items per row, row height and picture size for a panel beside the grid.

    Under an upright grid the panel is a wide strip and takes the height it
    needs. Beside a landscape one its size is fixed by the grid, so every
    arrangement is tried and the one with the biggest pictures and words wins.
    A picture size of nought means there is only room for the words.
    """

    line = _bank_row_height(0.0, show_pictures)
    best = (1, height / len(words), 0.0)
    best_score = 0.0
    for per_row in range(1, len(words) + 1):
        room = width / per_row - CHECKBOX_ROOM
        if room <= 0:
            break
        row_h = height / math.ceil(len(words) / per_row)
        smallest = min(_fit(word, TEXT_BOLD, 16, room, SQUEEZED_WORD) for word in words)
        if show_pictures:
            picture = min(row_h - line, width / per_row * 0.62, MAX_PICTURE)
            if picture < MIN_PICTURE:
                continue
            # Spare height goes between the rows only up to a point, or two
            # rows drift to the top and bottom of the panel.
            row_h = min(row_h, picture + line + mm_to_pt(6))
            space = picture
        else:
            picture = 0.0
            row_h = space = min(row_h, mm_to_pt(14))
        # The words count double: a child has to read the longest of them, and
        # a slightly bigger picture does not make up for one she cannot.
        score = space * smallest**2
        if score > best_score:
            best_score = score
            best = (per_row, row_h, picture)
    if show_pictures and not best_score:
        return _side_bank_layout(words, width, height, False)
    return best


def _checkbox(pdf: canvas.Canvas, x: float, baseline: float, size: float) -> None:
    pdf.setStrokeColor(INK)
    pdf.setLineWidth(1.1)
    pdf.roundRect(x, baseline - size * 0.12, size, size, size * 0.22, stroke=1, fill=0)


def _draw_word_bank(
    pdf: canvas.Canvas,
    words: list[str],
    clues: dict[str, bytes | None],
    shown,
    show_pictures: bool,
    *,
    left: float,
    right: float,
    top: float,
    height: float,
    per_row: int,
    row_h: float,
    picture: float,
) -> None:
    inner_left, inner_right = left + BANK_PAD, right - BANK_PAD
    centre = (left + right) / 2
    rows = math.ceil(len(words) / per_row)

    pdf.setStrokeColor(INK)
    pdf.setLineWidth(1.6)
    pdf.roundRect(left, top - height, right - left, height, mm_to_pt(5))

    label = "Words to find"
    label_size = 17.0
    label_w = stringWidth(label, DISPLAY, label_size) + mm_to_pt(10)
    label_h = mm_to_pt(8.5)
    pdf.setFillColor(colors.white)
    pdf.roundRect(
        centre - label_w / 2,
        top - label_h / 2,
        label_w,
        label_h,
        label_h / 2,
        stroke=1,
        fill=1,
    )
    pdf.setFillColor(INK)
    pdf.setFont(DISPLAY, label_size)
    pdf.drawCentredString(centre, top - label_size * 0.32, label)

    item_w = (inner_right - inner_left) / per_row
    used_h = rows * row_h
    first_top = (
        top - PANEL_LABEL_H - (height - PANEL_LABEL_H - used_h) / 2 + mm_to_pt(1)
    )

    size = _word_size(
        [shown(word) for word in words],
        item_w - CHECKBOX_ROOM,
        16 if show_pictures else 18,
    )

    for index, word in enumerate(words):
        row, col = divmod(index, per_row)
        # The last row is centred rather than left-aligned, so seven words read
        # as four and three rather than four and a gap.
        in_row = min(per_row, len(words) - row * per_row)
        row_left = inner_left + (per_row - in_row) * item_w / 2
        cx = row_left + (col + 0.5) * item_w
        y_top = first_top - row * row_h
        text = shown(word)
        fitted = _fit(text, TEXT_BOLD, size, item_w - CHECKBOX_ROOM, SQUEEZED_WORD)
        if show_pictures:
            image = clues.get(word)
            if image:
                _draw_image_contain(
                    pdf, image, cx - picture / 2, y_top - picture, picture, picture
                )
            baseline = y_top - picture - mm_to_pt(6.5)
        else:
            baseline = y_top - min(mm_to_pt(7), row_h * 0.7)
        box = fitted * 0.72
        text_w = stringWidth(text, TEXT_BOLD, fitted)
        start = cx - (text_w + box + mm_to_pt(2)) / 2
        _checkbox(pdf, start, baseline, box)
        pdf.setFillColor(INK)
        pdf.setFont(TEXT_BOLD, fitted)
        pdf.drawString(start + box + mm_to_pt(2), baseline, text)


def _draw_footer(pdf: canvas.Canvas, text: str, page: PageSize) -> None:
    _left, bottom, _right, _top = _content_box(page)
    pdf.setFillColor(SOFT_INK)
    pdf.setFont(TEXT, 9)
    pdf.drawCentredString(page[0] / 2, bottom - mm_to_pt(1), text)


def _draw_ring(
    pdf: canvas.Canvas,
    placement: PlacementLike,
    left: float,
    cells_top: float,
    cell: float,
) -> None:
    cells = _cells(placement)

    def centre(rc: tuple[int, int]) -> tuple[float, float]:
        return left + (rc[1] + 0.5) * cell, cells_top - (rc[0] + 0.5) * cell

    x0, y0 = centre(cells[0])
    x1, y1 = centre(cells[-1])
    thickness = cell * 0.78
    length = math.hypot(x1 - x0, y1 - y0) + thickness
    pdf.saveState()
    pdf.translate((x0 + x1) / 2, (y0 + y1) / 2)
    pdf.rotate(math.degrees(math.atan2(y1 - y0, x1 - x0)))
    # Grey and black only: the key is for the grown-up and prints the same on
    # a black-and-white printer as on screen.
    pdf.setStrokeColor(INK)
    pdf.setFillColor(colors.Color(0, 0, 0))
    pdf.setLineWidth(max(1.2, cell * 0.05))
    pdf.setFillAlpha(0.1)
    pdf.roundRect(
        -length / 2, -thickness / 2, length, thickness, thickness / 2, stroke=1, fill=1
    )
    pdf.restoreState()


ANSWER_SEPARATOR = "   ·   "


def answer_lines(words: list[str], width: float) -> list[str]:
    """The answer page's word list, wrapped into centred lines within `width`.

    Ten Christmas words ran straight off both sides of the frame on one line.
    """

    # The fewest lines that fit, with the words shared evenly between them,
    # so ten words read as five and five rather than eight and a stray two.
    for count in range(1, len(words) + 1):
        per_line = math.ceil(len(words) / count)
        lines = [
            ANSWER_SEPARATOR.join(words[i : i + per_line])
            for i in range(0, len(words), per_line)
        ]
        if all(stringWidth(line, TEXT_BOLD, 13) <= width for line in lines):
            return lines
    return list(words)


def _draw_upright_puzzle(
    pdf: canvas.Canvas,
    grid: Sequence[str],
    words: list[str],
    clues: dict[str, bytes | None],
    shown,
    show_pictures: bool,
    title: str,
) -> float:
    """The grid across the page with its words beneath; return the cell size."""

    left, bottom, right, top = _content_box(A4)
    centre = A4[0] / 2
    rows, cols = len(grid), len(grid[0])

    # Every block is measured first, then the spare height is shared out as
    # equal gaps, so a small grid sits in a balanced page rather than at the
    # top of an empty one.
    title_h = _title_height(*title_layout(title, right - left))
    per_row, bank_rows, picture = _bank_layout(
        len(words), right - left - 2 * BANK_PAD, show_pictures
    )
    available = (top - HEADER_H) - (bottom + FOOTER_H) - title_h - INSTRUCTION_H
    bank_h = _bank_height(bank_rows, picture, show_pictures)
    cell, _letter = grid_layout(
        rows,
        cols,
        reserved_height=bank_h
        + 3 * SECTION_GAP
        + HEADER_H
        + title_h
        + INSTRUCTION_H
        + FOOTER_H,
    )
    grid_h = rows * cell + 2 * GRID_PAD
    spare = available - grid_h - bank_h - 2 * SECTION_GAP
    # The grid has already taken every bit of height it can use; whatever is
    # left becomes breathing room, never bigger pictures. The grid is the
    # puzzle and the pictures are only its key.
    gap = SECTION_GAP + max(0.0, spare) / 3

    cursor = top - HEADER_H - max(0.0, spare) / 6
    _draw_title(pdf, title, cursor, A4, outline=True)
    cursor -= title_h
    _draw_instruction(pdf, centre, right - left, cursor)
    cursor -= INSTRUCTION_H + gap
    _draw_grid(pdf, grid, cell, cursor, centre)
    cursor -= grid_h + gap
    if words:
        _draw_word_bank(
            pdf,
            words,
            clues,
            shown,
            show_pictures,
            left=left,
            right=right,
            top=cursor,
            height=bank_h,
            per_row=per_row,
            row_h=_bank_row_height(picture, show_pictures),
            picture=picture,
        )
    return cell


def _draw_landscape_puzzle(
    pdf: canvas.Canvas,
    grid: Sequence[str],
    words: list[str],
    clues: dict[str, bytes | None],
    shown,
    show_pictures: bool,
    title: str,
) -> float:
    """The grid on the left with its words beside it; return the cell size.

    For a car tray, which is wider than it is deep. The words go beside the
    grid because under it they would take the height the letters need.
    """

    page = sideways(A4)
    left, bottom, right, top = _content_box(page)
    rows, cols = len(grid), len(grid[0])

    title_top = top - HEADER_H
    title_h = _draw_title(pdf, title, title_top, page, outline=True)
    body_top = title_top - title_h - mm_to_pt(2)
    body_h = body_top - bottom - FOOTER_H
    cell = min(
        (body_h - 2 * GRID_PAD) / rows,
        ((right - left) * 0.6 - 2 * GRID_PAD) / cols,
        MAX_CELL_PT,
    )
    grid_w = cols * cell + 2 * GRID_PAD
    _draw_grid(pdf, grid, cell, body_top, left + grid_w / 2)

    bank_left = left + grid_w + SECTION_GAP
    _draw_instruction(pdf, (bank_left + right) / 2, right - bank_left, body_top)
    if words:
        # Level with the bottom of the grid, so the two read as one block. The
        # label rides on the panel's top edge, hence the extra room above it.
        bank_top = body_top - INSTRUCTION_H - mm_to_pt(5)
        bank_h = bank_top - (body_top - rows * cell - 2 * GRID_PAD)
        per_row, row_h, picture = _side_bank_layout(
            [shown(word) for word in words],
            right - bank_left - 2 * BANK_PAD,
            bank_h - PANEL_LABEL_H - mm_to_pt(2),
            show_pictures,
        )
        _draw_word_bank(
            pdf,
            words,
            clues,
            shown,
            picture > 0,
            left=bank_left,
            right=right,
            top=bank_top,
            height=bank_h,
            per_row=per_row,
            row_h=row_h,
            picture=picture,
        )
    return cell


def create_wordsearch_pdf(
    puzzle: PuzzleLike,
    *,
    title: str,
    clues: dict[str, bytes | None],
    show_pictures: bool,
    answers: bool = True,
    landscape: bool = False,
) -> bytes:
    _register_fonts()
    grid = puzzle.grid
    rows = len(grid)
    words = [p.display for p in puzzle.placements]
    # Printed in the grid's own case: a four-year-old matches the shapes of
    # letters, and "cat" under a grid of capitals is three shapes she has to
    # translate before she can look for them.
    capitals = any(letter.isupper() for letter in "".join(grid))

    def shown(word: str) -> str:
        return word.upper() if capitals else word.lower()

    page = sideways(A4) if landscape else A4
    left, bottom, right, top = _content_box(page)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=page)
    pdf.setTitle(title)

    _draw_frame(pdf, page)
    _draw_header(pdf, page)
    draw_puzzle = _draw_landscape_puzzle if landscape else _draw_upright_puzzle
    cell = draw_puzzle(pdf, grid, words, clues, shown, show_pictures, title)
    if not answers:
        # Printed double-sided, an answer page lands on the back of the puzzle,
        # and children learn to turn it over; without it the sheet is one page
        # and says nothing about answers.
        pdf.showPage()
        pdf.save()
        return buffer.getvalue()
    _draw_footer(pdf, "Answers are on the next page", page)
    pdf.showPage()

    # Page 2: the key, for the grown-up. Smaller, so it reads as a key rather
    # than a second copy to hand out.
    _draw_frame(pdf, page)
    title_h = _draw_title(pdf, "Answers", top - mm_to_pt(2), page, outline=False)
    lines = answer_lines([shown(w) for w in words], right - left - mm_to_pt(8))
    grid_top = top - mm_to_pt(2) - title_h - SECTION_GAP
    list_h = SECTION_GAP + mm_to_pt(4) + len(lines) * 20
    answer_cell = min(
        cell,
        mm_to_pt(15),
        (grid_top - bottom - list_h - 2 * GRID_PAD) / rows,
    )
    grid_left = _draw_grid(pdf, grid, answer_cell, grid_top, page[0] / 2)
    for placement in puzzle.placements:
        _draw_ring(pdf, placement, grid_left, grid_top - GRID_PAD, answer_cell)
    list_top = grid_top - rows * answer_cell - 2 * GRID_PAD - SECTION_GAP
    pdf.setFillColor(INK)
    pdf.setFont(TEXT_BOLD, 13)
    for index, line in enumerate(lines):
        pdf.drawCentredString(page[0] / 2, list_top - mm_to_pt(4) - index * 20, line)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def preview_png(pdf_bytes: bytes, page: int = 0, zoom: float = 1.5) -> bytes:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
        pixmap = document[page].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        return pixmap.tobytes("png")
