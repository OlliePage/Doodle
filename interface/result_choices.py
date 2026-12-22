"""Choosing between the pictures drawn from one idea."""

from __future__ import annotations

import streamlit as st

from colouring_factory.models import GeneratedArtwork
from interface.artwork import adopt_artwork, prepare_outputs, prepare_pair_outputs


def scenes_with_grown_up_versions() -> list[GeneratedArtwork]:
    """Every scene just drawn, when there are several and each was to have a
    grown-up version. Those are laid out as scenes rather than alternatives."""

    candidates = st.session_state.candidates
    paired = any(scene.grown_up for scene in candidates)
    return candidates if len(candidates) > 1 and paired else []


def _use_candidate(candidate: GeneratedArtwork) -> None:
    adopt_artwork(
        candidate,
        st.session_state.current_metadata.get("concept", "Doodle"),
        characters=candidate.metadata.get("characters", []),
    )
    # Its own grown-up sheet or none, never the one from the scene before.
    st.session_state.pair_raw = candidate.grown_up
    prepare_outputs()
    prepare_pair_outputs()


def render_scenes(scenes: list[GeneratedArtwork]) -> None:
    """Every scene, each beside its own grown-up version.

    Above the open scene rather than below it. Underneath, three scenes looked
    like one with some leftovers at the bottom of the page.
    """

    st.caption(
        "Each scene has a page for the children and a grown-up version of it. "
        "Open a scene to print it, colour it in or change it. History keeps the "
        "scenes you open."
    )
    for index, (column, scene) in enumerate(zip(st.columns(len(scenes)), scenes)):
        with column.container(border=True):
            st.markdown(f"**Scene {index + 1}**")
            theirs, yours = st.columns(2)
            theirs.image(scene.image_bytes, caption="Theirs", width="stretch")
            if scene.grown_up:
                yours.image(scene.grown_up, caption="Yours", width="stretch")
            else:
                yours.caption("The grown-up version was not drawn.")
            is_open = scene.image_bytes == st.session_state.current_raw
            st.button(
                "Open below" if is_open else "Open this scene",
                key=f"quick_candidate_{index}",
                width="stretch",
                disabled=is_open,
                on_click=_use_candidate,
                args=(scene,),
            )
    _render_how_these_differ(scenes, "Scene")
    for number, scene in enumerate(scenes, start=1):
        if scene.image_bytes == st.session_state.current_raw:
            st.subheader(f"Scene {number}")


def render_alternatives() -> None:
    """The other readings of the same idea, when more than one was drawn."""

    candidates = st.session_state.candidates
    if len(candidates) < 2:
        return

    st.caption("Doodle drew these from the same idea. Tap one to work on it instead.")
    columns = st.columns(len(candidates))
    for index, candidate in enumerate(candidates):
        with columns[index]:
            st.image(candidate.image_bytes, width="stretch")
            chosen = candidate.image_bytes == st.session_state.current_raw
            if st.button(
                "Showing" if chosen else "Use this one",
                key=f"quick_candidate_{index}",
                width="stretch",
                disabled=chosen,
            ):
                _use_candidate(candidate)
                st.rerun()

    _render_how_these_differ(candidates, "Picture")


def _render_how_these_differ(candidates: list[GeneratedArtwork], called: str) -> None:
    with st.expander("How these differ"):
        for index, candidate in enumerate(candidates, start=1):
            st.markdown(f"**{called} {index}**")
            st.caption(
                candidate.metadata.get("brief") or "Drawn from the idea as written."
            )
            if candidate.metadata.get("faces"):
                st.caption(f"Faces: {candidate.metadata['faces']}")
