"""A picture dragged onto the homepage."""

from __future__ import annotations

import hashlib
from io import BytesIO

import streamlit as st
from PIL import Image, ImageOps

from colouring_factory import appearance, model_watch
from colouring_factory.browser_drop import DROP_EXTENSIONS
from colouring_factory.generators import GeneratorError
from colouring_factory.photos import prepare_photo
from colouring_factory.providers import get_provider
from interface.services import active_provider_id, provider_key


def the_dropped_picture() -> bytes | None:
    """The prepared bytes of a picture dragged onto the page, if there is one."""

    return st.session_state.get("dropped_picture")


def clear_dropped_picture() -> None:
    """Forget the dropped picture and empty the well that took it.

    The nonce is what empties the widget. Assigning to a file uploader's own
    session key from the script body raises once the widget has been
    instantiated, which it always has by the time a click is handled, so the
    well is given a fresh key instead and Streamlit builds an empty one.
    """

    st.session_state.dropped_picture = None
    st.session_state.dropped_picture_hash = ""
    st.session_state.dropped_picture_appearance = ""
    st.session_state.dropped_picture_name = ""
    st.session_state.dropped_picture_described = False
    st.session_state.drop_well_nonce = (
        int(st.session_state.get("drop_well_nonce", 0)) + 1
    )


@st.cache_data(show_spinner=False)
def drop_thumbnail(raw: bytes) -> bytes:
    """A 64-pixel square of the dropped picture, for the prompt bar.

    Cached on the bytes themselves, the same content-addressed discipline
    character_portrait already follows. Without it a 1536-pixel PNG would be
    re-encoded on every rerun to be drawn at 32 points.
    """

    with Image.open(BytesIO(raw)) as opened:
        square = ImageOps.fit(opened.convert("RGB"), (64, 64), Image.LANCZOS)
        buffer = BytesIO()
        square.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def render_drop_well() -> None:
    """The hidden uploader a dragged picture is handed to.

    Injected JavaScript catches the drag anywhere on the page and forwards the
    file into this widget's own file input, so the bytes travel over
    Streamlit's upload endpoint and inherit the 200 MB ceiling in
    .streamlit/config.toml. Sending them back from a custom component instead
    would cap at the 25 MB Streamlit allows a widget to return, which is less
    than a phone photograph.

    It must not be rendered inside a form. A form holds its widgets back until
    its button is pressed, and a drop landing inside one stays invisible to
    Python until then; measured on 2026-08-31, eight seconds of polling saw
    nothing until the submit button was clicked.
    """

    with st.container(key="doodle-drop-well"):
        uploaded = st.file_uploader(
            "Drop a picture",
            type=list(DROP_EXTENSIONS),
            accept_multiple_files=False,
            key=f"drop_well_{int(st.session_state.get('drop_well_nonce', 0))}",
            label_visibility="collapsed",
        )
    if uploaded is not None:
        _adopt_dropped_picture(uploaded)
    # On the run after a drop, with the thumbnail already painted above.
    _describe_dropped_picture()


def _adopt_dropped_picture(uploaded) -> None:
    """Take a dropped file into the session, once per distinct picture.

    Streamlit reruns the whole script on every interaction and the well still
    holds the file, so without the hash this would re-prepare the picture and
    buy another description on every keystroke — the same guard the characters
    screen puts in front of its own appearance call.
    """

    raw = uploaded.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    if digest == st.session_state.get("dropped_picture_hash"):
        return

    spec = get_provider(active_provider_id())
    if spec.max_reference_images < 1:
        # Refused here rather than in the browser: the injected script is
        # deliberately blind to which service is connected, because a payload
        # that varies by provider would be re-inserted on every rerun. Python
        # knows, and can name the control that fixes it.
        st.session_state.home_error = f"{spec.label} cannot draw from a picture."
        st.session_state.home_error_code = "no_reference_support"
        clear_dropped_picture()
        st.rerun()

    try:
        prepared = prepare_photo(raw)
    except ValueError as error:
        st.session_state.home_error = str(error)
        st.session_state.home_error_code = ""
        clear_dropped_picture()
        st.rerun()

    st.session_state.dropped_picture = prepared
    st.session_state.dropped_picture_hash = digest
    st.session_state.dropped_picture_name = str(getattr(uploaded, "name", ""))
    st.session_state.home_error = ""
    st.session_state.home_error_code = ""
    # A drop while the demo artwork is selected would otherwise be discarded
    # without a word: draw_sample reads a picture off disk and never
    # looks at references.
    st.session_state.quick_mode = "ai"
    # Deliberately not described here. Asking the service what is in the
    # picture takes a second or two, and doing it in this run would hold the
    # whole page still while a parent waits for the thumbnail they have just
    # dropped to appear at all. This run ends now, the picture is in the bar
    # immediately, and _describe_dropped_picture does the asking on the next
    # one with something on screen to say so.
    st.session_state.dropped_picture_described = False
    st.rerun()


