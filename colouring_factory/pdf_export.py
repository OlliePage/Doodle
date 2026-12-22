from __future__ import annotations

from io import BytesIO
from typing import NamedTuple

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .layouts import compute_circle_sheet_plan, fit_contain, fit_inscribed, mm_to_pt
from .models import (
    CalibrationProfile,
    CirclePlacement,
    CircleSheetConfig,
    PageConfig,
)


class _Ring(NamedTuple):
    """A circle as it is sent to the printer, in points. It is an ellipse when
    the printer stretches one way more than the other."""

    centre_x: float
    centre_y: float
    width: float
    height: float

    @property
    def left(self) -> float:
        return self.centre_x - (self.width / 2.0)

    @property
    def bottom(self) -> float:
        return self.centre_y - (self.height / 2.0)


def _ring(
    placement: CirclePlacement, diameter_mm: float, calibration: CalibrationProfile
) -> _Ring:
    return _Ring(
        mm_to_pt(placement.centre_x_mm),
        mm_to_pt(placement.centre_y_mm),
        mm_to_pt(diameter_mm * calibration.x_scale),
        mm_to_pt(diameter_mm * calibration.y_scale),
    )


def _image_dimensions(image_bytes: bytes) -> tuple[int, int]:
    with Image.open(BytesIO(image_bytes)) as image:
        return image.width, image.height


def _draw_image_contain(
    pdf: canvas.Canvas,
    image_bytes: bytes,
    x_pt: float,
    y_pt: float,
    width_pt: float,
    height_pt: float,
) -> None:
    source_w, source_h = _image_dimensions(image_bytes)
    x, y, width, height = fit_contain(
        source_w,
        source_h,
        x_pt,
        y_pt,
        width_pt,
        height_pt,
    )
    pdf.drawImage(
        ImageReader(BytesIO(image_bytes)),
        x,
        y,
        width=width,
        height=height,
        preserveAspectRatio=True,
        anchor="c",
        mask="auto",
    )


def _place_badge_art(
    pdf: canvas.Canvas,
    image_bytes: bytes,
    fit_mode: str,
    safe: _Ring,
    *,
    offset_y: float,
) -> None:
    """Draw the picture in the safe circle, `offset_y` above its middle.

    To keep the whole picture it is fitted to the circle itself. Fitted to a box
    made shorter for the caption and then moved up, its lower corners swing
    outside the circle and are cut off.
    """

    if fit_mode == "fill":
        height = safe.height - (2.0 * offset_y)
        _draw_image_contain(
            pdf,
            image_bytes,
            safe.left,
            safe.centre_y + offset_y - (height / 2.0),
            safe.width,
            height,
        )
        return

    x, y, width, height = fit_inscribed(
        *_image_dimensions(image_bytes),
        safe.centre_x,
        safe.centre_y,
        safe.width,
        safe.height,
        offset_y=offset_y,
    )
    pdf.drawImage(
        ImageReader(BytesIO(image_bytes)), x, y, width=width, height=height, mask="auto"
    )


def _wrap_text(
    text: str, font_name: str, font_size: float, max_width_pt: float
) -> list[str]:
    words = text.split()
    if not words:
        return []

    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if stringWidth(candidate, font_name, font_size) <= max_width_pt:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_centred_caption(
    pdf: canvas.Canvas,
    text: str,
    centre_x_pt: float,
    centre_y_pt: float,
    max_width_pt: float,
    max_height_pt: float,
    preferred_font_size: float,
    font_name: str = "Helvetica-Bold",
    max_lines: int = 3,
) -> None:
    text = text.strip()
    if not text or max_height_pt <= 0:
        return

    font_size = preferred_font_size
    lines: list[str] = []
    while font_size >= 5.0:
        lines = _wrap_text(text, font_name, font_size, max_width_pt)
        leading = font_size * 1.2
        if len(lines) <= max_lines and (len(lines) * leading) <= max_height_pt:
            break
        font_size -= 0.5

    if not lines:
        return

    leading = font_size * 1.2
    block_height = len(lines) * leading
    baseline = centre_y_pt + (block_height / 2.0) - leading + (font_size * 0.15)
    pdf.setFont(font_name, font_size)
    pdf.setFillColor(colors.black)
    for index, line in enumerate(lines[:max_lines]):
        pdf.drawCentredString(centre_x_pt, baseline - (index * leading), line)


