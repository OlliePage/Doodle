"""Print scale: measuring what a printer does to an exact page, and undoing it."""

from __future__ import annotations

import streamlit as st

from colouring_factory.calibration import profile_from_measurements
from colouring_factory.models import CalibrationProfile
from colouring_factory.pdf_export import create_calibration_pdf
from colouring_factory.storage import change_settings, load_settings
from interface.printing import cached_preview, render_print_help, send_to_printer


def saved_calibration() -> CalibrationProfile:
    return CalibrationProfile.from_dict(load_settings().get("calibration"))


@st.cache_data(show_spinner=False)
def _calibration_pdf() -> bytes:
    return create_calibration_pdf()


def render_print_scale() -> None:
    saved = saved_calibration()
    st.header("Print scale")
    st.write(
        "PDF geometry is exact, but printer software may rescale it. This page measures that final physical distortion."
    )

    calibration_bytes = _calibration_pdf()
    preview_col, action_col = st.columns([2, 1])
    with preview_col:
        st.image(cached_preview(calibration_bytes, dpi=95), width="stretch")
    with action_col:
        if st.button(
            "Print the calibration page",
            type="primary",
            width="stretch",
            icon=":material/print:",
            key="print_calibration",
        ):
            send_to_printer(calibration_bytes)
        st.markdown(
            "1. Print at **Actual size / 100%**.\n\n"
            "2. Measure both 100 mm lines.\n\n"
            "3. Enter the measured lengths below."
        )
        render_print_help(
            calibration_bytes,
            file_name="doodle-printer-calibration.pdf",
            key="calibration",
            scale_note=False,
        )

    measure_1, measure_2 = st.columns(2)
    with measure_1:
        measured_x = st.number_input(
            "Measured horizontal line (mm)", 50.0, 150.0, 100.0, 0.1
        )
        offset_x = st.number_input(
            "Optional horizontal offset (mm)",
            -20.0,
            20.0,
            saved.x_offset_mm,
            0.1,
        )
    with measure_2:
        measured_y = st.number_input(
            "Measured vertical line (mm)", 50.0, 150.0, 100.0, 0.1
        )
        offset_y = st.number_input(
            "Optional vertical offset (mm)",
            -20.0,
            20.0,
            saved.y_offset_mm,
            0.1,
        )

    proposed = profile_from_measurements(
        float(measured_x),
        float(measured_y),
        x_offset_mm=float(offset_x),
        y_offset_mm=float(offset_y),
    )
    result_1, result_2 = st.columns(2)
    result_1.metric(
        "Proposed horizontal compensation", f"{proposed.x_scale * 100:.3f}%"
    )
    result_2.metric("Proposed vertical compensation", f"{proposed.y_scale * 100:.3f}%")

    save_cal_col, reset_cal_col = st.columns(2)
    with save_cal_col:
        if st.button("Save calibration profile", type="primary", width="stretch"):
            change_settings({"calibration": proposed.to_dict()})
            st.rerun()
    with reset_cal_col:
        if st.button("Reset to 100%", width="stretch"):
            change_settings({"calibration": CalibrationProfile().to_dict()})
            st.rerun()

    st.caption(
        "Calibration is optional and is only applied when you tick Apply saved calibration on a circle sheet. "
        "Always test one sheet before a large batch."
    )


def render_calibration_summary() -> None:
    saved = saved_calibration()
    st.markdown("### Print calibration")
    st.metric("Horizontal scale", f"{saved.x_scale * 100:.3f}%")
    st.metric("Vertical scale", f"{saved.y_scale * 100:.3f}%")
    if abs(saved.x_offset_mm) > 0.001 or abs(saved.y_offset_mm) > 0.001:
        st.caption(
            f"Offset: x {saved.x_offset_mm:+.2f} mm, y {saved.y_offset_mm:+.2f} mm"
        )
