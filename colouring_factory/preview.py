from __future__ import annotations

import pymupdf


def render_pdf_preview(pdf_bytes: bytes, dpi: int = 120) -> bytes:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
        scale = max(0.5, dpi / 72.0)
        pixmap = document.load_page(0).get_pixmap(
            matrix=pymupdf.Matrix(scale, scale), alpha=False
        )
        return pixmap.tobytes("png")
