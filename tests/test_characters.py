import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from colouring_factory.characters import (
    Character,
    character_portrait_mtime,
    characters_root,
    characters_signature,
    delete_character,
    list_characters,
    load_character,
    load_character_faces,
    load_character_image,
    load_character_photos,
    load_character_portrait,
    resolve_cast,
    save_character,
    toggle_chosen,
    update_character,
    update_character_photos,
    update_character_portrait,
)

PHOTO = b"\x89PNG\r\n\x1a\n" + b"photo bytes"
PORTRAIT = b"\x89PNG\r\n\x1a\n" + b"portrait bytes"


def _real_png(colour=(180, 90, 40)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), colour).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DOODLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("COLOURING_FACTORY_DATA_DIR", raising=False)


def test_a_saved_character_comes_back_whole() -> None:
    character_id = save_character(
        photo=PHOTO,
        portrait=PORTRAIT,
        name="Ida",
        kind="person",
        marks="Curly hair to her shoulders, round glasses.",
        appearance="Brown eyes, dark wavy hair, light-brown skin.",
    )

    saved = load_character(character_id)
    assert saved.name == "Ida"
    assert saved.kind == "person"
    assert saved.marks == "Curly hair to her shoulders, round glasses."
    assert saved.appearance == "Brown eyes, dark wavy hair, light-brown skin."
    assert load_character_image(character_id) == PORTRAIT
    assert load_character_image(character_id, portrait=False) == PHOTO


def test_appearance_defaults_to_blank_when_not_given() -> None:
    # A character saved before this feature existed, or through any caller
    # that has not been taught about it, must still load rather than raise.
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    assert load_character(character_id).appearance == ""


def test_a_character_json_written_before_appearance_existed_reads_as_blank() -> None:
    # A record from before this field existed has no "appearance" key at
    # all, not merely a blank one — written here exactly that way, rather
    # than through save_character, which now always writes the key.
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="x"
    )
    path = characters_root() / character_id / "character.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    del payload["appearance"]
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert load_character(character_id).appearance == ""


def test_characters_come_back_newest_first() -> None:
    for name in ("Ida", "Bo", "Bear"):
        save_character(
            photo=PHOTO, portrait=PORTRAIT, name=name, kind="person", marks="x"
        )
    assert [c.name for c in list_characters()] == ["Bear", "Bo", "Ida"]


def test_a_nameless_character_is_refused() -> None:
    with pytest.raises(ValueError):
        save_character(
            photo=PHOTO, portrait=PORTRAIT, name="   ", kind="person", marks="x"
        )


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(ValueError):
        save_character(
            photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="dragon", marks="x"
        )


def test_a_folder_missing_its_metadata_is_skipped_rather_than_fatal() -> None:
    save_character(photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="x")
    (characters_root() / "half-written").mkdir()
    assert [c.name for c in list_characters()] == ["Ida"]


def test_deleting_removes_the_only_copy() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="x"
    )
    delete_character(character_id)
    assert list_characters() == []
    assert not (characters_root() / character_id).exists()


@pytest.fixture
def guard(tmp_path):
    """Plants real targets around (and inside) the store, so every traversal
    shape below can be proved harmless rather than merely refused."""
    root = characters_root()

    sentinel = tmp_path / "sentinel" / "precious.txt"
    sentinel.parent.mkdir()
    sentinel.write_bytes(b"do not delete me")

    # A directory that merely starts with the store's own name, sitting right
    # alongside it. This is the shape a naive containment check gets wrong: a
    # plain `str(folder).startswith(str(root))` treats "characters-evil" as
    # inside "characters" because one string happens to prefix the other.
    sibling_dir = root.parent / f"{root.name}-evil"
    sibling_dir.mkdir(parents=True)
    sibling_secret = sibling_dir / "secret.txt"
    sibling_secret.write_bytes(b"keep me too")

    # A symlink living inside the store but pointing straight out of it.
    # Containment has to be checked on the resolved target, not the raw join.
    (root / "evil_link").symlink_to(sentinel.parent)

    shapes = {
        "parent-climb": "../../etc",
        "bare-dotdot": "..",
        "bare-dotdot-slash": "../",
        "deep-climb": "../../../../../../etc/passwd",
        "absolute-system-path": "/etc/passwd",
        "absolute-path-to-sentinel": str(sentinel),
        "sibling-prefix-directory": f"../{root.name}-evil",
        "empty-id": "",
        "null-byte": "evil\x00../../etc",
        "symlink-escape": "evil_link",
    }
    return SimpleNamespace(
        shapes=shapes,
        sentinel=sentinel,
        sentinel_bytes=sentinel.read_bytes(),
        sibling_secret=sibling_secret,
        sibling_bytes=sibling_secret.read_bytes(),
    )


