"""Doodle Studio's third step: a page of an exact size, ready to print."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import NamedTuple

import streamlit as st

from colouring_factory.layouts import (
    compute_circle_sheet_plan,
    largest_margin_that_fits,
)
from colouring_factory.models import (
    CalibrationProfile,
    CircleSheetConfig,
    CustomPageConfig,
    FullPageConfig,
)
from colouring_factory.pdf_export import (
    create_circle_sheet_pdf,
    create_custom_page_pdf,
    create_full_page_pdf,
)
from interface.artwork import slug
from interface.badge import cached_badge_preview
from interface.print_scale import saved_calibration
from interface.printing import cached_preview, render_export_row, render_print_help
from interface.problems import show_guidance


class _Layout(NamedTuple):
    """What the form asks for, and how to describe and name the result."""

    config: FullPageConfig | CircleSheetConfig | CustomPageConfig
    summary: str
    filename: str
    calibration: CalibrationProfile = CalibrationProfile()

    def signature(self, picture: bytes) -> str:
        """Changes when anything that would change the PDF does."""

        asked_for = {
            "kind": type(self.config).__name__,
            "config": asdict(self.config),
            "calibration": self.calibration.to_dict(),
        }
        digest = hashlib.sha256(picture)
        digest.update(json.dumps(asked_for, sort_keys=True).encode())
        return digest.hexdigest()

    def build(self, picture: bytes) -> tuple[bytes, str]:
        """The PDF, and what it holds."""

        if isinstance(self.config, CircleSheetConfig):
            pdf, count = create_circle_sheet_pdf(picture, self.config, self.calibration)
            return pdf, f"{self.summary}; exported {count}"
        if isinstance(self.config, FullPageConfig):
            return create_full_page_pdf(picture, self.config), self.summary
        return create_custom_page_pdf(picture, self.config), self.summary


def _full_page() -> _Layout:
    c1, c2, c3 = st.columns(3)
    with c1:
        orientation = st.selectbox("Orientation", ["Portrait", "Landscape"])
    with c2:
        margin_mm = st.number_input("Margin (mm)", 5.0, 40.0, 12.0, 0.5)
    with c3:
        caption_size = st.number_input("Caption size (pt)", 7.0, 36.0, 17.0, 0.5)
    caption = st.text_input("Caption (optional)", value="")
    page_w, page_h = (210.0, 297.0) if orientation == "Portrait" else (297.0, 210.0)
    return _Layout(
        FullPageConfig(
            page_width_mm=page_w,
            page_height_mm=page_h,
            margin_mm=float(margin_mm),
            caption=caption,
            caption_font_size_pt=float(caption_size),
            caption_area_mm=27.0,
        ),
        summary=f"A4 {orientation.lower()}: {page_w:g} x {page_h:g} mm",
        filename=f"{slug(st.session_state.current_title)}-a4.pdf",
    )


def _custom_page() -> _Layout:
    custom_1, custom_2, custom_3 = st.columns(3)
    with custom_1:
        custom_w = st.number_input("PDF page width (mm)", 20.0, 500.0, 100.0, 0.1)
    with custom_2:
        custom_h = st.number_input("PDF page height (mm)", 20.0, 500.0, 100.0, 0.1)
    with custom_3:
        custom_margin = st.number_input("Margin (mm)", 0.0, 80.0, 5.0, 0.5)
    custom_caption = st.text_input("Caption (optional)", value="")
    custom_caption_size = st.number_input("Caption size (pt)", 5.0, 30.0, 11.0, 0.5)
    return _Layout(
        CustomPageConfig(
            page_width_mm=float(custom_w),
            page_height_mm=float(custom_h),
            margin_mm=float(custom_margin),
            caption=custom_caption,
            caption_font_size_pt=float(custom_caption_size),
            caption_area_mm=16.0,
        ),
        summary=f"Custom PDF page: {custom_w:g} x {custom_h:g} mm",
        filename=(
            f"{slug(st.session_state.current_title)}-{custom_w:g}x{custom_h:g}mm.pdf"
        ),
    )


def _circle_sheet(picture: bytes) -> _Layout:
    row_1 = st.columns(4)
    with row_1[0]:
        finished = st.number_input("Finished face (mm)", 10.0, 180.0, 58.0, 0.1)
    with row_1[1]:
        cut = st.number_input(
            "Paper cut diameter (mm)",
            10.0,
            200.0,
            58.0,
            0.1,
            help="Use the paper-template diameter specified by the badge press, which may exceed the finished face.",
        )
    with row_1[2]:
        safe = st.number_input("Safe artwork diameter (mm)", 5.0, 180.0, 50.0, 0.1)
    with row_1[3]:
        copies = st.number_input(
            "Copies",
            0,
            100,
            0,
            1,
            help="Leave at zero to fill the sheet with as many as fit.",
        )

    row_2 = st.columns(4)
    with row_2[0]:
        sheet_margin = st.number_input(
            "Outer margin (mm)", 0.0, 40.0, 10.0, 0.5, key="circle_margin_mm"
        )
    with row_2[1]:
        gap = st.number_input("Gap between cuts (mm)", 0.0, 30.0, 5.0, 0.5)
    with row_2[2]:
        apply_calibration = st.checkbox("Apply saved calibration", value=False)
    with row_2[3]:
        circle_caption_size = st.number_input("Caption size (pt)", 5.0, 16.0, 7.5, 0.5)

    circle_caption = st.text_input("Caption (optional)", value="")
    guide_1, guide_2, guide_3 = st.columns(3)
    with guide_1:
        show_cut = st.checkbox("Show cut line", value=True)
    with guide_2:
        show_finished = st.checkbox("Show finished-face guide", value=False)
    with guide_3:
        show_safe = st.checkbox("Show safe-area guide", value=False)

    fit_choice = st.segmented_control(
        "Artwork fit",
        ["Fit the whole picture", "Fill the circle"],
        default="Fit the whole picture",
        help="Filling the circle draws the picture larger but cuts off its corners.",
    )

    config = CircleSheetConfig(
        finished_diameter_mm=float(finished),
        cut_diameter_mm=float(cut),
        safe_diameter_mm=float(safe),
        margin_mm=float(sheet_margin),
        gap_mm=float(gap),
        copies=int(copies),
        caption=circle_caption,
        caption_font_size_pt=float(circle_caption_size),
        show_cut_guide=show_cut,
        show_finished_guide=show_finished,
        show_safe_guide=show_safe,
        fit_mode="fill" if fit_choice == "Fill the circle" else "inscribe",
    )
    calibration = saved_calibration() if apply_calibration else CalibrationProfile()
    try:
        plan = compute_circle_sheet_plan(config, calibration)
    except ValueError as exc:
        if "diameter" in str(exc).lower():
            show_guidance("invalid_circle_geometry", detail=str(exc))
        else:
            _explain_no_room(config, calibration, detail=str(exc))
        summary = "Invalid circle layout"
    else:
        st.markdown(
            f'<div class="geometry-box"><strong>{plan.capacity}</strong> circles fit on the sheet '
            f"({plan.columns} columns x {plan.rows} rows). "
            f"This export will contain <strong>{len(plan.placements)}</strong>.</div>",
            unsafe_allow_html=True,
        )
        summary = (
            f"A4 circle sheet: finished {finished:g} mm; cut {cut:g} mm; "
            f"safe {safe:g} mm; {len(plan.placements)} copies"
        )
        # A sheet that holds nothing is reported as a zero-capacity plan
        # rather than raised as an error, so it needs explaining here.
        if not plan.placements:
            _explain_no_room(config, calibration)
            summary = "No badges fit this sheet"
        _render_one_badge(picture, config, calibration)
    return _Layout(
        config,
        summary=summary,
        filename=f"{slug(st.session_state.current_title)}-{finished:g}mm-circles.pdf",
        calibration=calibration,
    )


def _explain_no_room(
    config: CircleSheetConfig, calibration: CalibrationProfile, *, detail: str = ""
) -> None:
    suggested = largest_margin_that_fits(config, calibration)
    if suggested is None:
        show_guidance("badge_too_large", detail=detail)
        return
    show_guidance("no_circles_fit", detail=detail, suggested_margin_mm=suggested)
    st.button(
        f"Set the margin to {suggested:g} mm",
        width="stretch",
        icon=":material/straighten:",
        key=f"apply_margin_{suggested:g}",
        on_click=_apply_sheet_margin,
        args=(suggested,),
    )


def _apply_sheet_margin(value_mm: float) -> None:
    """Set the outer-margin widget's value.

    Assigning to a widget's session-state key from the script body raises, because
    the widget has already been instantiated by the time the click is handled. A
    callback runs before the rerun, while the key is still free.
    """

    st.session_state.circle_margin_mm = float(value_mm)


def _render_one_badge(
    picture: bytes, config: CircleSheetConfig, calibration: CalibrationProfile
) -> None:
    badge_col, legend_col = st.columns([1, 1])
    with badge_col:
        try:
            st.image(
                cached_badge_preview(picture, config, calibration),
                caption="One badge, actual proportions",
                width="stretch",
            )
        except (ValueError, RuntimeError) as exc:
            st.info(str(exc))
    with legend_col, st.container(border=True):
        st.markdown("**Solid line** — where the paper is cut.")
        st.markdown("**Dashed line** — the visible face once pressed.")
        st.markdown("**Dotted line** — keep faces, eyes and text inside this.")
        if config.fit_mode == "inscribe":
            st.caption(
                "The whole picture is fitted inside the dotted circle, "
                "so nothing is lost when the badge is made."
            )
        else:
            st.caption(
                "The picture fills the circle, so its four corners are "
                "cut away. Switch to Fit the whole picture to keep them."
            )


def render_layout_step(picture: bytes) -> None:
    st.divider()
    st.markdown(
        '<div class="step-label">Step 3 · Define the physical layout</div>',
        unsafe_allow_html=True,
    )
    chosen = st.radio(
        "Output format",
        ["A4 colouring page", "A4 circle sheet", "Custom-size page"],
        horizontal=True,
    )
    if chosen == "A4 colouring page":
        layout = _full_page()
    elif chosen == "A4 circle sheet":
        layout = _circle_sheet(picture)
    else:
        layout = _custom_page()

    signature = layout.signature(picture)
    if st.button("Build print-ready PDF", type="primary", width="stretch"):
        try:
            pdf, summary = layout.build(picture)
        except ValueError as exc:
            show_guidance("pdf_failed", detail=str(exc))
        else:
            st.session_state.pdf_bytes = pdf
            st.session_state.pdf_filename = layout.filename
            st.session_state.pdf_summary = summary
            st.session_state.pdf_signature = signature

    if st.session_state.pdf_bytes:
        if st.session_state.pdf_signature == signature:
            _render_built_pdf()
        else:
            st.warning(
                "The artwork or layout settings have changed since this PDF was built. Build it again before printing."
            )


def _render_built_pdf() -> None:
    pdf = st.session_state.pdf_bytes
    st.subheader("Print preview")
    try:
        st.image(cached_preview(pdf), width="stretch")
    except RuntimeError as exc:
        st.info(str(exc))
    st.markdown(
        f'<div class="geometry-box"><strong>Geometry:</strong> '
        f"{st.session_state.pdf_summary}</div>",
        unsafe_allow_html=True,
    )
    filename = st.session_state.pdf_filename
    render_export_row(pdf, file_name=filename, key="studio", label="Print this layout")
    render_print_help(pdf, file_name=filename, key="studio")
