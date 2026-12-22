from __future__ import annotations

import json
import sys
import types
from io import BytesIO

import pytest

from colouring_factory import appearance
from colouring_factory.generators import GeneratorError

PHOTO = b"\x89PNG\r\n\x1a\n" + b"a real photograph would go here"


class _FakeResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False


def _google_reply(text: str) -> _FakeResponse:
    payload = {
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]
    }
    return _FakeResponse(json.dumps(payload).encode("utf-8"))


def test_an_empty_photo_is_refused() -> None:
    with pytest.raises(ValueError):
        appearance.describe_appearance(b"", provider_id="openai", api_key="sk-test")


def test_a_provider_with_no_text_model_is_refused() -> None:
    with pytest.raises(GeneratorError) as excinfo:
        appearance.describe_appearance(PHOTO, provider_id="recraft", api_key="token")
    assert excinfo.value.code == "no_text_model"


def test_a_missing_key_is_refused() -> None:
    with pytest.raises(GeneratorError) as excinfo:
        appearance.describe_appearance(PHOTO, provider_id="openai", api_key="")
    assert excinfo.value.code == "missing_key"


def test_google_reads_the_description_out_of_the_image_call(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _google_reply("Brown eyes, curly dark hair, light-brown skin.")

    monkeypatch.setattr(appearance, "urlopen", fake_urlopen)

    description = appearance.describe_appearance(
        PHOTO, provider_id="google", api_key="AIza-test"
    )

    assert description == "Brown eyes, curly dark hair, light-brown skin."
    # The photo actually has to ride along as an image block, not just get
    # described from the text prompt alone.
    blocks = captured["body"]["input"]
    assert any(block.get("type") == "image" for block in blocks)
    image_block = next(block for block in blocks if block.get("type") == "image")
    assert image_block["data"]


def test_openai_reads_the_description_out_of_the_chat_reply(monkeypatch) -> None:
    captured = {}

    class _Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = types.SimpleNamespace(
                content="Blue eyes, straight ginger hair, freckled fair skin."
            )
            choice = types.SimpleNamespace(message=message)
            return types.SimpleNamespace(choices=[choice])

    class _Chat:
        def __init__(self):
            self.completions = _Completions()

    class _Client:
        def __init__(self, **kwargs):
            self.chat = _Chat()

    fake_module = types.ModuleType("openai")
    fake_module.OpenAI = _Client
    monkeypatch.setitem(sys.modules, "openai", fake_module)

    description = appearance.describe_appearance(
        PHOTO, provider_id="openai", api_key="sk-test"
    )

    assert description == "Blue eyes, straight ginger hair, freckled fair skin."
    # An image content part must actually be attached, not just a caption.
    content = captured["messages"][0]["content"]
    assert any(part.get("type") == "image_url" for part in content)


def test_a_network_failure_is_reported_plainly(monkeypatch) -> None:
    def explode(request, timeout=None):
        raise TimeoutError("no network")

    monkeypatch.setattr(appearance, "urlopen", explode)

    with pytest.raises(GeneratorError) as excinfo:
        appearance.describe_appearance(PHOTO, provider_id="google", api_key="AIza-test")
    assert excinfo.value.code == "network"


def test_an_empty_reply_is_treated_as_a_failure(monkeypatch) -> None:
    monkeypatch.setattr(
        appearance, "urlopen", lambda request, timeout=None: _google_reply("   ")
    )

    with pytest.raises(GeneratorError) as excinfo:
        appearance.describe_appearance(PHOTO, provider_id="google", api_key="AIza-test")
    assert excinfo.value.code == "appearance_failed"


def test_every_photo_is_sent_and_called_the_same_person(monkeypatch) -> None:
    """Two or three photos are only better than one if the description reads
    them all as one person, rather than describing the first and ignoring the
    rest, or describing three different people."""

    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _google_reply("Brown eyes, wavy dark-brown hair.")

    monkeypatch.setattr(appearance, "urlopen", fake_urlopen)
    second = PHOTO + b" second"
    third = PHOTO + b" third"

    appearance.describe_appearance(
        PHOTO,
        provider_id="google",
        api_key="AIza-test",
        more_photos=(second, third),
    )

    blocks = captured["body"]["input"]
    assert sum(block.get("type") == "image" for block in blocks) == 3
    instruction = blocks[0]["text"]
    assert "all show the same" in instruction


def _openai_replying(monkeypatch, text: str) -> dict:
    captured: dict = {}

    class _Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = types.SimpleNamespace(content=text)
            return types.SimpleNamespace(
                choices=[types.SimpleNamespace(message=message)]
            )

    class _Client:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=_Completions())

    fake_module = types.ModuleType("openai")
    fake_module.OpenAI = _Client
    monkeypatch.setitem(sys.modules, "openai", fake_module)
    return captured


