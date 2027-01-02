from pathlib import Path

import pytest
from PIL import Image

from photomanager.domain.entities import Placement
from photomanager.domain.enums import FitMode
from photomanager.indexing.exif import extract_exif
from photomanager.indexing.thumbnails import generate_thumbnail
from photomanager.printing.renderer import _compose_slot_image
from photomanager.printing.templates import SlotRect
from photomanager.system.images import open_upright

RED, BLUE = (220, 0, 0), (0, 0, 200)


def scene() -> Image.Image:
    """Landscape, red in the top left quarter and blue elsewhere."""
    img = Image.new("RGB", (1200, 800), BLUE)
    img.paste(RED, (0, 0, 600, 400))
    return img


def exif(orientation: int = 1) -> Image.Exif:
    data = Image.Exif()
    data[274] = orientation
    data[271], data[272] = "Apple", "iPhone 15\x00"
    data.get_ifd(0x8769)[36867] = "2024:05:01 10:00:00"
    gps = data.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (18.0, 31.0, 12.0), "E", (73.0, 51.0, 0.0)
    return data


# How the pixels are stored for each orientation note, so that the photo looks like scene().
STORED = {
    1: scene(),
    2: scene().transpose(Image.Transpose.FLIP_LEFT_RIGHT),
    3: scene().rotate(180),
    4: scene().transpose(Image.Transpose.FLIP_TOP_BOTTOM),
    5: scene().transpose(Image.Transpose.TRANSPOSE),
    6: scene().rotate(90, expand=True),
    7: scene().transpose(Image.Transpose.TRANSVERSE),
    8: scene().rotate(-90, expand=True),
}


def near(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    return all(abs(x - y) < 20 for x, y in zip(a, b, strict=True))


@pytest.mark.parametrize("orientation", range(1, 9))
def test_every_rotation_ends_up_upright(tmp_path: Path, orientation: int) -> None:
    src = tmp_path / "p.jpg"
    STORED[orientation].save(src, quality=95, exif=exif(orientation))

    data = extract_exif(src)
    assert (data.width, data.height, data.orientation) == (1200, 800, orientation)

    for img in (
        open_upright(src),
        open_upright(src, at_least=300),
        Image.open(generate_thumbnail(src, tmp_path / "t", "ab" * 32)),
        _compose_slot_image(
            src,
            Placement(id=1, page_id=1, slot_index=0, photo_id=1, fit_mode=FitMode.FILL),
            SlotRect(x=0, y=0, w=90, h=60),
        ),
    ):
        w, h = img.size
        assert w > h
        assert near(img.getpixel((w // 10, h // 10)), RED)
        assert near(img.getpixel((w * 9 // 10, h * 9 // 10)), BLUE)


def test_heic_details_are_read(tmp_path: Path) -> None:
    src = tmp_path / "p.heic"
    scene().save(src, exif=exif())
    data = extract_exif(src)
    assert data.taken_at is not None
    assert data.taken_at.strftime("%Y-%m-%d %H:%M") == "2024-05-01 10:00"
    assert data.camera == "Apple iPhone 15"
    assert data.latitude == pytest.approx(18.52)
    assert data.longitude == pytest.approx(73.85)


def test_unusual_pictures(tmp_path: Path) -> None:
    Image.new("RGBA", (300, 200), (255, 0, 0, 0)).save(tmp_path / "clear.png")
    Image.new("CMYK", (300, 200), (0, 255, 255, 0)).save(tmp_path / "ink.jpg")
    Image.new("I;16", (300, 200), 65535).save(tmp_path / "deep.png")
    assert open_upright(tmp_path / "clear.png").getpixel((5, 5)) == (255, 255, 255)
    assert near(open_upright(tmp_path / "ink.jpg").getpixel((5, 5)), (254, 0, 0))
    assert open_upright(tmp_path / "deep.png").getpixel((5, 5)) == (255, 255, 255)
