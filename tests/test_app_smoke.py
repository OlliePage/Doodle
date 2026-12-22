"""The homepage as it first opens, and every layout Doodle Studio can build."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP = str(PROJECT_ROOT / "app.py")
ARTWORK = (PROJECT_ROOT / "assets" / "demo_dinosaur.png").read_bytes()


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    for variable in ("OPENAI_API_KEY", "GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)


def _prompt_boxes(at: AppTest) -> list:
    # The model menu's box for a new model's name is inside a popover on the
    # settings line, not in page flow.
    return [box for box in at.text_input if box.key != "new_model_name"]


def test_a_new_session_opens_on_a_homepage_with_one_box() -> None:
    at = AppTest.from_file(APP, default_timeout=60).run()

    assert not at.exception
    assert at.session_state["screen"] == "home"
    assert any("doodle-logo--hero" in block.value for block in at.markdown)
    (box,) = _prompt_boxes(at)
    assert box.key == "home_prompt"
    assert box.placeholder == "What shall we draw?"


@pytest.mark.parametrize(
    "layout, choices",
    [
        ("A4 colouring page", {}),
        ("A4 circle sheet", {}),
        ("A4 circle sheet", {"Artwork fit": "Fill the circle"}),
        ("Custom-size page", {}),
    ],
)
def test_studio_builds_a_pdf_of_every_layout(layout, choices) -> None:
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["screen"] = "studio"
    at.session_state["current_raw"] = ARTWORK
    at.session_state["current_title"] = "Test dinosaur"
    at.session_state["current_metadata"] = {"source": "test"}
    at.run()

    for label, value in {"Output format": layout, **choices}.items():
        controls = [*at.radio, *at.segmented_control]
        next(c for c in controls if c.label == label).set_value(value).run()
    next(b for b in at.button if b.label == "Build print-ready PDF").click().run()

    assert not at.exception
    assert at.session_state["pdf_bytes"].startswith(b"%PDF")
