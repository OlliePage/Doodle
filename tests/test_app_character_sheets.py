"""Adding somebody from photos, and everything drawn from their sheets after.

Faces are planted, because the real detector runs only on a Mac and finds none
in a plain test picture. What is under test is what the app does with them.
"""

from __future__ import annotations

import threading
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from colouring_factory import appearance, faces, generators, photo_check, variations
from colouring_factory.characters import (
    list_characters,
    load_character_faces,
    load_character_photos,
    load_character_sheets,
    note_photo_check,
    save_character,
    update_character,
    update_character_portrait,
)
from colouring_factory.appearance import InTheWay
from colouring_factory.faces import Face
from colouring_factory.generators import GeneratorError
from colouring_factory.models import GeneratedArtwork
from colouring_factory.photo_check import GREAT, NO_HELP, PhotoCheck
from colouring_factory.prompts import PENCIL_STYLE
from colouring_factory.storage import list_library_items, load_settings, save_settings

APP = str(Path(__file__).resolve().parents[1] / "app.py")
LEFT = Face(0.1, 0.3, 0.3, 0.5)
RIGHT = Face(0.5, 0.2, 0.9, 0.6)


def _picture(shade: int, size: tuple[int, int] = (64, 64)) -> bytes:
    """A left-to-right run of greys, so losing them shows, tagged by `shade`."""

    image = Image.linear_gradient("L").rotate(90).resize(size)
    image.putpixel((0, 0), shade)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


PHOTOS = {
    "good.png": _picture(1),
    "bad.png": _picture(2),
    "two.png": _picture(3),
}


def _plant_faces(monkeypatch) -> None:
    """good.png shows one clear face, bad.png none, two.png a pair of people."""

    def read(photo, *, which=None):
        if photo == PHOTOS["bad.png"]:
            return PhotoCheck(NO_HELP, ("No face found.",)), None
        if photo == PHOTOS["two.png"]:
            place = 1 if which is None else which
            face = (LEFT, RIGHT)[place]
            return PhotoCheck(GREAT, (), face, (LEFT, RIGHT)), _picture(100 + place)
        return PhotoCheck(GREAT, (), RIGHT, (RIGHT,)), _picture(50)

    monkeypatch.setattr(faces, "can_find_faces", lambda: True)
    monkeypatch.setattr(photo_check, "read_photo", read)


@pytest.fixture(autouse=True)
def _connected(monkeypatch) -> None:
    for variable in ("GEMINI_API_KEY", "RECRAFT_API_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(
        appearance, "describe_appearance", lambda *a, **k: "Brown eyes."
    )
    monkeypatch.setattr(
        appearance, "locate_faces", lambda photos, **k: pytest.fail("asked a model")
    )
    monkeypatch.setattr(
        appearance,
        "whats_in_the_way",
        lambda close_ups, **k: [InTheWay() for _ in close_ups],
    )
    _plant_faces(monkeypatch)


@pytest.fixture
def calls(monkeypatch) -> list[dict]:
    """Every drawing asked for. Each comes back as a different picture."""

    made: list[dict] = []
    lock = threading.Lock()

    def refine(**kwargs):
        with lock:
            made.append(kwargs)
            number = len(made)
        return GeneratedArtwork(
            image_bytes=_picture(200 + number), prompt="p", provider="OpenAI", model="m"
        )

    monkeypatch.setattr(generators, "refine_with_provider", refine)
    return made


