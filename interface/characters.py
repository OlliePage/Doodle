"""The screen where people and toys join the cast."""

from __future__ import annotations

import hashlib

import streamlit as st

from colouring_factory import appearance, faces, model_watch
from colouring_factory.browser_drop import DROP_EXTENSIONS
from colouring_factory.characters import (
    CHARACTER_KINDS,
    DETAIL_FIELDS,
    compose_brief,
    delete_character,
    load_character_photos,
    update_character,
    update_character_photos,
)
from colouring_factory.generators import GeneratorError
from interface.cast import character_portrait, saved_characters
from interface.photos import choose_photos, pictures_on_file, prepared_photos
from interface.portraits import (
    cost_of,
    draw_and_offer,
    draw_character_caricature_as_doodle,
    open_character_portrait_as_doodle,
    portrait_choice_count,
    redraw_character,
    remember_photos,
    render_portrait_choices,
    sheet_previews,
)
from interface.problems import render_new_problems, show_guidance
from interface.services import (
    open_connect_screen,
    service_in_use,
)
from interface.session import drawing_already_in_flight, mark_in_flight
from interface.top_bar import render_top_bar

# The segmented control speaks the way a parent would ("A toy"); the storage
# layer speaks its own fixed vocabulary. Built from CHARACTER_KINDS, not
# hardcoded, so the two cannot drift apart if a kind is ever added there.
CHARACTER_KIND_LABELS = dict(
    zip(("A person", "A toy", "Something else"), CHARACTER_KINDS)
)


# The short fields Ollie chose on 2 December 2026, beside "Always has" (the
# old "What makes them recognisable") and "How they really look". Age and
# height set sizes in a group scene, which nothing told the model before.
_DETAIL_BOXES = (
    ("age", "Age", "2"),
    ("height", "Height", "Shorter than Naomi"),
    ("usually", "Usually wears or carries", "A star hairclip, blue dungarees"),
    ("never", "Never draw them with", "A fringe, freckles"),
    ("other", "Anything else", "Loves dinosaurs, a gap in her front teeth"),
)


def _detail_boxes(*, key_for, character=None) -> dict[str, str]:
    """The short description fields, returning what each now holds."""

    values: dict[str, str] = {}
    age_col, height_col = st.columns(2)
    for (field, label, example), column in zip(
        _DETAIL_BOXES, (age_col, height_col, st, st, st)
    ):
        values[field] = column.text_input(
            label,
            value=getattr(character, field) if character is not None else "",
            key=key_for(field),
            placeholder=example,
        )
    return values