@pytest.mark.parametrize(
    "shape_name",
    [
        "parent-climb",
        "bare-dotdot",
        "bare-dotdot-slash",
        "deep-climb",
        "absolute-system-path",
        "absolute-path-to-sentinel",
        "sibling-prefix-directory",
        "empty-id",
        "null-byte",
        "symlink-escape",
    ],
)
def test_a_traversing_id_is_refused(guard, shape_name) -> None:
    with pytest.raises(ValueError):
        delete_character(guard.shapes[shape_name])
    # The proof that matters isn't only "an exception happened" — it's that
    # nothing outside the store was ever touched.
    assert guard.sentinel.exists()
    assert guard.sentinel.read_bytes() == guard.sentinel_bytes
    assert guard.sibling_secret.exists()
    assert guard.sibling_secret.read_bytes() == guard.sibling_bytes


def test_a_look_alike_traversal_is_contained_not_touching_anything(guard) -> None:
    # Four literal dots is a valid, if odd, folder name, not a "../" climb, so
    # this resolves to a path that is still inside the store — a nested folder
    # that doesn't exist — and delete_character's existence check makes it a
    # silent no-op rather than a bypass. Recorded here so the next reader does
    # not mistake "no error raised" for "no guard".
    delete_character("....//....//etc")
    assert guard.sentinel.exists()
    assert guard.sentinel.read_bytes() == guard.sentinel_bytes
    assert guard.sibling_secret.exists()
    assert guard.sibling_secret.read_bytes() == guard.sibling_bytes


def test_update_character_persists_the_new_words() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="Old."
    )
    update_character(character_id, name="Ida-Rose", kind="toy", marks="New marks.")

    saved = load_character(character_id)
    assert saved.name == "Ida-Rose"
    assert saved.kind == "toy"
    assert saved.marks == "New marks."
    # Neither picture is touched by a word-only edit.
    assert load_character_image(character_id) == PORTRAIT
    assert load_character_image(character_id, portrait=False) == PHOTO


def test_update_character_corrects_a_wrong_appearance() -> None:
    # A model's guess about a child's colouring must be as correctable as
    # any other word a parent typed.
    character_id = save_character(
        photo=PHOTO,
        portrait=PORTRAIT,
        name="Ida",
        kind="person",
        marks="",
        appearance="Blonde hair, blue eyes, pale skin.",
    )
    update_character(
        character_id,
        name="Ida",
        kind="person",
        marks="",
        appearance="Brown hair, brown eyes, light-brown skin.",
    )
    assert load_character(character_id).appearance == (
        "Brown hair, brown eyes, light-brown skin."
    )


def test_update_character_fills_in_a_blank_appearance_with_no_reupload() -> None:
    # The exact repair an existing character with no description needs: the
    # photograph is untouched, only the words are added.
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    assert load_character(character_id).appearance == ""

    update_character(
        character_id,
        name="Ida",
        kind="person",
        marks="",
        appearance="Brown eyes, dark hair, light-brown skin.",
    )

    saved = load_character(character_id)
    assert saved.appearance == "Brown eyes, dark hair, light-brown skin."
    assert load_character_image(character_id, portrait=False) == PHOTO


def test_update_character_rejects_a_blank_name() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    with pytest.raises(ValueError):
        update_character(character_id, name="   ", kind="person", marks="")
    assert load_character(character_id).name == "Ida"


def test_update_character_rejects_an_unknown_kind() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    with pytest.raises(ValueError):
        update_character(character_id, name="Ida", kind="dragon", marks="")
    assert load_character(character_id).kind == "person"