def _new_canvas(
    buffer: BytesIO, page_width_mm: float, page_height_mm: float, title: str
) -> canvas.Canvas:
    pdf = canvas.Canvas(
        buffer,
        pagesize=(mm_to_pt(page_width_mm), mm_to_pt(page_height_mm)),
        pageCompression=1,
    )
    pdf.setTitle(title)
    pdf.setAuthor("Doodle")
    pdf.setSubject("Print-ready colouring artwork with deterministic dimensions")
    return pdf


def create_page_pdf(image_bytes: bytes, config: PageConfig) -> bytes:
    if config.page_width_mm <= 0 or config.page_height_mm <= 0:
        raise ValueError("Page dimensions must be positive.")
    if (2 * config.margin_mm) >= min(config.page_width_mm, config.page_height_mm):
        raise ValueError("The margin is too large for the selected page.")

    buffer = BytesIO()
    pdf = _new_canvas(
        buffer, config.page_width_mm, config.page_height_mm, "Colouring page"
    )

    page_w = mm_to_pt(config.page_width_mm)
    page_h = mm_to_pt(config.page_height_mm)
    margin = mm_to_pt(config.margin_mm)
    caption_height = mm_to_pt(config.caption_area_mm) if config.caption.strip() else 0.0

    art_x = margin
    art_y = margin + caption_height
    art_w = page_w - (2.0 * margin)
    art_h = page_h - (2.0 * margin) - caption_height
    if art_h <= 0:
        raise ValueError("The caption area leaves no room for artwork.")

    _draw_image_contain(pdf, image_bytes, art_x, art_y, art_w, art_h)

    if config.caption.strip():
        _draw_centred_caption(
            pdf,
            config.caption,
            page_w / 2.0,
            margin + (caption_height / 2.0),
            art_w,
            caption_height * 0.85,
            config.caption_font_size_pt,
        )

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def create_circle_sheet_pdf(
    image_bytes: bytes,
    config: CircleSheetConfig,
    calibration: CalibrationProfile | None = None,
) -> tuple[bytes, int]:
    calibration = calibration or CalibrationProfile()
    plan = compute_circle_sheet_plan(config, calibration)
    if not plan.placements:
        raise ValueError("No circles fit on the selected page with these dimensions.")

    buffer = BytesIO()
    pdf = _new_canvas(
        buffer, config.page_width_mm, config.page_height_mm, "Circular colouring sheet"
    )
    for placement in plan.placements:
        safe, finished, cut = (
            _ring(placement, diameter_mm, calibration)
            for diameter_mm in (
                config.safe_diameter_mm,
                config.finished_diameter_mm,
                config.cut_diameter_mm,
            )
        )
        _draw_badge(pdf, image_bytes, safe, config)
        if config.show_cut_guide:
            _draw_guide(pdf, cut, grey=0, line_width=0.45)
        # Where the two are the same circle, the cut line already shows it.
        if config.show_finished_guide and (
            abs(config.finished_diameter_mm - config.cut_diameter_mm) > 0.01
        ):
            _draw_guide(pdf, finished, grey=0.45, line_width=0.35, dash=(2, 2))
        if config.show_safe_guide:
            _draw_guide(pdf, safe, grey=0.68, line_width=0.3, dash=(1, 2))

    pdf.showPage()
    pdf.save()
    return buffer.getvalue(), len(plan.placements)


def _draw_badge(
    pdf: canvas.Canvas, image_bytes: bytes, safe: _Ring, config: CircleSheetConfig
) -> None:
    """One badge's picture and caption, with anything outside `safe` cut off."""

    pdf.saveState()
    clip = pdf.beginPath()
    # Takes a corner and a size, where canvas.ellipse takes two corners.
    clip.ellipse(safe.left, safe.bottom, safe.width, safe.height)
    pdf.clipPath(clip, stroke=0, fill=0)

    caption_height = safe.height * 0.24 if config.caption.strip() else 0.0
    _place_badge_art(
        pdf, image_bytes, config.fit_mode, safe, offset_y=caption_height / 2.0
    )
    _draw_centred_caption(
        pdf,
        config.caption,
        safe.centre_x,
        safe.bottom + (caption_height / 2.0),
        safe.width * 0.80,
        caption_height * 0.75,
        config.caption_font_size_pt,
        max_lines=2,
    )
    pdf.restoreState()