def _open(screen: str, **state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["screen"] = screen
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def _press(at: AppTest, *, label: str = "", key: str = "") -> AppTest:
    for button in at.button:
        if (label and button.label == label) or (key and button.key == key):
            return button.click().run()
    raise AssertionError(f"no button {label or key}: {[b.label for b in at.button]}")


def _upload(at: AppTest, *names: str) -> AppTest:
    at.get("file_uploader")[0].set_value(
        [(name, PHOTOS[name], "image/png") for name in names]
    )
    return at.run()


def _add_aria(at: AppTest, *names: str) -> AppTest:
    _upload(at, *names).text_input(key="character_name").set_value("Aria").run()
    return _press(at, label="Draw them")


def _saved_aria(**extra) -> str:
    return save_character(
        photo=PHOTOS["good.png"],
        portrait=_picture(10),
        name="Aria",
        kind="person",
        marks="",
        appearance="Big dark brown eyes.",
        **extra,
    )


def test_each_photo_gets_a_verdict_and_the_set_gets_an_answer() -> None:
    at = _upload(_open("characters"), "good.png", "bad.png")

    assert not at.exception
    words = " ".join(str(m.value) for m in at.markdown)
    assert "Great" in words and "Won't help" in words
    assert "No face found." in [str(c.value) for c in at.caption]
    assert "enough to start" in " ".join(str(s.value) for s in at.success)


def test_nothing_usable_is_a_warning_before_anything_is_paid_for() -> None:
    at = _upload(_open("characters"), "bad.png")

    assert "won't make a drawing" in " ".join(str(w.value) for w in at.warning)


def test_a_person_is_drawn_as_sheets_first_and_saved_with_them(calls) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 3})

    at = _add_aria(_open("characters"), "bad.png", "good.png")

    assert not at.exception
    assert len(calls) == 5
    # From the close-up alone: the bad photo never reaches the drawing.
    assert calls[0]["reference_images"] == (_picture(50),)
    assert "character model sheet" in calls[0]["prompt"]
    assert calls[0]["size"] == "1536x1024"
    angles = _picture(201)
    assert calls[1]["reference_images"] == (angles, _picture(50))
    # The portraits are traced, one head each, never drawn afresh.
    traced = [call["reference_images"] for call in calls[2:]]
    assert all(len(pictures) == 1 for pictures in traced)
    assert all("This is a tracing" in call["prompt"] for call in calls[2:])
    assert not list_characters(), "saved before the parent looked at the sheets"

    at = _press(at, key="pick_portrait_0")

    assert not at.exception
    (aria,) = list_characters()
    assert load_character_sheets(aria.id)[0] == angles
    assert len(load_character_sheets(aria.id)) == 2
    assert load_character_faces(aria.id) == (_picture(50),)
    assert len(load_character_photos(aria.id)) == 1, "the bad photo was kept"


def test_the_sheets_are_looked_at_even_when_one_portrait_is_drawn(calls) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 1})

    at = _add_aria(_open("characters"), "good.png")

    assert len(calls) == 3
    assert not list_characters()
    assert "Is this Aria?" in [s.value for s in at.subheader]


def test_saying_what_is_wrong_sends_the_last_sheet_back_with_it(calls) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 1})
    at = _add_aria(_open("characters"), "good.png")

    for box in at.text_input:
        if box.label == "Anything not quite them?":
            box.set_value("Her chin is smaller")
    at = _press(at, label="Draw the sheets again")

    assert not at.exception
    assert "Her chin is smaller" in calls[3]["prompt"]
    assert calls[3]["reference_images"] == (_picture(50), _picture(201))
    assert at.session_state["portrait_choices"]["sheets"][0] == _picture(204)


def test_a_lost_expression_sheet_does_not_lose_the_likeness(monkeypatch) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 1})

    def refine(**kwargs):
        if "expression sheet" in kwargs["prompt"]:
            raise GeneratorError("Busy.", code="network")
        return GeneratedArtwork(
            image_bytes=_picture(9), prompt="p", provider="OpenAI", model="m"
        )

    monkeypatch.setattr(generators, "refine_with_provider", refine)
    at = _press(_add_aria(_open("characters"), "good.png"), key="pick_portrait_0")

    assert not at.exception
    (aria,) = list_characters()
    assert load_character_sheets(aria.id) == (_picture(9),)


def test_the_right_person_can_be_picked_out_of_a_family_photo(calls) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 1})
    at = _upload(_open("characters"), "two.png")
    (who,) = [c for c in at.segmented_control if "Which one is them" in c.label]
    assert who.value == 2, "the larger face is the first guess"

    who.set_value(1).run()
    at.text_input(key="character_name").set_value("Aria").run()
    _press(at, label="Draw them")

    assert calls[0]["reference_images"] == (_picture(100),)


