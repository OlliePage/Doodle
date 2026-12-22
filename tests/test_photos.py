import struct
import zlib
from io import BytesIO

import pytest
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from colouring_factory.photos import (
    SMALL_PHOTO_EDGE_PX,
    face_close_up,
    photo_size,
    prepare_photo,
)

# Recognisable stand-in for a real colour profile — an iPhone photo carries a
# genuine Display P3 profile of its own, but the content does not matter here,
# only that it round-trips (or fails to).
ICC_PROFILE = b"FAKE_ICC_PROFILE_MARKER_DOODLE_TEST_1234567890"

# 51°30'N, 0°7'W — the coordinates a London phone photo would carry. Pillow 12
# encodes a RATIONAL from an IFDRational, not from a (numerator, denominator)
# tuple, so the fixture builds them explicitly.
GPS_LATITUDE = (IFDRational(51), IFDRational(30), IFDRational(0))
GPS_LONGITUDE = (IFDRational(0), IFDRational(7), IFDRational(0))

ORIENTATION = 0x0112
MAKE = 0x010F
GPS_IFD_POINTER = 0x8825


def _photo_with_gps(size=(60, 40), orientation=6) -> bytes:
    """A real JPEG carrying a populated GPS IFD, a Make tag and an orientation."""

    image = Image.new("RGB", size, (180, 90, 40))
    exif = Image.Exif()
    exif[MAKE] = "Apple"
    exif[0x0110] = "iPhone 15 Pro"
    exif[ORIENTATION] = orientation
    exif[GPS_IFD_POINTER] = {
        0: b"\x02\x03\x00\x00",
        1: "N",
        2: GPS_LATITUDE,
        3: "W",
        4: GPS_LONGITUDE,
        5: 0,
        6: IFDRational(12),
    }
    buffer = BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def _photo_with_icc_profile() -> bytes:
    """A real JPEG carrying an embedded ICC colour profile, as an iPhone's
    Display P3 photos do."""

    image = Image.new("RGB", (60, 40), (180, 90, 40))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", icc_profile=ICC_PROFILE)
    return buffer.getvalue()


def _oversized_header_png() -> bytes:
    """A crafted PNG whose header claims a 50,000 x 50,000 canvas.

    Genuinely allocating a photo that size would need gigabytes, so this
    fixture carries no real pixel data — it exists purely to trip Pillow's
    own decompression-bomb guard at open time, exactly as a hostile upload
    claiming implausible dimensions would.
    """

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", 50000, 50000, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x00\x00")
    return signature + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_the_fixture_really_carries_gps_and_a_make_tag() -> None:
    original = Image.open(BytesIO(_photo_with_gps()))
    exif = original.getexif()
    assert exif[MAKE] == "Apple"
    assert exif[ORIENTATION] == 6
    gps = exif.get_ifd(GPS_IFD_POINTER)
    assert gps[2] == GPS_LATITUDE
    assert b"Apple" in _photo_with_gps()


def test_gps_and_every_other_exif_tag_are_gone() -> None:
    prepared = prepare_photo(_photo_with_gps())
    reopened = Image.open(BytesIO(prepared))

    assert dict(reopened.getexif()) == {}
    assert reopened.getexif().get_ifd(GPS_IFD_POINTER) == {}
    assert "exif" not in reopened.info
    assert reopened.info.get("icc_profile") is None
    # Belt and braces against a tag surviving in a chunk getexif does not read.
    assert b"Apple" not in prepared
    assert b"GPS" not in prepared


def test_the_icc_fixture_really_carries_a_profile() -> None:
    original = Image.open(BytesIO(_photo_with_icc_profile()))
    assert original.info.get("icc_profile") == ICC_PROFILE


def test_the_icc_profile_does_not_survive_into_the_output() -> None:
    # This guards the rebuild-from-pixels step specifically: converting a
    # JPEG to PNG already drops EXIF for free, so a stripping test that only
    # checks EXIF tags can pass even if that step is deleted. A colour
    # profile is copied across a format change unless something removes it,
    # so it is what actually exercises the rebuild.
    prepared = prepare_photo(_photo_with_icc_profile())
    reopened = Image.open(BytesIO(prepared))

    assert reopened.info.get("icc_profile") is None
    # A PNG carries a colour profile in its own "iCCP" chunk, zlib-compressed,
    # so the profile's plain bytes would not appear in the file even if the
    # profile survived; checking for the chunk tag itself is what a raw-bytes
    # check on this needs to look for.
    assert b"iCCP" not in prepared


def test_the_output_really_is_a_png() -> None:
    assert Image.open(BytesIO(prepare_photo(_photo_with_gps()))).format == "PNG"


def test_orientation_six_is_baked_into_the_pixels() -> None:
    # A 60x40 landscape original with orientation 6 is a portrait photograph
    # held sideways, so the stored pixels must come back 40x60.
    prepared = prepare_photo(_photo_with_gps(size=(60, 40), orientation=6))
    assert Image.open(BytesIO(prepared)).size == (40, 60)


def test_a_large_photo_is_capped_on_its_long_edge() -> None:
    big = Image.new("RGB", (4000, 3000), "red")
    buffer = BytesIO()
    big.save(buffer, format="JPEG")
    assert Image.open(BytesIO(prepare_photo(buffer.getvalue()))).size == (1536, 1152)


def test_a_small_photo_is_not_upscaled() -> None:
    small = Image.new("RGB", (80, 60), "red")
    buffer = BytesIO()
    small.save(buffer, format="PNG")
    assert Image.open(BytesIO(prepare_photo(buffer.getvalue()))).size == (80, 60)


