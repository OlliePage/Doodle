"""The questions asked about a character, the same whether adding or editing."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from colouring_factory.characters import CHARACTER_KINDS, Character

# The control speaks the way a parent would ("A toy"); the storage layer speaks
# its own fixed vocabulary.
_KIND_LABELS = dict(
    zip(("A person", "A toy", "Something else"), CHARACTER_KINDS, strict=True)
)

# The short fields Ollie chose on 2 December 2026. Age and height set sizes in
# a group scene, which nothing told the model before.
_DETAIL_BOXES = (
    ("age", "Age", "2"),
    ("height", "Height", "Shorter than Naomi"),
    ("usually", "Usually wears or carries", "A star hairclip, blue dungarees"),
    ("never", "Never draw them with", "A fringe, freckles"),
    ("other", "Anything else", "Loves dinosaurs, a gap in her front teeth"),
)


def kind_picker(*, key: str, kind: str = "person") -> str:
    label_for = {kind: label for label, kind in _KIND_LABELS.items()}
    chosen = st.segmented_control(
        "What are they",
        list(_KIND_LABELS),
        default=label_for.get(kind, "A person"),
        key=key,
    )
    # Tapping the chosen one again clears it, which leaves a person.
    return _KIND_LABELS.get(chosen or "A person", "person")


def description_boxes(
    key_for: Callable[[str], str],
    character: Character | None = None,
    *,
    looks_help: str,
) -> dict[str, str]:
    """What each box now holds, by the name of the field it is saved in."""

    def saved(field: str) -> str:
        return getattr(character, field, "")

    words = {
        "marks": st.text_area(
            "Always has",
            value=saved("marks"),
            key=key_for("marks"),
            height=90,
            placeholder="Short curly hair with a side parting, round glasses.",
        )
    }
    age_col, height_col = st.columns(2)
    for (field, label, example), column in zip(
        _DETAIL_BOXES, (age_col, height_col, st, st, st), strict=True
    ):
        words[field] = column.text_input(
            label, value=saved(field), key=key_for(field), placeholder=example
        )
    words["appearance"] = st.text_area(
        "How they really look",
        value=saved("appearance"),
        key=key_for("appearance"),
        height=90,
        placeholder="Brown eyes, wavy dark-brown hair to her shoulders, light-brown skin.",
        help=looks_help,
    )
    return words