def test_a_toy_is_not_judged_by_a_face_it_does_not_have(monkeypatch, calls) -> None:
    monkeypatch.setattr(
        appearance, "locate_faces", lambda photos, **k: [None] * len(photos)
    )
    save_settings({**load_settings(), "character_portrait_choices": 1})
    at = _open("characters")
    at.segmented_control(key="character_kind").set_value("A toy").run()

    at = _add_aria(at, "bad.png")

    assert not at.exception
    assert len(calls) == 1
    (toy,) = list_characters()
    assert load_character_sheets(toy.id) == ()


def test_somebody_saved_earlier_can_be_given_sheets(monkeypatch, calls) -> None:
    """Their stored close-up shows no face, as Aria's showed her dress, so a
    new one is cut from the photo on file."""

    save_settings({**load_settings(), "character_portrait_choices": 1})
    aria_id = _saved_aria(faces=(PHOTOS["bad.png"],))

    at = _press(_open("characters"), key=f"draw_sheets_{aria_id}")
    assert calls[0]["reference_images"] == (_picture(50),)
    assert load_character_sheets(aria_id) == (), "replaced before a pick"
    at = _press(at, key="pick_portrait_0")

    assert not at.exception
    assert len(load_character_sheets(aria_id)) == 2
    assert load_character_faces(aria_id) == (_picture(50),)
    assert not [b for b in at.button if b.key == f"draw_sheets_{aria_id}"]


SHEETS = (_picture(20), _picture(21))


def _draw_scene(cast: list[str], **state) -> AppTest:
    return _open(
        "generate", generation_idea="At the beach", chosen_characters=cast, **state
    )


def test_a_scene_is_drawn_from_the_sheets_not_the_portrait(calls) -> None:
    aria_id = _saved_aria(sheets=SHEETS, faces=(_picture(50),))
    ted_id = save_character(
        photo=PHOTOS["good.png"],
        portrait=_picture(30),
        name="Ted",
        kind="toy",
        marks="",
    )

    at = _draw_scene([aria_id, ted_id])

    assert not at.exception
    assert len(calls) == 2
    assert calls[0]["reference_images"] == (*SHEETS, _picture(30), _picture(50))
    prompt = " ".join(calls[0]["prompt"].split())
    assert "The third picture is Doodle's drawing of Ted" in prompt
    assert "Big dark brown eyes" not in prompt
    # Then traced from that pencil drawing, larger, beside Aria's sheet. Ted has
    # no face to lose.
    assert "pencil illustration" in calls[0]["prompt"]
    assert "This is a tracing" in calls[1]["prompt"]
    assert calls[1]["reference_images"] == (_picture(201), SHEETS[0])
    assert calls[1]["size"] == "1536x2304"


def test_googles_four_pictures_go_round_everybody_first(monkeypatch, calls) -> None:
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    save_settings({**load_settings(), "image_provider": "google"})
    close_ups = tuple(_picture(50 + n) for n in range(3))
    cast = [
        save_character(
            photo=PHOTOS["good.png"],
            extra_photos=(PHOTOS["two.png"],) * 2,
            portrait=_picture(10),
            name=name,
            kind="person",
            marks="",
            sheets=(_picture(20 + n), _picture(40 + n)),
            faces=close_ups,
        )
        for n, name in enumerate(("Aria", "Rob"))
    ]

    at = _draw_scene(cast)

    assert not at.exception
    assert calls[0]["reference_images"] == (
        _picture(20),
        _picture(21),
        close_ups[0],
        close_ups[0],
    )


def _greys(png: bytes) -> int:
    with Image.open(BytesIO(png)) as image:
        return len(image.convert("L").getcolors())


def test_a_pencil_scene_keeps_its_greys_on_screen_and_when_reopened(calls) -> None:
    save_settings({**load_settings(), "quick_style": PENCIL_STYLE})
    aria_id = _saved_aria(sheets=SHEETS)

    at = _draw_scene([aria_id])

    assert not at.exception
    assert "pencil illustration" in calls[0]["prompt"]
    assert calls[0]["quality"] == "high"
    assert _greys(at.session_state["quick_processed"]) > 20
    assert "Colour it in for me" not in [b.label for b in at.button]

    # Reopened after the homepage has gone back to colouring pages.
    save_settings({**load_settings(), "quick_style": "A scene"})
    (entry,) = list_library_items()
    again = _open("history")
    again = _press(again, key=f"history_open_{entry['id']}")
    assert not again.exception
    assert _greys(again.session_state["quick_processed"]) > 20


