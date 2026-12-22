from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolated_doodle_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    # A default so a test that forgets to point storage elsewhere still can't
    # write into the real ~/.doodle; tests that set DOODLE_DATA_DIR themselves
    # simply overwrite this before storage.data_root() is ever called.
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "doodle-data"))


@pytest.fixture(autouse=True)
def _no_face_detector(monkeypatch: pytest.MonkeyPatch) -> None:
    # Apple's detector exists only on a Mac, and plain colour test photos have
    # no faces for it to find. Tests of the photo check plant their own.
    from colouring_factory import faces

    monkeypatch.setattr(faces, "Vision", None)


@pytest.fixture(autouse=True)
def _no_real_model_check(monkeypatch: pytest.MonkeyPatch) -> None:
    # The homepage asks OpenAI for its models' end dates once a day, and tests
    # open the homepage with fake keys.
    from colouring_factory import model_watch
    from colouring_factory.generators import GeneratorError

    def offline(api_key, *, timeout):
        raise GeneratorError("offline", code="network")

    monkeypatch.setattr(model_watch, "model_end_dates", offline)


@pytest.fixture(autouse=True)
def _no_real_scene_planning(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every drawing asks a text model to work the scene out first. Tests reach
    # it through the app with fake keys, so stub it to its "no plan" answer;
    # tests of the step itself call the real function, imported before this
    # fixture runs.
    from colouring_factory import variations

    monkeypatch.setattr(
        variations,
        "stage_scenes",
        lambda scenes, names=(), **_: tuple(variations.Staging() for _ in scenes),
    )
