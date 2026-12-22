from __future__ import annotations

import math
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

# A phone photograph carries the camera make, the capture time and, very often,
# the exact coordinates of a family home. None of that belongs in a file handed
# to a third-party image API, so every reference photograph is re-encoded from
# pixels alone before it is stored.
MAX_PHOTO_EDGE_PX = 1536

# Doodle Studio's own "Upload artwork" door takes line art a parent already
# has, such as a scanned A4 page, rather than a reference photo — a 300dpi A4
# scan is already ~2481x3508, well past MAX_PHOTO_EDGE_PX, and clipping it to
# a photo-reference size would visibly degrade something meant to be printed.
# It carries the same GPS/camera/ICC risk whenever the "artwork" happens to be
# a phone photo, so it is worth the same metadata strip; only the size budget
# differs, generous enough that no realistic scan or photo is ever touched.
MAX_ARTWORK_EDGE_PX = 6000

# Photographs straight off an iPhone are HEIC, which Pillow cannot open on its
# own. This is the one runtime dependency the characters feature adds; a photo
# feature that cannot read the format most family photographs are in is broken
# on arrival.
try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover - only in an incomplete installation.
    # Silent on purpose: everything else about a photograph still works, and a
    # PNG or JPEG must not be refused because a HEIC decoder is missing. The
    # cost of that silence was paid on 2026-08-31, when the package turned out
    # to be absent from the running environment and dropping an iPhone photo
    # failed with nothing on screen explaining why. The cause was the version
    # pin rather than the machine: requirements.txt capped this below 1.0, the
    # newest version under that cap publishes no wheel for Python 3.14, and
    # building it from source needs a libheif that is not installed. Raising
    # the pin to 1.x, which does publish that wheel, fixed it. Keep the pin
    # ahead of the Python this runs on.
    pass


# Below this the face in an ordinary family snapshot is too few pixels for a
# likeness. All three characters saved on 31 August 2026 came from photos 480
# to 640 pixels across, most likely shrunk on their way off the phone, which
# left Naomi's face about 80 pixels wide. Doodle warns rather than refuses: a
# small photo is sometimes the only one there is.
SMALL_PHOTO_EDGE_PX = 1000


def photo_size(photo_bytes: bytes) -> tuple[int, int] | None:
    """Width and height as stored in the file, or None when it cannot be read
    at all, which prepare_photo reports in its own words."""

    try:
        with Image.open(BytesIO(photo_bytes)) as source:
            return source.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None


def prepare_photo(photo_bytes: bytes, max_edge: int = MAX_PHOTO_EDGE_PX) -> bytes:
    """Normalise an uploaded reference photograph into a bare PNG.

    Applies the EXIF orientation so a portrait phone photo is not stored on its
    side, discards every metadata block including GPS coordinates, caps the long
    edge so a 48-megapixel original does not become a 60 MB upload, and re-encodes
    as PNG so the "image/png" the generators send is the truth.
    """

    if max_edge < 1:
        raise ValueError("The pixel cap must be at least one pixel.")

    flattened = upright_rgb(photo_bytes)
    if max(flattened.size) > max_edge:
        flattened.thumbnail((max_edge, max_edge), Image.LANCZOS)
    return _bare_png(flattened)


# How far a close-up reaches around the face, as a multiple of the face's
# longer side: enough for the hair, the neck and the tops of the shoulders,
# which a head-and-shoulders portrait shows, without the rest of the room.
_CLOSE_UP_REACH = 2.6
# The close-up's centre sits this far below the face's centre, as a share of
# the face's height, so the space it adds goes to the shoulders, not the sky.
_CLOSE_UP_DROP = 0.45
MAX_CLOSE_UP_EDGE_PX = 1024


def face_close_up(
    photo_bytes: bytes, box: tuple[float, float, float, float], room: float = 1.0
) -> bytes:
    """A square head-and-shoulders crop around the face `box` marks.

    `box` is (left, top, right, bottom) as fractions of the picture, forehead
    to chin. `room` widens or narrows the crop: 0.75 tighter, 1.4 looser.
    Cut from the full-size original, before any shrinking, so the face keeps
    every pixel the phone gave it.
    """

    left, top, right, bottom = box
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1) or room <= 0:
        raise ValueError("That is not a box around a face.")

    image = upright_rgb(photo_bytes)
    width, height = image.size
    head_width = (right - left) * width
    head_height = (bottom - top) * height
    side = min(max(head_width, head_height) * _CLOSE_UP_REACH * room, width, height)
    centre_x = (left + right) / 2 * width
    centre_y = (top + bottom) / 2 * height + head_height * _CLOSE_UP_DROP
    crop_left = min(max(centre_x - side / 2, 0), width - side)
    crop_top = min(max(centre_y - side / 2, 0), height - side)
    close_up = image.crop(
        (
            round(crop_left),
            round(crop_top),
            round(crop_left + side),
            round(crop_top + side),
        )
    )
    if close_up.size[0] > MAX_CLOSE_UP_EDGE_PX:
        close_up.thumbnail((MAX_CLOSE_UP_EDGE_PX, MAX_CLOSE_UP_EDGE_PX), Image.LANCZOS)
    return _bare_png(close_up)


