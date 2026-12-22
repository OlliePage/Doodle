from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from colouring_factory.image_processing import (
    analyse_line_art,
    normalise_line_art,
    tidy_traced_art,
)
from colouring_factory.models import ProcessingOptions


def _test_image() -> bytes:
    image = Image.new("RGB", (300, 220), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((80, 50, 220, 190), outline=(70, 70, 70), width=8)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


# Recognisable stand-in for a real colour profile, the way tests/test_photos.py
# proves photos.py's own stripping — an iPhone photo carries a genuine Display
# P3 profile, but only round-tripping (or failing to) matters here.
ICC_PROFILE = b"FAKE_ICC_PROFILE_MARKER_DOODLE_TEST_1234567890"


def _test_image_with_icc_profile() -> bytes:
    image = Image.new("RGB", (300, 220), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((80, 50, 220, 190), outline=(70, 70, 70), width=8)
    stream = BytesIO()
    image.save(stream, format="PNG", icc_profile=ICC_PROFILE)
    return stream.getvalue()


def test_processing_produces_binary_png_and_crops() -> None:
    output = normalise_line_art(
        _test_image(),
        ProcessingOptions(threshold=150, crop_whitespace=True, padding_percent=2),
    )
    with Image.open(BytesIO(output)) as image:
        histogram = image.convert("L").histogram()
        colours = {index for index, count in enumerate(histogram) if count}
        assert colours.issubset({0, 255})
        assert image.width < 300
        assert image.height < 220


def test_metrics_report_ink() -> None:
    output = normalise_line_art(_test_image(), ProcessingOptions(threshold=150))
    metrics = analyse_line_art(output)
    assert metrics["width_px"] > 0
    assert metrics["ink_percent"] > 0


def test_the_source_colour_profile_does_not_survive_the_black_and_white_pass() -> None:
    """SEC-04: Pillow's convert/point/filter chain copies `.info` through by
    default, so an uploaded picture's ICC profile rode along into every
    processed PNG and PDF. photos.py already fixes the identical problem for
    photographs by rebuilding through a fresh Image.new with an empty info
    dict; the colouring-page pipeline needs the same rebuild."""

    processed = normalise_line_art(
        _test_image_with_icc_profile(), ProcessingOptions(threshold=150)
    )
    reopened = Image.open(BytesIO(processed))

    assert reopened.info.get("icc_profile") is None
    # A PNG carries a colour profile in its own zlib-compressed "iCCP" chunk,
    # so the profile's plain bytes would not appear even if it survived;
    # checking for the chunk tag itself is what a raw-bytes check needs.
    assert b"iCCP" not in processed


def _faded_stroke_image() -> bytes:
    """A drawing containing both solid black and a pale stroke.

    gpt-image renders fine detail such as a hat brim in pale grey that trails
    off. The solid bar matters: with black and white both already present,
    autocontrast has no range left to stretch and cannot rescue the pale
    stroke, so the threshold alone decides whether it survives.
    """

    image = Image.new("RGB", (300, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 290, 30), fill=(0, 0, 0))
    draw.line((10, 80, 290, 80), fill=(230, 230, 230), width=4)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def _stroke_survives(threshold: int) -> bool:
    output = normalise_line_art(
        _faded_stroke_image(),
        ProcessingOptions(threshold=threshold, crop_whitespace=False, thicken_pixels=0),
    )
    with Image.open(BytesIO(output)) as image:
        row = image.convert("L").crop((0, 78, 300, 82)).tobytes()
    return any(value < 128 for value in row)


def test_default_threshold_keeps_pale_strokes() -> None:
    assert _stroke_survives(ProcessingOptions().threshold)


def test_old_default_threshold_erased_pale_strokes() -> None:
    # Guards the fix: 215 is what produced the broken outlines Ollie reported.
    assert not _stroke_survives(215)


def test_the_first_run_path_takes_the_tuned_defaults() -> None:
    # The first-run path repeated the processing numbers as literals, so it kept
    # the old threshold when the tuned one was raised — on the very first picture
    # a new user sees. It must read them from ProcessingOptions instead. The
    # cleaning call itself lives in _quick_clean, shared with recording, since
    # history and favourites started needing the identical clean pass too.
    app_source = (Path(__file__).resolve().parents[1] / "app.py").read_text(
        encoding="utf-8"
    )
    quick = app_source[app_source.index("def _quick_clean") :]
    quick = quick[: quick.index("\ndef ")]

    assert "ProcessingOptions(" in quick
    assert "quick_defaults.threshold" in quick
    assert str(ProcessingOptions().threshold) not in quick, (
        "the threshold is repeated as a literal and will drift again"
    )


def test_the_studio_advances_the_seed_between_generations() -> None:
    # Recraft is the only provider given a seed. Reading the nonce without
    # advancing it returned the identical set of pictures every time the same
    # idea was submitted, with no control anywhere to break the tie.
    app_source = (Path(__file__).resolve().parents[1] / "app.py").read_text(
        encoding="utf-8"
    )
    block = app_source[app_source.index("variant_prompts = [") :]
    block = block[: block.index("st.session_state.candidates")]

    assert "generation_nonce" in block
    assert "+ 1" in block, "the studio reads the seed nonce without advancing it"


def test_a_traced_page_keeps_its_pale_lines_pale() -> None:
    """Turned solid black, the lines round an eye fill it in, and the person on
    the page is lost."""

    # Off-white, mottled paper, one black outline and one fine pale line.
    page = Image.new("L", (400, 600), 246)
    page.putpixel((5, 5), 238)
    draw = ImageDraw.Draw(page)
    draw.rectangle((100, 100, 300, 500), outline=0, width=6)
    draw.line((150, 300, 250, 300), fill=150)
    source = BytesIO()
    page.save(source, "PNG")

    with Image.open(BytesIO(tidy_traced_art(source.getvalue()))) as tidy:
        shades = {shade for _count, shade in tidy.getcolors()}
        size = tidy.size

    assert shades == {0, 165, 255}, "only the paper may change"
    # The spare paper goes, mottling and all, as it does for every other page.
    assert size[0] < 260 and size[1] < 460
