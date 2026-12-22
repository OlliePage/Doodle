"""Pages of real people: a pencil drawing first, then a tracing of it."""

from __future__ import annotations

import streamlit as st

from colouring_factory import generators
from colouring_factory.models import GeneratedArtwork
from colouring_factory.prompts import build_traced_page_prompt
from colouring_factory.providers import ProviderSpec
from interface.services import service_in_use


def traced_size(spec: ProviderSpec, *, square: bool = False) -> str:
    if square:
        return spec.traced_square_size or spec.square_size
    return spec.traced_portrait_size or spec.portrait_size


def pencil_draft(key: tuple, **request) -> bytes:
    """The pencil drawing to trace, kept until it has been traced.

    It is paid for by the time the tracing is asked for. Should that fail,
    trying again traces the drawing already made instead of buying another.
    """

    kept = st.session_state.get("untraced_draft")
    if kept and kept[0] == key:
        return kept[1]
    draft = generators.refine_with_provider(**request).image_bytes
    st.session_state.untraced_draft = (key, draft)
    return draft


def trace_page(
    draft: bytes,
    people: tuple[tuple[str, bytes], ...],
    *,
    level: str,
    style: str,
    model: str,
    quality: str,
    target: str = "A4 page",
) -> GeneratedArtwork:
    """A pencil drawing of real people, traced into a page to colour."""

    provider_id, spec, api_key = service_in_use()
    people = people[: max(spec.max_reference_images - 1, 0)]
    artwork = generators.refine_with_provider(
        provider_id=provider_id,
        api_key=api_key,
        prompt=build_traced_page_prompt(
            [name for name, _sheet in people],
            age_profile=level,
            style_name=style,
            target=target,
        ),
        reference_images=(draft, *(sheet for _name, sheet in people)),
        model=model,
        size=traced_size(spec, square=target == "Round badge"),
        quality=quality,
    )
    # What decides, now and whenever it is reopened, how it is cleaned.
    artwork.metadata["traced"] = True
    st.session_state.untraced_draft = None
    return artwork


def draw_from_pictures(
    request: dict,
    people: tuple[tuple[str, bytes], ...],
    *,
    draft_key: tuple,
    level: str,
    style: str,
    target: str,
) -> GeneratedArtwork:
    """One picture from a request that carries pictures: in pencil and then
    traced where there are real people in it, and drawn outright otherwise."""

    if not people:
        return generators.refine_with_provider(**request)
    return trace_page(
        pencil_draft(draft_key, **request),
        people,
        level=level,
        style=style,
        model=request["model"],
        quality=request["quality"],
        target=target,
    )
