import pytest

from colouring_factory import wordsearch_words as ww
from colouring_factory.apis import google_api, openai_api
from colouring_factory.errors import GeneratorError

KW = {"word_count": 8, "min_len": 3, "max_len": 6}


def _no_model_call(*args, **kwargs):
    raise AssertionError("text model should not be called")


def test_every_built_in_topic_is_big_enough_and_lower_case() -> None:
    assert len(ww.BUILT_IN_TOPICS) >= 12
    for topic, words in ww.BUILT_IN_TOPICS.items():
        assert len(words) >= 20, topic
        assert all(w == w.lower() and w.isalpha() for w in words), topic


@pytest.mark.parametrize(
    "topic,expected",
    [
        ("Animals", "cat"),
        ("kitchen things", "spoon"),
        ("our family", "mum"),
        ("sea creatures", "crab"),
        ("fruits", "apple"),
        ("veg", "carrot"),
    ],
)
def test_built_in_topics_match_plurals_and_synonyms(topic, expected) -> None:
    words = ww.words_for_topic(topic, provider_id="recraft", api_key="", **KW)
    assert expected in words
    assert all(3 <= len(w) <= 6 for w in words)


def test_text_model_reply_is_filtered_by_letter_count(monkeypatch) -> None:
    monkeypatch.setattr(
        openai_api,
        "write",
        lambda model, key, instruction: (
            '["Cat", "fire engine", "elephant", "ox", "cat", "dog", "ice cream"]'
        ),
    )
    words = ww.words_for_topic(
        "things", provider_id="openai", api_key="k", word_count=5, min_len=3, max_len=8
    )
    # "fire engine" is 10 letters and "ox" 2; "ice cream" is 8 once spaces go.
    assert words == ["cat", "elephant", "dog", "ice cream"]


def test_google_provider_uses_the_google_helper(monkeypatch) -> None:
    monkeypatch.setattr(openai_api, "write", _no_model_call)
    monkeypatch.setattr(google_api, "write", lambda model, key, instruction: '["owl"]')
    assert ww.words_for_topic("birds", provider_id="google", api_key="k", **KW) == [
        "owl"
    ]


def test_text_model_failure_falls_back_to_built_in(monkeypatch) -> None:
    def boom(*args):
        raise OSError("offline")

    monkeypatch.setattr(openai_api, "write", boom)
    words = ww.words_for_topic("farm", provider_id="openai", api_key="k", **KW)
    assert "tractor" not in words  # 7 letters, over the limit
    assert "barn" in words


def test_unknown_topic_without_text_model_raises() -> None:
    with pytest.raises(GeneratorError) as caught:
        ww.words_for_topic("quantum physics", provider_id="recraft", api_key="", **KW)
    assert caught.value.code == "unknown_topic"


FAMILY = ["Rose", "teacher", "naomi", "mummy", "teddy bear"]


def test_each_word_is_given_the_meaning_it_has_on_its_own_sheet(monkeypatch) -> None:
    asked: list[str] = []

    def answer(model, key, instruction):
        asked.append(instruction)
        return (
            '["rose = girl with braided hair", "teacher = teacher", '
            '"naomi = girl with round glasses", "mummy = smiling mother", '
            '"teddy bear = teddy bear"]'
        )

    monkeypatch.setattr(openai_api, "write", answer)
    meanings = ww.meanings_for_sheet(
        FAMILY,
        topic="our family",
        people=["Aria (person)"],
        provider_id="openai",
        api_key="k",
    )

    assert meanings == {
        "Rose": "girl with braided hair",
        "teacher": "teacher",
        "naomi": "girl with round glasses",
        "mummy": "smiling mother",
        "teddy bear": "teddy bear",
    }
    # The model can only judge a word by its company if it is shown it: the
    # whole list, the topic, and who the family is, in one question.
    (question,) = asked
    assert all(word in question for word in FAMILY)
    assert "our family" in question and "Aria (person)" in question


def test_a_word_the_model_skips_or_garbles_is_asked_about_again(monkeypatch) -> None:
    replies = [
        '["mummy = a mother", "teacher =", "hippo = hippo", "naomi", '
        f'"Rose = {"very " * 60}long"]',
        '["mummy = mum", "teacher = teacher", "naomi = girl with glasses", '
        '"rose = the girl with plaits", "teddy bear = teddy bear"]',
    ]
    monkeypatch.setattr(openai_api, "write", lambda *args: replies.pop(0))
    meanings = ww.meanings_for_sheet(FAMILY, provider_id="openai", api_key="k")
    assert replies == []
    assert meanings == {
        "Rose": "girl with plaits",
        "teacher": "teacher",
        "naomi": "girl with glasses",
        "mummy": "mother",
        "teddy bear": "teddy bear",
    }


def test_a_list_only_half_understood_is_not_called_understood(monkeypatch) -> None:
    # Saved as an answer, it would leave MUMMY an Egyptian for good.
    everything_but_mummy = (
        '["rose = girl", "teacher = teacher", "naomi = girl with glasses", '
        '"teddy bear = teddy bear"]'
    )
    monkeypatch.setattr(openai_api, "write", lambda *args: everything_but_mummy)
    assert ww.meanings_for_sheet(FAMILY, provider_id="openai", api_key="k") is None


@pytest.mark.parametrize("reply", ["", "I cannot help", "[]"])
def test_no_usable_answer_is_not_mistaken_for_plain_words(monkeypatch, reply) -> None:
    # None means "nobody has worked this out yet", so a later open asks again;
    # a dictionary would be saved with the sheet as the answer.
    monkeypatch.setattr(openai_api, "write", lambda *args: reply)
    assert ww.meanings_for_sheet(FAMILY, provider_id="openai", api_key="k") is None


def test_without_a_text_model_the_meanings_are_unknown() -> None:
    assert ww.meanings_for_sheet(FAMILY, provider_id="recraft", api_key="k") is None