def render_characters() -> None:
    """Add a face to the cast, and see who is already in it.

    Adding someone to the cast and getting a printable cartoon of their
    photograph are two different things a parent can want, so this screen
    stays on itself once a character is drawn or redrawn: a confirmation
    names who changed, and every tile carries its own route to open that
    portrait as a doodle when a print of it is what was actually wanted.
    """

    render_top_bar(where="characters")

    st.header("Your characters")

    if st.session_state.get("character_notice"):
        st.success(st.session_state.character_notice, icon=":material/check:")
        st.session_state.character_notice = ""
    if st.session_state.get("character_duplicate_notice"):
        st.info(st.session_state.character_duplicate_notice, icon=":material/info:")
        st.session_state.character_duplicate_notice = ""
    if render_portrait_choices():
        return

    provider_id, spec, api_key = service_in_use()
    kind_label_for_kind = {kind: label for label, kind in CHARACTER_KIND_LABELS.items()}
    # A redraw always sends the stored photograph as a reference picture, the
    # same call shape as drawing a character in for the first time, so it
    # needs the same capability rather than only a key: on Recraft it used to
    # disable on nothing, fail after the click, and explain itself only then.
    can_redraw = bool(api_key) and spec.max_reference_images >= 1
    # Describing a photograph is a text call, not an image one, so it needs
    # a text model rather than reference-image support — Recraft fails this
    # even though nothing about it stops it drawing a portrait.
    can_describe = bool(api_key) and bool(spec.text_model)

    characters = saved_characters()
    if not characters:
        st.info("No characters yet. Add your first one below.")
    else:
        columns = st.columns(3)
        for index, character in enumerate(characters):
            with columns[index % 3]:
                with st.container(border=True):
                    # A zero-byte or truncated portrait.png (a cloud-sync
                    # placeholder, a disk fault) used to raise deep inside
                    # st.image and take the whole screen down with it — every
                    # character after the bad one, and the add form, gone
                    # with no control left on the page to reach it. Degrading
                    # to a placeholder keeps the name and the delete button.
                    portrait = character_portrait(character.id)
                    if portrait is not None:
                        st.image(portrait, width="stretch")
                    else:
                        st.info(
                            "This picture could not be shown.",
                            icon=":material/broken_image:",
                        )
                    st.markdown(f"**{character.name}**")

                    if character.photos == "weak":
                        st.caption(
                            ":orange[Their photos are the weak point.] "
                            + character.photo_advice
                        )
                    sheets = sheet_previews(character.id)
                    if (
                        character.kind == "person"
                        and not sheets
                        and can_redraw
                        and faces.can_find_faces()
                    ):
                        st.caption(
                            "Drawn before Doodle made character sheets, so "
                            "pictures of them are only as good as this portrait."
                        )
                        if st.button(
                            "Draw their character sheets",
                            key=f"draw_sheets_{character.id}",
                            width="stretch",
                            icon=":material/recent_actors:",
                            help=(
                                "Draws their head from four sides and with six "
                                "expressions, from the photos on file, and new "
                                "portraits to choose from. "
                                f"{cost_of(2 + portrait_choice_count())}. "
                                "Nothing changes until you pick one."
                            ),
                        ):
                            redraw_character(character)

                    if portrait is not None and st.button(
                        "Open as a doodle",
                        key=f"open_as_doodle_{character.id}",
                        width="stretch",
                        icon=":material/open_in_new:",
                        help=(
                            "Prints, saves and colours their portrait like "
                            "any other doodle. Draws nothing new."
                        ),
                    ):
                        open_character_portrait_as_doodle(character)

                    caricature_busy_key = f"busy_caricature_{character.id}"
                    if (
                        spec.max_reference_images >= 1
                        and api_key
                        and st.button(
                            "Draw a caricature",
                            key=f"caricature_character_{character.id}",
                            width="stretch",
                            icon=":material/sentiment_very_satisfied:",
                            help=(
                                "Draws a fun, exaggerated caricature from their "
                                "photos as a new doodle. Costs one generation. "
                                "Their portrait stays as it is."
                            ),
                        )
                        and not drawing_already_in_flight(caricature_busy_key)
                    ):
                        try:
                            with mark_in_flight(caricature_busy_key):
                                draw_character_caricature_as_doodle(character)
                        except GeneratorError as exc:
                            show_guidance(exc.code, detail=str(exc))

                    if st.session_state.get("pending_character_delete") == character.id:
                        # Deleting a character removes the only copy of their
                        # picture, so the second click is the one that does it.
                        st.warning("Delete this character? This cannot be undone.")
                        confirm_col, cancel_col = st.columns(2)
                        with confirm_col:
                            if st.button(
                                "Delete for good",
                                key=f"confirm_delete_character_{character.id}",
                                width="stretch",
                                icon=":material/delete_forever:",
                            ):
                                delete_character(character.id)
                                st.session_state.pending_character_delete = ""
                                st.session_state.chosen_characters = [
                                    chosen
                                    for chosen in st.session_state.chosen_characters
                                    if chosen != character.id
                                ]
                                st.rerun()
                        with cancel_col:
                            if st.button(
                                "Keep them",
                                key=f"cancel_delete_character_{character.id}",
                                width="stretch",
                            ):
                                st.session_state.pending_character_delete = ""
                                st.rerun()
                    elif st.button(
                        "Delete",
                        key=f"delete_character_{character.id}",
                        width="stretch",
                        icon=":material/delete:",
                    ):
                        st.session_state.pending_character_delete = character.id
                        st.rerun()

                    with st.expander("Edit"):
                        # The repair for a typo or a bad likeness: change the
                        # words with no redraw, or redraw from the photograph
                        # already on disk with no fresh upload. Delete was
                        # the only control before this, and it destroys the
                        # photograph, so fixing a spelling mistake used to
                        # cost a re-upload and a paid drawing.
                        try:
                            stored = load_character_photos(character.id)
                        except FileNotFoundError:
                            stored = ()
                        if stored:
                            # The photos every redraw is drawn from, so it is
                            # plain which ones Doodle holds (Ollie, 2 December
                            # 2026).
                            st.image(list(stored), width=90)
                            st.caption(
                                f"Their photo{'s' if len(stored) > 1 else ''} "
                                "on file, used for every redraw."
                            )
                        for sheet in sheets:
                            st.image(sheet, width="stretch")
                        if sheets:
                            st.caption(
                                "Their character sheets. Every picture they "
                                "are in is drawn from these."
                            )
                        edit_name = st.text_input(
                            "Name",
                            value=character.name,
                            key=f"edit_name_{character.id}",
                        )
                        edit_kind_label = st.segmented_control(
                            "What are they",
                            list(CHARACTER_KIND_LABELS),
                            default=kind_label_for_kind.get(character.kind, "A person"),
                            key=f"edit_kind_{character.id}",
                        )
                        edit_marks = st.text_area(
                            "Always has",
                            value=character.marks,
                            key=f"edit_marks_{character.id}",
                            height=90,
                            placeholder=(
                                "Short curly hair with a side parting, round glasses."
                            ),
                        )
                        edit_details = _detail_boxes(
                            key_for=lambda field: f"edit_{field}_{character.id}",
                            character=character,
                        )
                        edit_appearance = st.text_area(
                            "How they really look",
                            value=character.appearance,
                            key=f"edit_appearance_{character.id}",
                            height=90,
                            placeholder=(
                                "Brown eyes, wavy dark-brown hair to her "
                                "shoulders, light-brown skin."
                            ),
                            help=(
                                "Used to keep their hair, eyes and skin "
                                "right when Doodle draws and colours them in."
                            ),
                        )
                        if st.button(
                            "Save changes",
                            key=f"save_character_{character.id}",
                            width="stretch",
                            icon=":material/save:",
                        ):
                            if not edit_name.strip():
                                st.error("Give them a name.")
                            else:
                                update_character(
                                    character.id,
                                    name=edit_name,
                                    kind=CHARACTER_KIND_LABELS.get(
                                        edit_kind_label or "A person", "person"
                                    ),
                                    marks=edit_marks,
                                    appearance=edit_appearance,
                                    **edit_details,
                                )
                                st.rerun()

                        if not character.appearance.strip():
                            # The repair an existing character with no
                            # description needs, without a fresh upload: the
                            # redraw button below already loads this same
                            # stored photograph.
                            describe_busy_key = f"busy_describe_{character.id}"
                            if st.button(
                                "Fill in from their photo",
                                key=f"describe_character_{character.id}",
                                width="stretch",
                                icon=":material/auto_fix_high:",
                                disabled=not can_describe,
                                help=(
                                    "Drafts their hair, eyes and skin from "
                                    "the photo already on file. Costs one "
                                    "short text description."
                                ),
                            ) and not drawing_already_in_flight(describe_busy_key):
                                try:
                                    stored_photos = pictures_on_file(character)
                                    with mark_in_flight(describe_busy_key):
                                        with st.spinner(
                                            f"Describing {character.name}…"
                                        ):
                                            description = (
                                                appearance.describe_appearance(
                                                    stored_photos[0],
                                                    provider_id=provider_id,
                                                    api_key=api_key,
                                                    more_photos=stored_photos[1:],
                                                )
                                            )
                                except GeneratorError as exc:
                                    show_guidance(exc.code, detail=str(exc))
                                else:
                                    update_character(
                                        character.id,
                                        name=character.name,
                                        kind=character.kind,
                                        marks=character.marks,
                                        appearance=description,
                                        **{
                                            field: getattr(character, field)
                                            for field in DETAIL_FIELDS
                                        },
                                    )
                                    st.rerun()

                        if not can_redraw and api_key:
                            # The key exists, so this is the capability gap,
                            # not the missing-key one: name it in advance
                            # rather than let the button fail after a click.
                            st.caption(
                                f"{spec.label} cannot draw from a picture of "
                                "someone. Connect OpenAI or Google Gemini to "
                                "redraw a portrait."
                            )
                        # How a character saved from small photos gets
                        # full-size ones without being deleted and added
                        # again. Behind a button so the add form's uploader
                        # stays the first one on the screen.
                        photos_open_key = f"changing_photos_{character.id}"
                        if st.button(
                            "Change their photos",
                            key=f"change_photos_{character.id}",
                            width="stretch",
                            icon=":material/photo_library:",
                        ):
                            st.session_state[photos_open_key] = True
                        if st.session_state.get(photos_open_key):
                            new_uploads = (
                                st.file_uploader(
                                    f"Up to six photos of {character.name}",
                                    type=list(DROP_EXTENSIONS),
                                    accept_multiple_files=True,
                                    key=f"new_photos_{character.id}",
                                )
                                or []
                            )
                            new_uploads, new_faces, new_verdict = choose_photos(
                                new_uploads,
                                key=f"close_up_{character.id}",
                                kind=character.kind,
                            )
                            if st.button(
                                "Use these photos",
                                key=f"save_photos_{character.id}",
                                width="stretch",
                                disabled=not new_uploads,
                                help=(
                                    "Replaces the photos on file. Their "
                                    "portrait stays as it is until you "
                                    "redraw it."
                                ),
                            ):
                                try:
                                    prepared = prepared_photos(new_uploads)
                                except ValueError as exc:
                                    st.error(str(exc))
                                else:
                                    update_character_photos(
                                        character.id, prepared, faces=new_faces
                                    )
                                    remember_photos(character.id, new_verdict)
                                    st.session_state[photos_open_key] = False
                                    st.session_state.character_notice = (
                                        f"{character.name}'s photos are "
                                        "changed. Redraw their portrait to "
                                        "use them."
                                    )
                                    st.rerun()

                        if st.button(
                            "Redraw their portrait",
                            key=f"redraw_character_{character.id}",
                            width="stretch",
                            icon=":material/auto_awesome:",
                            disabled=not can_redraw,
                            help=(
                                "Draws them afresh from the photos already on "
                                "file, character sheets included, for you to "
                                "choose from. Costs one generation each."
                            ),
                        ):
                            redraw_character(character)

    st.divider()
    st.subheader("Add a character")
    # The only screen that asks for a photograph of a child, so the fact and
    # the consequence belong right here, not on a Studio tab this journey
    # never visits. Kept true: it has twice described an older version of what
    # is sent (31 August and 21 December 2026).
    st.caption(
        (
            "Doodle finds and checks their face on this Mac. "
            if faces.can_find_faces()
            else ""
        )
        + "Close-ups of it are then sent to the drawing service you have "
        "connected, to describe their hair, eyes and skin, to draw them, and "
        "again with each picture they appear in, so it stays them. A toy or "
        "anything else sends the photos themselves when it is first drawn. "
        "Removing a character deletes the copies Doodle holds."
    )
    kind_label = st.segmented_control(
        "What are they",
        list(CHARACTER_KIND_LABELS),
        default="A person",
        key="character_kind",
    )
    kind = CHARACTER_KIND_LABELS.get(kind_label or "A person", "person")

    # Wrapped in the key the drop script looks for, so dragging a photograph
    # anywhere on this screen fills this uploader. Unlike the homepage's own
    # well this one stays visible: it is the control the parent came here to
    # use, and the drop only saves them the trip to the file browser. The
    # homepage's stylesheet is what hides its copy, and that stylesheet is
    # never rendered on this screen.
    with st.container(key="doodle-drop-well"):
        uploads = (
            st.file_uploader(
                "Add up to six photos",
                type=list(DROP_EXTENSIONS),
                accept_multiple_files=True,
                help=(
                    "Clear, recent, full-size photos of their face. The best set "
                    "is one from the front, one with their head turned to the "
                    "side, and one laughing."
                ),
            )
            or []
        )
    chosen_uploads = uploads
    uploads, close_ups, verdict = choose_photos(
        uploads, key="character_close_up", kind=kind
    )

    checked = kind == "person" and faces.can_find_faces() and bool(close_ups)
    if uploads and api_key and spec.text_model:
        # Fired once per distinct photo, not on every rerun: every widget on
        # this form triggers one, and Streamlit gives no other signal that
        # the file itself, rather than some other field, is what changed.
        photo_hash = hashlib.sha256(
            b"".join(
                hashlib.sha256(picture).digest()
                for picture in (
                    close_ups if checked else [u.getvalue() for u in uploads]
                )
            )
        ).hexdigest()
        if st.session_state.get("character_appearance_draft_hash") != photo_hash:
            try:
                # The close-ups where there are some: they are of the right
                # person even when the photo is of the whole family.
                draft_photos = close_ups if checked else prepared_photos(uploads)
                draft = appearance.describe_appearance(
                    draft_photos[0],
                    provider_id=provider_id,
                    api_key=api_key,
                    more_photos=draft_photos[1:],
                )
            except (ValueError, GeneratorError) as exc:
                model_watch.record_problem(
                    "description",
                    "The photo could not be described, so the description is blank.",
                    exc,
                    provider_id,
                )
                # Best-effort: a photo that cannot be described yet is not a
                # reason to block the form. The text area below is still
                # there, blank, for the parent to fill in by hand.
                draft = ""
            st.session_state.character_appearance = draft
            st.session_state.character_appearance_draft_hash = photo_hash
    render_new_problems(already_said=("photo look",))

    name = st.text_input("Name", key="character_name")
    marks = st.text_area(
        "Always has",
        key="character_marks",
        height=90,
        placeholder="Short curly hair with a side parting, round glasses.",
    )
    details = _detail_boxes(key_for=lambda field: f"character_{field}")
    looks = st.text_area(
        "How they really look",
        key="character_appearance",
        height=90,
        placeholder="Brown eyes, wavy dark-brown hair to her shoulders, light-brown skin.",
        help=(
            "Drafted from the photo, so the drawing and the colouring both "
            "match them. Correct anything it gets wrong."
        ),
    )

    if spec.max_reference_images < 1:
        # The same rule as "Colour it in for me": read the capability and do
        # not offer a button that can only fail, rather than let the parent
        # press it and be told to change provider on a screen they are not on.
        st.caption(
            f"{spec.label} cannot draw from a picture of someone. Connect "
            "OpenAI or Google Gemini to add a character."
        )
        return

    if not api_key:
        # Mirrors the capability guard above: a disabled button with no
        # explanation and no route to the Connect screen was a dead end for
        # any parent who explored the cast before typing an idea, which the
        # settings-line popover's own copy invites them to do.
        st.caption(f"Connect {spec.label}, or another provider, to add a character.")
        if st.button("Connect a provider", width="stretch", icon=":material/link:"):
            open_connect_screen("characters")
            st.rerun()
        return

    if st.button(
        "Draw them",
        type="primary",
        width="stretch",
        icon=":material/auto_awesome:",
        help=(
            "Draws them for you to look over before anything is saved. "
            f"{cost_of(portrait_choice_count() + (2 if checked else 0))}, plus "
            "one short text description from their photos."
        ),
    ):
        if drawing_already_in_flight("busy_add_character"):
            # A queued replay of a click already being handled. Drawing
            # again from here bought a real parent six identical characters
            # from what he experienced as one press each.
            return
        if not chosen_uploads:
            st.error("Add a photo first.")
            return
        typed_name = name.strip()
        if not typed_name:
            st.error("Give them a name.")
            return

        try:
            photos = prepared_photos(uploads)
        except ValueError as exc:
            st.error(str(exc))
            return

        # Read before saving: a name shared with someone already in the cast
        # is a duplicate worth mentioning, not a reason to compare the new
        # arrival with themselves.
        is_duplicate_name = typed_name.casefold() in {
            existing.name.casefold() for existing in characters
        }
        pending = {
            "target": "",
            "name": typed_name,
            "kind": kind,
            "marks": marks,
            "appearance": looks,
            "details": details,
            "brief": compose_brief(typed_name, marks, **details),
            "photos": photos,
            "faces": close_ups,
            "verdict": verdict,
            "duplicate": is_duplicate_name,
        }
        try:
            with mark_in_flight("busy_add_character"):
                draw_and_offer(pending, spinner=f"Drawing {typed_name}…")
        except GeneratorError as exc:
            # Nothing is saved on a decline: a character with no portrait must
            # never reach the store.
            show_guidance(exc.code, detail=str(exc))