def test_update_character_portrait_replaces_only_the_portrait() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    new_portrait = PORTRAIT + b"-redrawn"
    update_character_portrait(character_id, new_portrait)

    assert load_character_image(character_id) == new_portrait
    assert load_character_image(character_id, portrait=False) == PHOTO
    assert [c.id for c in list_characters()] == [character_id]


def test_load_character_portrait_returns_none_for_a_corrupt_file() -> None:
    # FB-02's storage-layer half: a decode failure must come back as None,
    # not as an exception the caller has to know to catch.
    character_id = save_character(
        photo=PHOTO, portrait=_real_png(), name="Ida", kind="person", marks=""
    )
    (characters_root() / character_id / "portrait.png").write_bytes(b"")
    assert load_character_portrait(character_id) is None


def test_load_character_portrait_returns_the_bytes_for_a_real_image() -> None:
    real_portrait = _real_png()
    character_id = save_character(
        photo=PHOTO, portrait=real_portrait, name="Ida", kind="person", marks=""
    )
    assert load_character_portrait(character_id) == real_portrait


def test_a_disk_error_partway_through_saving_leaves_no_folder_at_all(
    monkeypatch,
) -> None:
    """DATA-04/FB-17: a crash between the three writes used to leave a
    folder holding the child's photo under no character.json — invisible to
    list_characters, unreachable by the delete button, forever. Staging the
    writes under a separate name and moving them into place with one atomic
    rename means an interrupted write is never visible under the real id."""

    real_write_text = Path.write_text

    def flaky_write_text(self, *args, **kwargs):
        if self.name == "character.json":
            raise OSError("simulated crash before the last write")
        return real_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", flaky_write_text)

    with pytest.raises(OSError):
        save_character(
            photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
        )

    assert list_characters() == []
    # Not merely unlisted: nothing survives under characters_root() at all,
    # staging name included — the photo the exception interrupted saving is
    # not sitting somewhere no button can reach.
    assert list(characters_root().iterdir()) == []


def test_a_killed_process_leaves_a_swept_orphan_not_a_permanent_one() -> None:
    """The except-and-clean-up path above only runs for a Python exception.
    A genuine `kill -9` mid-save skips it entirely and leaves the staging
    folder exactly as save_character left it. list_characters is the one
    function every screen reads characters through, so sweeping a leftover
    staging folder there — rather than only inside save_character — is what
    turns "gone the next time anyone looks" into an actual guarantee."""

    save_character(photo=PHOTO, portrait=PORTRAIT, name="Kept", kind="person", marks="")

    orphan = characters_root() / ".incoming-orphaned-by-a-kill-9"
    orphan.mkdir()
    (orphan / "photo.png").write_bytes(PHOTO)

    names = [c.name for c in list_characters()]

    assert names == ["Kept"]
    assert not orphan.exists()


def test_a_character_json_whose_id_disagrees_with_its_folder_uses_the_folder() -> None:
    """DATA-03: the folder name is what the filesystem — and delete_character,
    which resolves by folder — actually guarantees. Trusting a JSON id that
    disagrees with it is how a hand-edited record vanishes from every
    listing with no error."""

    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    folder = characters_root() / character_id
    path = folder / "character.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["id"] = "some-other-id-entirely"
    path.write_text(json.dumps(payload), encoding="utf-8")

    characters = list_characters()
    assert [c.name for c in characters] == ["Ida"]
    assert characters[0].id == character_id

    loaded = load_character(character_id)
    assert loaded.id == character_id


def test_the_signature_changes_when_a_character_is_added() -> None:
    before = characters_signature()
    save_character(photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="")
    assert characters_signature() != before


def test_the_signature_changes_when_a_character_is_deleted() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    before = characters_signature()
    delete_character(character_id)
    assert characters_signature() != before


def test_the_signature_changes_when_a_portrait_is_redrawn() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks=""
    )
    before = characters_signature()
    update_character_portrait(character_id, PORTRAIT + b"-redrawn")
    assert characters_signature() != before


def test_the_signature_is_unchanged_when_nothing_changes() -> None:
    save_character(photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="")
    assert characters_signature() == characters_signature()