def test_the_head_box_is_read_from_the_reply(monkeypatch) -> None:
    captured = _openai_replying(
        monkeypatch, '{"left": 0.3, "top": 0.1, "right": 0.6, "bottom": 0.5}'
    )

    (box,) = appearance.locate_faces([PHOTO], provider_id="openai", api_key="sk-test")

    assert box == (0.3, 0.1, 0.6, 0.5)
    parts = captured["messages"][0]["content"]
    assert any(part["type"] == "image_url" for part in parts)
    assert "chin" in parts[0]["text"]


def test_a_box_wrapped_in_a_code_fence_is_still_read(monkeypatch) -> None:
    _openai_replying(
        monkeypatch,
        '```json\n{"left": 0.2, "top": 0.05, "right": 0.5, "bottom": 0.4}\n```',
    )

    (box,) = appearance.locate_faces([PHOTO], provider_id="openai", api_key="sk-test")

    assert box == (0.2, 0.05, 0.5, 0.4)


@pytest.mark.parametrize(
    "reply",
    [
        "I can't see a face in this picture.",
        '{"left": 0.6, "top": 0.1, "right": 0.3, "bottom": 0.5}',
        '{"left": -0.2, "top": 0.1, "right": 0.3, "bottom": 1.5}',
        '{"left": 0.3, "top": 0.1}',
        '{"found": false}',
    ],
)
def test_an_unusable_answer_means_no_close_up(monkeypatch, reply: str) -> None:
    """The close-up is an extra. A reply it cannot use leaves the drawing to
    the photos alone, as before, rather than stopping the form."""

    _openai_replying(monkeypatch, reply)

    assert appearance.locate_faces(
        [PHOTO], provider_id="openai", api_key="sk-test"
    ) == [None]


def test_google_reads_the_head_box_too(monkeypatch) -> None:
    monkeypatch.setattr(
        appearance,
        "urlopen",
        lambda request, timeout=None: _google_reply(
            '{"left": 0.25, "top": 0.1, "right": 0.55, "bottom": 0.45}'
        ),
    )

    (box,) = appearance.locate_faces([PHOTO], provider_id="google", api_key="AIza-test")

    assert box == (0.25, 0.1, 0.55, 0.45)


def test_finding_the_head_needs_a_text_model() -> None:
    with pytest.raises(GeneratorError) as excinfo:
        appearance.locate_faces([PHOTO], provider_id="recraft", api_key="token")
    assert excinfo.value.code == "no_text_model"


def test_every_photo_gets_its_face_found_in_one_request(monkeypatch) -> None:
    """Ollie, 2 December 2026: why only the first photo? One request, every
    photo attached, one box per photo in order."""

    captured = _openai_replying(
        monkeypatch,
        '{"faces": [{"left": 0.3, "top": 0.1, "right": 0.6, "bottom": 0.4},'
        ' {"found": false},'
        ' {"left": 0.2, "top": 0.2, "right": 0.4, "bottom": 0.5}]}',
    )

    boxes = appearance.locate_faces(
        [PHOTO, PHOTO, PHOTO], provider_id="openai", api_key="sk-test"
    )

    assert boxes == [(0.3, 0.1, 0.6, 0.4), None, (0.2, 0.2, 0.4, 0.5)]
    parts = captured["messages"][0]["content"]
    assert sum(part["type"] == "image_url" for part in parts) == 3
    assert "3 attached photographs" in parts[0]["text"]


def test_a_reply_with_the_wrong_number_of_boxes_finds_none(monkeypatch) -> None:
    """Boxes could not be matched to photos, so none is trusted."""

    _openai_replying(
        monkeypatch,
        '{"faces": [{"left": 0.3, "top": 0.1, "right": 0.6, "bottom": 0.4}]}',
    )

    boxes = appearance.locate_faces(
        [PHOTO, PHOTO], provider_id="openai", api_key="sk-test"
    )

    assert boxes == [None, None]


def test_the_description_leaves_out_a_persons_clothes() -> None:
    """Ollie, 2 December 2026: a description naming Aria's fruit-print dress
    put that dress in every portrait."""

    from colouring_factory.appearance import _instruction

    for count in (1, 3):
        instruction = _instruction(count)
        assert "Leave out a person's clothes" in instruction
        assert "favourite jumper" not in instruction
