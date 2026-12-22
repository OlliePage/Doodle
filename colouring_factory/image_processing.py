from __future__ import annotations

from io import BytesIO
from typing import Any

from PIL import Image, ImageFilter, ImageOps, ImageStat

from .models import ProcessingOptions


def _flatten_to_white(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        background.alpha_composite(rgba)
        return background.convert("RGB")
    return image.convert("RGB")


def _should_invert(gray: Image.Image) -> bool:
    sample = gray.copy()
    sample.thumbnail((64, 64))
    mean = ImageStat.Stat(sample).mean[0]
    # A normal colouring page is overwhelmingly light. This catches scans or
    # generated images with a dark background without inverting ordinary art.
    return mean < 105


def _crop_content(
    image: Image.Image, padding_percent: float, *, ink: Image.Image | None = None
) -> Image.Image:
    """Trim the paper round the drawing. `ink` says where the drawing is when
    `image` has greys too faint to count."""

    ink_mask = ImageOps.invert(ink or image)
    bbox = ink_mask.getbbox()
    if not bbox:
        return image

    left, top, right, bottom = bbox
    content_w = max(1, right - left)
    content_h = max(1, bottom - top)
    pad = int(round(max(content_w, content_h) * max(0.0, padding_percent) / 100.0))

    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(image.width, right + pad)
    bottom = min(image.height, bottom + pad)
    return image.crop((left, top, right, bottom))


def normalise_line_art(image_bytes: bytes, options: ProcessingOptions) -> bytes:
    """Convert arbitrary artwork into a clean, binary, print-friendly PNG."""

    if not image_bytes:
        raise ValueError("No image data supplied.")

    with Image.open(BytesIO(image_bytes)) as source:
        image = _flatten_to_white(source)

    gray = ImageOps.grayscale(image)

    if options.despeckle_size in (3, 5):
        gray = gray.filter(ImageFilter.MedianFilter(options.despeckle_size))

    gray = ImageOps.autocontrast(gray, cutoff=1)
    if options.auto_invert and _should_invert(gray):
        gray = ImageOps.invert(gray)

    threshold = max(0, min(255, int(options.threshold)))
    binary = gray.point(lambda value: 255 if value >= threshold else 0, mode="L")

    if options.thicken_pixels > 0:
        kernel = min(9, 1 + (2 * int(options.thicken_pixels)))
        if kernel % 2 == 0:
            kernel += 1
        binary = binary.filter(ImageFilter.MinFilter(kernel))

    if options.crop_whitespace:
        binary = _crop_content(binary, options.padding_percent)

    # The same rebuild-from-pixels photos.py uses for a reference photograph:
    # convert/point/filter all copy Pillow's .info dict through by default,
    # so the source picture's own ICC colour profile would otherwise ride
    # into every processed PNG, and from there into every PDF built from it.
    # Image.new starts with an empty info dict, so pasting into one is what
    # actually drops it.
    stripped = Image.new(binary.mode, binary.size)
    stripped.paste(binary)

    output = BytesIO()
    stripped.save(output, format="PNG", optimize=True)
    return output.getvalue()


def tidy_shaded_art(image_bytes: bytes) -> bytes:
    """A pencil drawing made ready to print with every grey kept.

    The black-and-white pass above would reduce it to blotches. All this does
    is drop any tint and set the paper to white, so a printer is not asked to
    lay a pale grey film over the whole sheet.
    """

    if not image_bytes:
        raise ValueError("No image data supplied.")

    with Image.open(BytesIO(image_bytes)) as source:
        gray = ImageOps.grayscale(_flatten_to_white(source))
    gray = ImageOps.autocontrast(gray, cutoff=(0.1, 1))
    stripped = Image.new(gray.mode, gray.size)
    stripped.paste(gray)

    output = BytesIO()
    stripped.save(output, format="PNG", optimize=True)
    return output.getvalue()


# Paper as the models draw it is a shade or two off white, with faint mottling.
_PAPER = 232


def tidy_traced_art(image_bytes: bytes) -> bytes:
    """A page traced from a pencil drawing, with its fine lines left alone.

    The black-and-white pass turns every pale line solid black. In a face that
    fills in the eyes and turns the eyebrows into slabs, and the person is lost:
    checked on a traced page on 22 December 2026. This only makes the paper white.
    """

    if not image_bytes:
        raise ValueError("No image data supplied.")

    with Image.open(BytesIO(image_bytes)) as source:
        gray = ImageOps.grayscale(_flatten_to_white(source))
    gray = gray.point(lambda value: min(255, round(value * 255 / _PAPER)))
    ink = gray.point(lambda value: 0 if value < 200 else 255)
    gray = _crop_content(gray, ProcessingOptions().padding_percent, ink=ink)
    stripped = Image.new(gray.mode, gray.size)
    stripped.paste(gray)

    output = BytesIO()
    stripped.save(output, format="PNG", optimize=True)
    return output.getvalue()


def analyse_line_art(image_bytes: bytes) -> dict[str, Any]:
    with Image.open(BytesIO(image_bytes)) as image:
        gray = image.convert("L")
        histogram = gray.histogram()
        total = max(1, image.width * image.height)
        blackish = sum(histogram[:128])
        return {
            "width_px": image.width,
            "height_px": image.height,
            "ink_percent": round((blackish / total) * 100.0, 2),
            "mode": image.mode,
        }