def test_the_portrait_mtime_changes_only_for_the_character_that_was_redrawn() -> None:
    kept_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Kept", kind="person", marks=""
    )
    redrawn_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Redrawn", kind="person", marks=""
    )
    kept_before = character_portrait_mtime(kept_id)

    update_character_portrait(redrawn_id, PORTRAIT + b"-redrawn")

    assert character_portrait_mtime(kept_id) == kept_before


def _character(character_id: str, name: str = "Ida", **overrides) -> Character:
    fields = {
        "id": character_id,
        "name": name,
        "kind": "person",
        "marks": "",
        "created_at": "",
        "appearance": "",
    }
    fields.update(overrides)
    return Character(**fields)


def test_resolve_cast_keeps_the_requested_order() -> None:
    ida = _character("a", "Ida", marks="curly hair", appearance="brown eyes")
    bo = _character("b", "Bo", kind="toy")

    resolved = resolve_cast(["b", "a"], [ida, bo])

    assert resolved == [
        ("b", "Bo", "toy", "", ""),
        ("a", "Ida", "person", "curly hair", "brown eyes"),
    ]


def test_resolve_cast_drops_an_id_that_no_longer_matches_anyone() -> None:
    ida = _character("a", "Ida")
    assert resolve_cast(["a", "deleted-id"], [ida]) == [("a", "Ida", "person", "", "")]


def test_resolve_cast_with_no_ids_is_empty() -> None:
    assert resolve_cast([], [_character("a")]) == []


def test_toggle_chosen_adds_a_ticked_id() -> None:
    assert toggle_chosen([], "a", ticked=True) == ["a"]


def test_toggle_chosen_does_not_duplicate_an_already_chosen_id() -> None:
    assert toggle_chosen(["a"], "a", ticked=True) == ["a"]


def test_toggle_chosen_removes_an_unticked_id() -> None:
    assert toggle_chosen(["a", "b"], "a", ticked=False) == ["b"]


def test_toggle_chosen_unticking_an_id_not_present_is_a_no_op() -> None:
    assert toggle_chosen(["b"], "a", ticked=False) == ["b"]


def test_toggle_chosen_preserves_the_order_of_untouched_ids() -> None:
    assert toggle_chosen(["a", "b", "c"], "b", ticked=True) == ["a", "b", "c"]


SECOND = b"\x89PNG\r\n\x1a\n" + b"second photo"
THIRD = b"\x89PNG\r\n\x1a\n" + b"third photo"


def test_every_photo_comes_back_in_the_order_it_was_given() -> None:
    """Several photos are only worth having if the portrait sees all of them,
    and the first stays first: it is the one every older reader of
    photo.png already uses."""

    character_id = save_character(
        photo=PHOTO,
        extra_photos=(SECOND, THIRD),
        portrait=PORTRAIT,
        name="Naomi",
        kind="person",
        marks="",
    )

    assert load_character_photos(character_id) == (PHOTO, SECOND, THIRD)
    assert load_character_image(character_id, portrait=False) == PHOTO


def test_a_character_saved_with_one_photo_reads_as_one_photo() -> None:
    """Aria, Naomi and Ollie were saved before there could be more than one,
    and must keep working with no migration."""

    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Aria", kind="person", marks=""
    )

    assert load_character_photos(character_id) == (PHOTO,)


def test_a_seventh_photo_is_refused() -> None:
    with pytest.raises(ValueError):
        save_character(
            photo=PHOTO,
            extra_photos=(SECOND, THIRD) * 3,
            portrait=PORTRAIT,
            name="Naomi",
            kind="person",
            marks="",
        )


def test_changing_the_photos_replaces_the_whole_set() -> None:
    """Going from three photos to two must not leave the old third behind to
    creep back into the next portrait."""

    character_id = save_character(
        photo=PHOTO,
        extra_photos=(SECOND, THIRD),
        portrait=PORTRAIT,
        name="Naomi",
        kind="person",
        marks="",
    )
    new_first = b"\x89PNG\r\n\x1a\n" + b"full size"

    update_character_photos(character_id, (new_first, SECOND))

    assert load_character_photos(character_id) == (new_first, SECOND)
    assert load_character(character_id).name == "Naomi"
    assert load_character_image(character_id, portrait=True) == PORTRAIT