# How much of the picture around a measured face a close-up takes in, as a
# multiple of the face's height from eyebrows to chin: all of the hair, the neck
# and the top of the shoulders, so the face itself fills a good 40% of it.
_HEAD_REACH = 2.4
_HEAD_CENTRE = 0.38


def head_close_up(
    photo_bytes: bytes | Image.Image,
    box: tuple[float, float, float, float],
    eyes: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> bytes:
    """A square, level close-up of the head whose measured face `box` marks.

    Unlike face_close_up this trusts the box, so it is much tighter, and turns
    the picture until the eyes are level: a tilted head otherwise reads as a
    lopsided face. Where the head is near an edge the space beyond it is left
    white. Shifting the crop back inside the picture instead is how one stored
    close-up came to show a child's dress.
    """

    image = upright_rgb(photo_bytes)
    width, height = image.size
    left, top, right, bottom = box
    tall = (bottom - top) * height
    if tall <= 0 or right <= left:
        raise ValueError("That is not a box around a face.")
    centre_x = (left + right) / 2 * width
    centre_y = (top + (bottom - top) * _HEAD_CENTRE) * height
    half = tall * _HEAD_REACH / 2

    tilt = 0.0
    if eyes is not None:
        (x1, y1), (x2, y2) = eyes
        tilt = math.degrees(math.atan2((y2 - y1) * height, (x2 - x1) * width))
        # Past this the "eyes" are more likely a side view than a tilted head.
        if abs(tilt) > 45:
            tilt = 0.0

    # Room for the corners a turned square swings through.
    reach = math.ceil(half * 1.5)
    area = Image.new("RGB", (reach * 2, reach * 2), "white")
    area.paste(image, (round(reach - centre_x), round(reach - centre_y)))
    if tilt:
        area = area.rotate(tilt, resample=Image.BICUBIC, fillcolor="white")
    edge = round(half)
    close_up = area.crop((reach - edge, reach - edge, reach + edge, reach + edge))
    return _bare_png(
        close_up.resize((MAX_CLOSE_UP_EDGE_PX, MAX_CLOSE_UP_EDGE_PX), Image.LANCZOS)
    )


def upright_rgb(photo_bytes: bytes | Image.Image) -> Image.Image:
    """The photograph the right way up. One already opened comes straight back,
    because opening a 48-megapixel HEIC takes most of a second."""

    if isinstance(photo_bytes, Image.Image):
        return photo_bytes
    if not photo_bytes:
        raise ValueError("No photograph was supplied.")

    try:
        with Image.open(BytesIO(photo_bytes)) as source:
            source.load()
            # Rotation first: the orientation tag is about to be thrown away with
            # the rest of the metadata, so it has to be baked into the pixels
            # while it is still readable.
            rotated = ImageOps.exif_transpose(source) or source
            flattened = _flatten_to_white(rotated)
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("That file could not be read as a photograph.") from exc
    except Image.DecompressionBombError as exc:
        # A crafted header can claim billions of pixels while weighing only a
        # few dozen bytes; Pillow's own guard stops the allocation, but that
        # guard raises a plain Exception, not one of the above, so it has to
        # be turned into the ValueError this function promises its callers.
        raise ValueError(
            "That photograph is too large to process. Please choose a smaller file."
        ) from exc
    return flattened


def _bare_png(flattened: Image.Image) -> bytes:
    # Copying the pixels into a freshly created image is what actually strips the
    # metadata: Image.new starts with an empty info dictionary, so there is no
    # EXIF block, no ICC profile and no PNG text chunk left for the encoder.
    stripped = Image.new("RGB", flattened.size)
    stripped.paste(flattened)

    output = BytesIO()
    stripped.save(output, format="PNG", optimize=True)
    return output.getvalue()


_HIGH_BIT_DEPTH_MODES = ("I", "I;16", "I;16B", "I;16L", "I;16N")


def _flatten_to_white(image: Image.Image) -> Image.Image:
    # Deliberately duplicated from image_processing._flatten_to_white: that copy
    # serves the colouring-page pipeline and this one serves photo intake, and
    # coupling them would let a change meant for one silently alter the other.
    if image.mode in _HIGH_BIT_DEPTH_MODES:
        # A 16-bit-per-channel greyscale PNG — routine output from a flatbed
        # scanner — opens in one of these modes holding values up to 65535.
        # Image.convert("RGB") on them clips anything above 255 instead of
        # rescaling, so a genuine mid-tone photograph comes out solid white.
        # Dividing down first, while the full range is still there, is what
        # makes the later convert lossless rather than a clip.
        image = image.point(lambda value: value / 257).convert("L")
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        background.alpha_composite(rgba)
        return background.convert("RGB")
    return image.convert("RGB")