def test_transparency_is_flattened_onto_white() -> None:
    transparent = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    buffer = BytesIO()
    transparent.save(buffer, format="PNG")
    flattened = Image.open(BytesIO(prepare_photo(buffer.getvalue())))
    assert flattened.mode == "RGB"
    assert flattened.getpixel((5, 5)) == (255, 255, 255)


def test_empty_and_unreadable_input_are_refused() -> None:
    with pytest.raises(ValueError):
        prepare_photo(b"")
    with pytest.raises(ValueError):
        prepare_photo(b"this is not a picture")


def test_an_implausibly_large_declared_size_is_refused() -> None:
    # A 68-byte file can declare a 50,000 x 50,000 canvas; Pillow's own guard
    # against decompression bombs stops the allocation, but it raises a plain
    # Exception the caller does not expect, so prepare_photo must translate
    # it into the ValueError its docstring promises.
    with pytest.raises(ValueError):
        prepare_photo(_oversized_header_png())


def _16bit_greyscale_png(size=(8, 8), fill=40000) -> bytes:
    """A real 16-bit-per-pixel greyscale PNG, built by hand.

    Pillow can decode this format but not encode it without triggering its
    own deprecation warning for saving "I" mode as PNG, so the bytes are
    assembled directly the way _oversized_header_png above does — this is
    what a flatbed scanner or an image editor produces routinely, not an
    exotic input.
    """

    width, height = size

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 16, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + struct.pack(">H", fill) * width for _row in range(height))
    idat = zlib.compress(raw)
    return signature + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_a_16bit_photo_is_rescaled_not_clipped_to_white() -> None:
    # Pillow opens a 16-bit greyscale PNG as mode I;16, holding values up to
    # 65535; converting that straight to RGB clips anything over 255 instead
    # of rescaling, so a genuine mid-tone photograph came out a blank white
    # square while prepare_photo still reported success.
    source = _16bit_greyscale_png(fill=40000)
    assert Image.open(BytesIO(source)).mode in ("I", "I;16")

    prepared = prepare_photo(source)
    reopened = Image.open(BytesIO(prepared))

    assert reopened.mode == "RGB"
    pixel = reopened.getpixel((0, 0))
    assert pixel != (255, 255, 255), "the photo came out a blank white square"
    # 40000 / 257 == 155.6; allow a little slack for the floor division.
    assert all(150 <= channel <= 160 for channel in pixel), pixel


def test_a_heic_photograph_can_be_read() -> None:
    pillow_heif = pytest.importorskip("pillow_heif")
    source = Image.new("RGB", (120, 80), (200, 30, 40))
    buffer = BytesIO()
    pillow_heif.from_pillow(source).save(buffer, format="HEIF", quality=60)
    prepared = prepare_photo(buffer.getvalue())
    assert Image.open(BytesIO(prepared)).size == (120, 80)


def test_a_photo_the_size_of_the_saved_ones_counts_as_small() -> None:
    """Aria, Naomi and Ollie were all saved from photos 480 to 640 pixels
    across, which left Naomi's face about 80 pixels wide."""

    buffer = BytesIO()
    Image.new("RGB", (480, 640), (200, 180, 160)).save(buffer, format="JPEG")
    assert max(photo_size(buffer.getvalue())) < SMALL_PHOTO_EDGE_PX


def test_an_unreadable_photo_has_no_size() -> None:
    assert photo_size(b"not a picture") is None


def _photo_with_a_head(size=(2000, 2000), head=(900, 400, 1100, 650)) -> bytes:
    """A white picture with a red block where the head is."""

    image = Image.new("RGB", size, "white")
    image.paste((220, 20, 20), head)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _box(head=(900, 400, 1100, 650), size=(2000, 2000)) -> tuple[float, ...]:
    width, height = size
    left, top, right, bottom = head
    return (left / width, top / height, right / width, bottom / height)


def _open(png: bytes) -> Image.Image:
    return Image.open(BytesIO(png)).convert("RGB")


def test_the_close_up_is_square_and_has_the_head_in_it() -> None:
    close_up = _open(face_close_up(_photo_with_a_head(), _box()))

    width, height = close_up.size
    assert width == height
    # The head sits across the middle, a little above centre, leaving room
    # below it for the shoulders.
    assert close_up.getpixel((width // 2, int(height * 0.4))) == (220, 20, 20)
    assert close_up.getpixel((2, 2)) == (255, 255, 255)


def test_tighter_and_looser_change_how_much_is_around_the_head() -> None:
    photo = _photo_with_a_head()

    sizes = [face_close_up(photo, _box(), room=room) for room in (0.75, 1.0, 1.4)]

    edges = [_open(png).size[0] for png in sizes]
    assert edges[0] < edges[1] < edges[2]


def test_the_close_up_is_cut_from_the_full_size_photo() -> None:
    """Cut before any shrinking, so a phone's 4000-pixel original gives the
    face its full detail rather than the stored copy's 1536 pixels."""

    photo = _photo_with_a_head(size=(4000, 4000), head=(1800, 800, 2200, 1300))

    close_up = _open(face_close_up(photo, _box((1800, 800, 2200, 1300), (4000, 4000))))

    assert close_up.size[0] > 1000


def test_a_head_near_the_edge_stays_inside_the_picture() -> None:
    photo = _photo_with_a_head(size=(800, 600), head=(0, 0, 300, 400))

    close_up = _open(face_close_up(photo, _box((0, 0, 300, 400), (800, 600)), room=1.4))

    assert close_up.size[0] == close_up.size[1] <= 600
    assert close_up.getpixel((5, 5)) == (220, 20, 20)


def test_an_impossible_box_is_refused() -> None:
    with pytest.raises(ValueError):
        face_close_up(_photo_with_a_head(), (0.6, 0.1, 0.3, 0.5))
