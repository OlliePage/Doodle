"""Small helpers for putting an instruction together."""

from __future__ import annotations

from collections.abc import Sequence

_ORDINALS = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
)


def paragraphs(*parts: str) -> str:
    """The parts that say something, with a blank line between them."""

    return "\n\n".join(part for part in parts if part)


def sentences(*parts: str) -> str:
    """The parts that say something, run together."""

    return " ".join(part.strip() for part in parts if part.strip())


def listed(names: Sequence[str]) -> str:
    return (
        f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else "".join(names)
    )


def ordinal(position: int) -> str:
    return (
        _ORDINALS[position] if position < len(_ORDINALS) else f"number {position + 1}"
    )