def test_a_page_without_a_real_person_is_cleaned_to_black_and_white(calls) -> None:
    at = _draw_scene([_saved_aria()])

    assert len(calls) == 1
    assert _greys(at.session_state["quick_processed"]) == 2
    assert "Colour it in for me" in [b.label for b in at.button]


def test_a_change_keeps_the_faces_and_the_pencil(calls) -> None:
    save_settings({**load_settings(), "quick_style": PENCIL_STYLE})
    at = _draw_scene([_saved_aria(sheets=SHEETS, faces=(_picture(50),))])
    save_settings({**load_settings(), "quick_style": "A scene"})

    for box in at.text_input:
        if box.label == "Make a change":
            box.set_value("Add a party hat")
    at = _press(at, label="Change it")

    assert not at.exception
    change = calls[1]
    assert (
        change["image_bytes"]
        == at.session_state["doodle_versions"][0].artwork.image_bytes
    )
    assert change["reference_images"] == (*SHEETS, _picture(50))
    assert "Change this pencil drawing" in change["prompt"]
    assert _greys(at.session_state["quick_processed"]) > 20


def test_a_badge_is_drawn_from_the_same_sheets_in_the_same_style(calls) -> None:
    save_settings({**load_settings(), "quick_style": PENCIL_STYLE})
    at = _draw_scene([_saved_aria(sheets=SHEETS, faces=(_picture(50),))])

    at = _press(at, key="draw_for_badge")

    assert not at.exception
    assert calls[1]["reference_images"] == (*SHEETS, _picture(50))
    assert "pencil illustration" in calls[1]["prompt"]
    assert _greys(at.session_state["quick_processed"]) > 20


def test_the_planner_hears_what_the_cast_look_like(monkeypatch, calls) -> None:
    heard: list[dict] = []

    def direct(scenes, names, **kwargs):
        heard.append(kwargs)
        return tuple(variations.Staging() for _ in scenes)

    monkeypatch.setattr(variations, "stage_scenes", direct)
    _draw_scene([_saved_aria(sheets=SHEETS)])

    assert heard[0]["looks"] == ["Big dark brown eyes."]


def test_the_age_question_goes_away_for_a_drawing_nobody_colours() -> None:
    at = _open("home")
    assert at.segmented_control(key="home_age_profile")

    at = _press(at, key="home_style_pick_lifelike-pencil")

    assert not at.exception
    assert not [c for c in at.segmented_control if c.key == "home_age_profile"]
    assert load_settings()["quick_style"] == PENCIL_STYLE


def test_a_pair_is_traced_twice_from_one_pencil_drawing(calls) -> None:
    save_settings({**load_settings(), "quick_pair_grown_up": True})

    at = _draw_scene([_saved_aria(sheets=SHEETS)])

    assert not at.exception
    assert ["This is a tracing" in call["prompt"] for call in calls] == [
        False,
        True,
        True,
    ]
    assert calls[1]["reference_images"] == calls[2]["reference_images"]
    assert "an adult who colours to unwind" in calls[2]["prompt"]


def test_an_outline_badge_is_traced_too(calls) -> None:
    at = _draw_scene([_saved_aria(sheets=SHEETS)])

    _press(at, key="draw_for_badge")

    assert len(calls) == 4
    assert calls[3]["reference_images"] == (_picture(203), SHEETS[0])
    assert calls[3]["size"] == "1536x1536"


def _all_words(at: AppTest) -> str:
    return " ".join(
        str(block.value)
        for kind in ("markdown", "caption", "info", "warning", "success")
        for block in at.get(kind)
    )


def test_sunglasses_are_named_and_the_photo_left_out(monkeypatch) -> None:
    monkeypatch.setattr(
        appearance,
        "whats_in_the_way",
        lambda *a, **k: [InTheWay("mostly", "sunglasses")],
    )
    at = _upload(_open("characters"), "good.png")

    words = _all_words(at)
    assert "In the way: sunglasses." in words
    assert "won't make a drawing" in words


