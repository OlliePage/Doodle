"""Sending a PDF to the printer, or saving it."""

from __future__ import annotations

import streamlit as st

from colouring_factory.browser_print import print_trigger_html
from colouring_factory.preview import render_pdf_preview


def send_to_printer(pdf_bytes: bytes) -> None:
    """Open the browser's print dialogue on this PDF.

    Downloading was never the point of these files. Every layout in Doodle is
    measured in millimetres for a printer, so the button that finishes the job
    has to reach the print dialogue rather than the Downloads folder.
    """

    nonce = int(st.session_state.get("print_nonce", 0)) + 1
    st.session_state.print_nonce = nonce
    st.html(
        print_trigger_html(pdf_bytes, nonce=f"doodle-print-{nonce}"),
        unsafe_allow_javascript=True,
    )


@st.cache_data(show_spinner=False)
def cached_preview(pdf_bytes: bytes, dpi: int = 115) -> bytes:
    return render_pdf_preview(pdf_bytes, dpi=dpi)


def render_export_row(
    pdf_bytes: bytes, *, file_name: str, key: str, label: str
) -> None:
    """The two things anyone wants from a finished picture, side by side.

    Saving the PDF used to live inside the "Nothing happened when I pressed
    print" panel, as the consolation prize for a browser that refused a print
    dialogue. It is not a consolation prize — wanting the file is as ordinary
    as wanting the printer, whether to print it somewhere else, keep it, or
    send it to somebody. It stands beside printing now, and the panel below
    keeps its own copy for the case it was written for.
    """

    print_col, save_col = st.columns(2)
    with print_col:
        if st.button(
            label,
            type="primary",
            width="stretch",
            icon=":material/print:",
            key=f"print_{key}",
        ):
            send_to_printer(pdf_bytes)
    with save_col:
        st.download_button(
            "Save as a PDF",
            data=pdf_bytes,
            file_name=file_name,
            mime="application/pdf",
            width="stretch",
            icon=":material/download:",
            key=f"save_pdf_{key}",
        )


def render_print_help(
    pdf_bytes: bytes, *, file_name: str, key: str, scale_note: bool = True
) -> None:
    """The scale warning, and a way out when the browser blocks printing."""

    if scale_note:
        st.caption(
            "In the print dialogue set Scale to 100% (Actual size) and turn off "
            "Fit to page, or the sizes will not come out as measured."
        )
    with st.expander("Nothing happened when I pressed print"):
        st.write(
            "Some browsers refuse to open a print dialogue on a page's behalf. "
            "Save the PDF and print it from Preview or Adobe Reader instead, "
            "using the same Actual size setting."
        )
        st.download_button(
            "Download the PDF",
            data=pdf_bytes,
            file_name=file_name,
            mime="application/pdf",
            width="stretch",
            key=f"download_pdf_{key}",
            icon=":material/download:",
        )
