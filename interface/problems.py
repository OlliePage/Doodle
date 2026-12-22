"""Saying what went wrong, and which control puts it right."""

from __future__ import annotations

from datetime import date, datetime

import streamlit as st

from colouring_factory import model_watch
from colouring_factory.guidance import guidance_for


def forget_shown_problems() -> None:
    st.session_state.problems_from = model_watch.now()


def _new_problems() -> list[dict[str, str]]:
    """What went wrong while making the thing now on screen, once each."""

    found = model_watch.problems(since=st.session_state.problems_from)
    return list({(p["what"], p["why"]): p for p in found}.values())


def because(feature: str) -> str:
    """The reason to end a screen's own warning with, when one is known."""

    reasons = [p["why"] for p in _new_problems() if p["feature"] == feature]
    return f" {reasons[-1]}" if reasons else ""


def render_new_problems(*, already_said: tuple[str, ...] = ()) -> None:
    lines = [
        f"{p['what']} {p['why']}"
        for p in _new_problems()
        if p["feature"] not in already_said
    ]
    if lines:
        st.warning("\n\n".join(lines), icon=":material/info:")


def in_words(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def render_problem_record(provider_id: str, spec) -> None:
    """The look-back: what Doodle did without, newest first."""

    with st.expander("Recent problems"):
        kept = model_watch.problems()[-10:]
        if not kept:
            st.caption("Nothing has gone wrong yet.")
        for problem in reversed(kept):
            when = datetime.fromisoformat(problem["at"]).astimezone()
            st.markdown(f"{problem['what']} {problem['why']}")
            st.caption(f"{in_words(when.date())}, {when:%H:%M}")
        checked = model_watch.checked_on(provider_id)
        if checked:
            st.caption(
                f"{spec.label}'s end dates were last read on {in_words(checked)}."
            )


def show_guidance(code: str, *, detail: str = "", **context) -> None:
    """Explain a failure and name the control that owns the fix.

    Streamlit cannot reliably scroll to a widget, so the panel names the
    responsible setting rather than pretending to navigate to it.
    """

    entry = guidance_for(code, **context)
    st.error(f"**{entry.title}** — {detail or entry.cause}")
    with st.container(border=True):
        st.markdown(entry.fix)
        st.caption(f"Where: {entry.control}")
