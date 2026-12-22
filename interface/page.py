"""The page every screen is drawn on: its title, styling and wordmark."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from colouring_factory.browser_drop import drop_overlay_html
from colouring_factory.version import build_label

_STYLES = Path(__file__).with_name("css")


def stylesheet(name: str, **values: object) -> str:
    """One of the files in `css/`, with each `__NAME__` in it filled in."""

    css = (_STYLES / f"{name}.css").read_text(encoding="utf-8")
    for key, value in values.items():
        css = css.replace(f"__{key}__", str(value))
    return css


def use_style(name: str, **values: object) -> None:
    st.markdown(
        f"<style>\n{stylesheet(name, **values)}</style>", unsafe_allow_html=True
    )


def set_up_page() -> None:
    st.set_page_config(
        page_title="Doodle",
        page_icon="✏️",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    use_style("page")
    # So two people can confirm they are running the same code.
    st.html(f'<div class="doodle-build">{build_label()}</div>')
    # The whole-page drop target. This payload never varies: Streamlit reuses
    # the DOM node for an unchanged st.html block and never re-inserts the
    # script, so exactly one overlay and one set of window listeners exist for
    # the life of the page. Passing anything per-screen, per-provider or
    # per-session in here would remount the block on every rerun and stack
    # them up.
    st.html(drop_overlay_html(), unsafe_allow_javascript=True)


def logo_html(mode: str = "compact", *, centred: bool = False) -> str:
    centred_class = " doodle-logo--centred" if centred else ""
    return f"""
    <div class="doodle-logo doodle-logo--{mode}{centred_class}" aria-label="Doodle">
      <span class="doodle-letter doodle-letter--1">D</span>
      <span class="doodle-letter doodle-letter--2">o</span>
      <span class="doodle-letter doodle-letter--3">o</span>
      <span class="doodle-letter doodle-letter--4">d</span>
      <span class="doodle-letter doodle-letter--5">l</span>
      <span class="doodle-letter doodle-letter--6">e</span>
      <span class="doodle-logo__spark">✦</span>
    </div>
    """