def test_changing_to_no_photos_or_too_many_is_refused() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Aria", kind="person", marks=""
    )

    with pytest.raises(ValueError):
        update_character_photos(character_id, ())
    with pytest.raises(ValueError):
        update_character_photos(character_id, (PHOTO, SECOND, THIRD) * 2 + (THIRD,))
    assert load_character_photos(character_id) == (PHOTO,)


def test_the_description_fields_are_kept_and_read_back() -> None:
    character_id = save_character(
        photo=PHOTO,
        portrait=PORTRAIT,
        name="Aria",
        kind="person",
        marks="Hair often tied back.",
        age="2",
        height="Shorter than Naomi",
        usually="A star hairclip",
        never="A fringe",
        other="Loves dinosaurs",
    )

    aria = load_character(character_id)
    assert (aria.age, aria.height, aria.usually, aria.never, aria.other) == (
        "2",
        "Shorter than Naomi",
        "A star hairclip",
        "A fringe",
        "Loves dinosaurs",
    )


def test_a_drawing_reads_every_field_as_a_plain_sentence() -> None:
    """Age and height decide sizes in a group scene, which nothing told the
    model before: Aria, 2, and Naomi, 4, could come out the same size.
    "Usually" is allowed to give way to the scene, "never" is not."""

    character_id = save_character(
        photo=PHOTO,
        portrait=PORTRAIT,
        name="Aria",
        kind="person",
        marks="Hair often tied back.",
        age="2",
        height="Shorter than Naomi",
        usually="A star hairclip",
        never="A fringe",
        other="Loves dinosaurs",
    )

    ((_, _, _, brief, _),) = resolve_cast([character_id], list_characters())

    assert "Aria is 2 years old." in brief
    assert "Height: shorter than Naomi." in brief
    assert "Hair often tied back." in brief
    assert "Usually wears or carries a star hairclip" in brief
    assert "when the scene allows" in brief
    assert "Never draw them with a fringe." in brief
    assert "Loves dinosaurs." in brief


def test_a_character_with_no_new_fields_reads_as_before() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Ida", kind="person", marks="Curly hair."
    )

    ((_, _, _, brief, _),) = resolve_cast([character_id], list_characters())

    assert brief == "Curly hair."


def test_editing_keeps_the_description_fields() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Aria", kind="person", marks=""
    )

    update_character(
        character_id, name="Aria", kind="person", marks="", age="3", never="A fringe"
    )

    aria = load_character(character_id)
    assert (aria.age, aria.never) == ("3", "A fringe")


FACE = b"\x89PNG\r\n\x1a\n" + b"close-up bytes"


def test_a_close_up_per_photo_is_kept_with_the_character() -> None:
    character_id = save_character(
        photo=PHOTO,
        extra_photos=[PHOTO],
        portrait=PORTRAIT,
        name="Aria",
        kind="person",
        marks="",
        faces=[FACE, b"\x89PNG second close-up"],
    )

    assert load_character_faces(character_id) == (FACE, b"\x89PNG second close-up")


def test_a_character_without_close_ups_has_none() -> None:
    character_id = save_character(
        photo=PHOTO, portrait=PORTRAIT, name="Aria", kind="person", marks=""
    )

    assert load_character_faces(character_id) == ()


def test_changing_the_photos_replaces_or_drops_the_close_ups() -> None:
    """Close-ups of the old photos must not outlive them, or the next redraw
    would take the face from a photo that has been replaced."""

    character_id = save_character(
        photo=PHOTO,
        extra_photos=[PHOTO],
        portrait=PORTRAIT,
        name="Aria",
        kind="person",
        marks="",
        faces=[FACE, FACE],
    )

    update_character_photos(character_id, [PHOTO], faces=[b"\x89PNG new close-up"])
    assert load_character_faces(character_id) == (b"\x89PNG new close-up",)

    update_character_photos(character_id, [PHOTO])
    assert load_character_faces(character_id) == ()
