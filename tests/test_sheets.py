"""Cutting single heads out of a character sheet."""

from io import BytesIO

from PIL import Image, ImageDraw

from colouring_factory.sheets import cut_heads


def test_heads_are_cut_through_the_gaps_between_them() -> None:
    """Heads are never quite evenly spaced, and a straight cut into thirds
    takes a slice off somebody's shoulder."""

    sheet = Image.new("L", (900, 600), 255)
    draw = ImageDraw.Draw(sheet)
    # The first head in each row runs past the 300 pixel line.
    for row, top in enumerate((10, 320)):
        for column, (left, right) in enumerate(((20, 315), (335, 590), (625, 880))):
            shade = 40 * (row * 3 + column)
            draw.rectangle((left, top, right, top + 270), fill=shade)
    buffer = BytesIO()
    sheet.save(buffer, "PNG")

    heads = cut_heads(buffer.getvalue(), across=3, down=2)

    assert len(heads) == 6
    for place, head in enumerate(heads):
        with Image.open(BytesIO(head)) as image:
            assert image.size == (1024, 1024)
            assert abs(image.getpixel((512, 512)) - 40 * place) <= 1
            # Centred, wherever in its cell the head was.
            left, top, right, bottom = image.point(
                lambda value: 255 if value < 230 else 0
            ).getbbox()
            assert abs(left - (1024 - right)) <= 4
            assert abs(top - (1024 - bottom)) <= 4
            # Nothing of a neighbour: every edge is paper.
            assert min(image.crop((0, 0, 8, 1024)).tobytes()) > 250
            assert min(image.crop((1016, 0, 1024, 1024)).tobytes()) > 250