def _describe_dropped_picture() -> None:
    """Ask the service what is in the dropped picture. One call, once.

    A two-tone line drawing throws away colour and tone, and words are the only
    channel left for them, which is why the characters screen buys the same
    sentence for a saved character. It earns its keep twice more here: it is
    what the generating screen shows when a picture was dropped with nothing
    typed, and it is what the variation planner reads to pull several drawings
    of one picture apart from each other.

    Failure is swallowed to an empty string. The picture is the point and the
    sentence is a bonus, so a service having a bad minute must not cost a
    parent the drop.
    """

    if not the_dropped_picture() or st.session_state.get("dropped_picture_described"):
        return

    api_key, _source = provider_key()
    if not api_key:
        # Left unasked, and the flag left False so the next visit to a screen
        # with a well tries again. A first-time parent drops a photograph
        # before connecting anything; marking it described here would mean the
        # drawing was planned from the placeholder phrase for ever, because
        # connecting sends them straight to the generating screen and they
        # never pass a drop well again.
        return

    with st.spinner("Looking at your picture…"):
        try:
            described = appearance.describe_appearance(
                the_dropped_picture(),
                provider_id=active_provider_id(),
                api_key=api_key,
            )
        except (GeneratorError, ValueError) as exc:
            described = ""
            model_watch.record_problem(
                "picture",
                "Your picture was not described to the artist, only attached.",
                exc,
                active_provider_id(),
            )
        # Written inside the spinner, before its context closes. Streamlit
        # raises a queued rerun at the next element call, and the parent has
        # had the thumbnail and the Draw it button in front of them for the
        # whole of this call — pressing Enter during it would otherwise throw
        # away work already paid for.
        st.session_state.dropped_picture_appearance = described
        st.session_state.dropped_picture_described = True
    st.rerun()


# What a drawing made from a picture and no words is called before anyone has
# asked what the picture shows. Named rather than repeated, because
# plan_drawing has to recognise it to replace it.
DROPPED_PICTURE_IDEA = "the picture you dropped"


def dropped_picture_idea() -> str:
    """What to show a parent while a picture with no words is being drawn.

    The generating screen renders this as the largest words on the page and the
    connection screen shows it on the "your idea is waiting" card, so an empty
    string would leave a parent staring at a blank wait with no sign their
    picture was still held.

    Shown, not sent. It used to be both, and the scene the model was given was
    this same sentence — a description of hair colour, eye colour and skin
    tone, written to travel alongside the photograph rather than to be drawn
    from. Handed over as the scene it was drawn literally: "fine hair pulled
    back with wispy flyaways" came back as thousands of separate strokes.
    It also reached the model twice, once here and once in the character
    introduction, which doubled the weight of exactly the wrong words.
    dropped_picture_scene is what is sent now.
    """

    described = str(st.session_state.get("dropped_picture_appearance", "")).strip()
    return described or DROPPED_PICTURE_IDEA


def dropped_picture_scene(idea: str) -> str:
    """The Scene line for a drawing made from a picture and no typed words.

    The photograph itself is attached to the request, and the introduction
    already reads the description out. What the scene slot needs is the errand,
    not a second copy of the appearance: draw the thing in the picture.
    """

    return (
        idea
        if idea and idea != dropped_picture_idea()
        else "the subject of the attached picture, drawn as it is"
    )
