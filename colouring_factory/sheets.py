"""Cutting single heads out of a character sheet, to trace one at a time."""

from __future__ import annotations

from io import BytesIO
from itertools import pairwise

import numpy as np
from PIL import Image

# How far from its expected place a gap between two heads may be, as a share of
# one cell. The heads are asked to be evenly spaced and nearly are.
_SLACK = 0.12
_HEAD_EDGE_PX = 1024
# Darker than the paper's own texture, so part of the drawing.
_INK = 40
_MARGIN = 0.06


def _cuts(ink: np.ndarray, parts: int) -> list[int]:
    """Where to cut a strip into `parts`: the emptiest line near each even share."""

    length = len(ink)
    cell = length / parts
    cuts = [0]
    for part in range(1, parts):
        start = round((part - _SLACK) * cell)
        stop = round((part + _SLACK) * cell)
        window = ink[start:stop]
        # The middle of the emptiest run, not its first line, which would sit
        # hard against somebody's shoulder.
        empty = np.flatnonzero(window <= window.min() + 1.0)
        cuts.append(start + int(empty[len(empty) // 2]))
    return [*cuts, length]


def cut_heads(sheet: bytes, *, across: int, down: int = 1) -> list[bytes]:
    """Every head on a sheet as its own square picture, in reading order."""

    with Image.open(BytesIO(sheet)) as opened:
        image = opened.convert("L")
    darkness = 255.0 - np.asarray(image, dtype=np.float32)
    rows = _cuts(darkness.mean(axis=1), down)
    heads = []
    for top, bottom in pairwise(rows):
        columns = _cuts(darkness[top:bottom].mean(axis=0), across)
        for left, right in pairwise(columns):
            # Centred on the head, which is rarely in the middle of its cell.
            ink = Image.fromarray(
                ((darkness[top:bottom, left:right] > _INK) * 255).astype(np.uint8)
            ).getbbox() or (0, 0, right - left, bottom - top)
            head = image.crop(
                (left + ink[0], top + ink[1], left + ink[2], top + ink[3])
            )
            edge = round(max(head.size) * (1 + 2 * _MARGIN))
            square = Image.new("L", (edge, edge), 255)
            square.paste(head, ((edge - head.width) // 2, (edge - head.height) // 2))
            buffer = BytesIO()
            square.resize((_HEAD_EDGE_PX, _HEAD_EDGE_PX), Image.LANCZOS).save(
                buffer, "PNG"
            )
            heads.append(buffer.getvalue())
    return heads