def _draw_guide(
    pdf: canvas.Canvas,
    ring: _Ring,
    *,
    grey: float,
    line_width: float,
    dash: tuple[int, ...] = (),
) -> None:
    pdf.setStrokeColor(colors.Color(grey, grey, grey))
    pdf.setLineWidth(line_width)
    pdf.setDash(*dash)
    pdf.ellipse(
        ring.left,
        ring.bottom,
        ring.left + ring.width,
        ring.bottom + ring.height,
        stroke=1,
        fill=0,
    )


def _draw_note(
    pdf: canvas.Canvas, text: str, page_width: float, y: float, *, font_size: int
) -> None:
    pdf.setFont("Helvetica", font_size)
    left = mm_to_pt(18)
    leading = {10: 13, 9: 11}[font_size]
    for line in _wrap_text(text, "Helvetica", font_size, page_width - (2 * left)):
        pdf.drawString(left, y, line)
        y -= leading


def create_calibration_pdf() -> bytes:
    """Create an uncompensated A4 page for measuring printer scaling."""

    page_width_mm = 210.0
    page_height_mm = 297.0
    buffer = BytesIO()
    pdf = _new_canvas(buffer, page_width_mm, page_height_mm, "Printer calibration")

    page_w = mm_to_pt(page_width_mm)
    page_h = mm_to_pt(page_height_mm)
    pdf.setStrokeColor(colors.black)
    pdf.setFillColor(colors.black)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(mm_to_pt(18), page_h - mm_to_pt(22), "Doodle printer calibration")
    instruction = (
        "Print at Actual size / 100%. Disable Fit, Shrink and Scale to printable area. "
        "Measure the lines between the outer faces of the end ticks."
    )
    _draw_note(pdf, instruction, page_w, page_h - mm_to_pt(31), font_size=10)

    # 100 mm horizontal line.
    x0 = mm_to_pt(25)
    y0 = page_h - mm_to_pt(70)
    length = mm_to_pt(100)
    tick = mm_to_pt(4)
    pdf.setLineWidth(1.0)
    pdf.line(x0, y0, x0 + length, y0)
    pdf.line(x0, y0 - tick, x0, y0 + tick)
    pdf.line(x0 + length, y0 - tick, x0 + length, y0 + tick)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawCentredString(x0 + (length / 2), y0 + mm_to_pt(5), "100 mm horizontal")

    # 100 mm vertical line.
    vx = mm_to_pt(35)
    vy = page_h - mm_to_pt(205)
    pdf.line(vx, vy, vx, vy + length)
    pdf.line(vx - tick, vy, vx + tick, vy)
    pdf.line(vx - tick, vy + length, vx + tick, vy + length)
    pdf.saveState()
    pdf.translate(vx - mm_to_pt(7), vy + (length / 2))
    pdf.rotate(90)
    pdf.drawCentredString(0, 0, "100 mm vertical")
    pdf.restoreState()

    # 58 mm circle and 20 mm square.
    circle_cx = mm_to_pt(150)
    circle_cy = page_h - mm_to_pt(125)
    diameter = mm_to_pt(58)
    pdf.circle(circle_cx, circle_cy, diameter / 2.0, stroke=1, fill=0)
    pdf.drawCentredString(
        circle_cx, circle_cy + (diameter / 2.0) + mm_to_pt(5), "58 mm circle"
    )

    square_x = mm_to_pt(125)
    square_y = page_h - mm_to_pt(225)
    square = mm_to_pt(20)
    pdf.rect(square_x, square_y, square, square, stroke=1, fill=0)
    pdf.drawString(
        square_x + square + mm_to_pt(5), square_y + mm_to_pt(7), "20 mm square"
    )

    footer = (
        "Enter the measured horizontal and vertical 100 mm lengths in the app. "
        "The resulting profile compensates future circular badge-sheet output."
    )
    _draw_note(pdf, footer, page_w, mm_to_pt(25), font_size=9)

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