def test_a_check_that_failed_says_so(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise GeneratorError("Busy.", code="network")

    monkeypatch.setattr(appearance, "whats_in_the_way", fail)
    at = _upload(_open("characters"), "good.png")

    assert not at.exception
    words = _all_words(at)
    assert words.count("could not check for sunglasses") == 1
    assert "Doodle could not reach OpenAI." in words


@pytest.mark.parametrize(
    "seen, blame, other",
    [
        (InTheWay(), "The photos are good enough.", "weak point"),
        (InTheWay("partly", "a hat"), "The photos are the weak point.", "good enough"),
    ],
)
def test_it_says_whether_the_photos_or_the_drawing_is_at_fault(
    monkeypatch, calls, seen, blame, other
) -> None:
    """Ollie: "how does the user know if the issue is with the photo or with the
    model". Said when the sheets are looked over and under every picture after."""

    save_settings({**load_settings(), "character_portrait_choices": 1})
    monkeypatch.setattr(appearance, "whats_in_the_way", lambda *a, **k: [seen])

    at = _add_aria(_open("characters"), "good.png")
    assert blame in _all_words(at) and other not in _all_words(at)
    _press(at, key="pick_portrait_0")

    (aria,) = list_characters()
    result = _draw_scene([aria.id])
    assert not result.exception
    assert blame in _all_words(result) and other not in _all_words(result)


def test_a_missing_expression_sheet_is_said_not_hidden(monkeypatch, calls) -> None:
    draw = generators.refine_with_provider

    def no_expressions(**kwargs):
        if kwargs["reference_images"][0] == _picture(201):
            raise GeneratorError("Busy.", code="rate_limit")
        return draw(**kwargs)

    monkeypatch.setattr(generators, "refine_with_provider", no_expressions)
    at = _add_aria(_open("characters"), "good.png")

    assert not at.exception
    assert "Aria's six expressions were not drawn" in _all_words(at)
    assert at.button(key="pick_portrait_0")


def test_a_traced_page_is_never_put_through_the_black_and_white_pass(calls) -> None:
    """On screen, in History, on the grown-up sheet, after a change and as a
    badge alike. Anywhere it is, the faces blot."""

    save_settings({**load_settings(), "quick_pair_grown_up": True})
    at = _draw_scene([_saved_aria(sheets=SHEETS)])
    assert _greys(at.session_state["quick_processed"]) > 20
    assert _greys(at.session_state["pair_processed"]) > 20
    assert "Colour it in for me" in [b.label for b in at.button]
    (saved,) = list_library_items()
    assert _greys(Path(saved["processed_path"]).read_bytes()) > 20

    for box in at.text_input:
        if box.label == "Make a change":
            box.set_value("Add a party hat")
    at = _press(at, label="Change it")
    assert not at.exception
    assert _greys(at.session_state["quick_processed"]) > 20

    at = _press(at, key="draw_for_badge")
    assert not at.exception
    assert _greys(at.session_state["quick_processed"]) > 20


def _fail_once_on(monkeypatch, wanted: str) -> None:
    """The first drawing whose instructions say `wanted` fails."""

    draw, failed = generators.refine_with_provider, []

    def refine(**kwargs):
        if wanted in kwargs["prompt"] and not failed:
            failed.append(True)
            raise GeneratorError("Busy.", code="network")
        return draw(**kwargs)

    monkeypatch.setattr(generators, "refine_with_provider", refine)


def test_a_failed_tracing_does_not_buy_the_pencil_drawing_twice(
    monkeypatch, calls
) -> None:
    _fail_once_on(monkeypatch, "This is a tracing")
    at = _draw_scene([_saved_aria(sheets=SHEETS)])
    assert len(calls) == 1 and at.session_state["screen"] != "result"

    at.session_state["screen"] = "generate"
    at.run()
    assert at.session_state["screen"] == "result"
    assert len(calls) == 2
    assert calls[1]["reference_images"][0] == _picture(201)

    # Drawing the idea again on purpose is a new picture, not the old draft.
    at.session_state["screen"] = "generate"
    at.run()
    assert len(calls) == 4


def test_sheets_are_offered_even_when_the_portraits_fail(monkeypatch, calls) -> None:
    save_settings({**load_settings(), "character_portrait_choices": 1})
    _fail_once_on(monkeypatch, "This is a tracing")

    at = _add_aria(_open("characters"), "good.png")
    assert not at.exception
    assert "Is this Aria?" in [s.value for s in at.subheader]
    assert "the portraits are not" in _all_words(at)

    at = _press(_press(at, label="Draw the portraits"), key="pick_portrait_0")
    assert len(calls) == 3, "the sheets were paid for twice"
    (aria,) = list_characters()
    assert len(load_character_sheets(aria.id)) == 2


def test_going_back_to_a_page_that_was_not_traced_cleans_it_as_before(calls) -> None:
    """Sheets made after a page was drawn mean only its changes are traced."""

    save_settings({**load_settings(), "quick_pair_grown_up": True})
    aria_id = _saved_aria()
    at = _draw_scene([aria_id])
    assert _greys(at.session_state["quick_processed"]) <= 2

    update_character_portrait(aria_id, _picture(10), sheets=SHEETS)
    for box in at.text_input:
        if box.label == "Make a change":
            box.set_value("Add a party hat")
    at = _press(at, label="Change it")
    assert _greys(at.session_state["quick_processed"]) > 20
    assert _greys(at.session_state["pair_processed"]) <= 2

    at = _press(at, label="Go back to this")
    assert not at.exception
    assert _greys(at.session_state["quick_processed"]) <= 2


def test_a_redraw_does_not_clear_weak_photos_of_blame(calls) -> None:
    """The close-up of a tiny face is enlarged, so measured again it looks fine."""

    save_settings({**load_settings(), "character_portrait_choices": 1})
    aria_id = _saved_aria(sheets=SHEETS, faces=(_picture(50),))
    note_photo_check(aria_id, good=False, advice="Add a closer one.")

    at = _press(_open("characters"), key=f"redraw_character_{aria_id}")
    assert "The photos are the weak point.** Add a closer one." in _all_words(at)
    _press(at, key="pick_portrait_0")

    (aria,) = list_characters()
    assert (aria.photos, aria.photo_advice) == ("weak", "Add a closer one.")


def test_a_group_photo_on_file_describes_and_draws_the_one_who_was_picked(
    monkeypatch, calls
) -> None:
    asked = []
    monkeypatch.setattr(
        appearance,
        "describe_appearance",
        lambda photo, **k: asked.append((photo, *k["more_photos"])) or "Red hair.",
    )
    aria_id = _saved_aria(faces=(_picture(100),))
    # Offered only where there is no description yet.
    update_character(aria_id, name="Aria", kind="person", marks="", appearance="")

    at = _press(_open("characters"), key=f"describe_character_{aria_id}")
    assert not at.exception
    assert asked == [(_picture(100),)]

    (button,) = [b for b in at.button if "caricature" in b.label.lower()]
    button.click().run()
    assert calls[-1]["reference_images"] == (_picture(100),)


def test_a_caricature_sends_no_more_photos_than_the_service_takes(
    monkeypatch, calls
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    # Without a face finder the whole photos go.
    monkeypatch.setattr(faces, "can_find_faces", lambda: False)
    save_settings({**load_settings(), "image_provider": "google"})
    save_character(
        photo=_picture(1),
        extra_photos=tuple(_picture(n) for n in range(2, 7)),
        portrait=_picture(30),
        name="Aria",
        kind="person",
        marks="",
    )

    at = _open("characters")
    (button,) = [b for b in at.button if "caricature" in b.label.lower()]
    button.click().run()

    assert calls[-1]["provider_id"] == "google"
    assert len(calls[-1]["reference_images"]) == 4
    assert "4 attached" in " ".join(calls[-1]["prompt"].split())


def test_each_scene_and_its_grown_up_version_share_one_pencil_drawing(
    monkeypatch, calls
) -> None:
    monkeypatch.setattr(
        variations,
        "build_variation_briefs",
        lambda idea, count, **k: [f"scene {n}" for n in range(count)],
    )
    save_settings(
        {**load_settings(), "quick_pair_grown_up": True, "quick_alternatives": 2}
    )

    at = _draw_scene([_saved_aria(sheets=SHEETS)])

    assert not at.exception
    drafts = [call["reference_images"][0] for call in calls]
    assert drafts == [
        SHEETS[0],
        _picture(201),
        _picture(201),
        SHEETS[0],
        _picture(204),
        _picture(204),
    ]
    assert _greys(at.session_state["pair_processed"]) > 20
