"""Pictures: which way to draw, how large, and what is sent to the terminal."""

import asyncio
import re

import pytest
from PIL import Image
from textual.app import App
from textual.geometry import Size
from textual.screen import ModalScreen
from textual_image import renderable
from textual_image.renderable import tgp

from fortress_tui import pictures as module
from fortress_tui.pictures import Picture, fit, way_to_draw

RED, BLUE = (255, 0, 0), (0, 0, 255)


@pytest.fixture
def film(tmp_path):
    """Two frames of 40 by 20: red, then blue."""
    path = tmp_path / "film.webp"
    Image.new("RGB", (40, 20), RED).save(
        path, save_all=True, append_images=[Image.new("RGB", (40, 20), BLUE)], lossless=True
    )
    return path


def run(way, steps):
    class Cinema(App):
        def compose(self):
            yield Picture(way)

    async def session():
        app = Cinema()
        async with app.run_test(size=(60, 30)) as pilot:
            await pilot.pause()
            await steps(app, app.query_one(Picture), pilot)

    asyncio.run(session())


@pytest.fixture(autouse=True)
def by_hand(monkeypatch):
    """Frames go by only when a test says so."""
    monkeypatch.setattr(module, "PACE", 3600)


@pytest.mark.parametrize("best, colours, way", [
    (renderable.SixelImage, None, "sixel"),
    (renderable.TGPImage, None, "tgp"),
    (renderable.HalfcellImage, "truecolor", "blocks"),
    (renderable.HalfcellImage, "256", "blocks"),
    (renderable.HalfcellImage, "standard", "none"),
    (renderable.UnicodeImage, None, "none"),
])
def test_the_way_to_draw_is_the_best_of_the_terminal(best, colours, way, monkeypatch):
    monkeypatch.setattr(renderable, "Image", best)
    monkeypatch.setattr(module, "Console", lambda: type("C", (), {"color_system": colours}))
    assert way_to_draw() == way


def test_a_picture_keeps_its_shape():
    assert fit((40, 20), (100, 10), (10, 20)) == Size(40, 10)  # as tall as there is room
    assert fit((40, 20), (20, 10), (10, 20)) == Size(20, 5)  # as wide
    assert fit((4000, 20), (20, 10), (10, 20)) == Size(20, 1)


def test_blocks_move_and_stand_still(film):
    async def steps(app, picture, pilot):
        def colour():
            return picture.render_line(0)._segments[0].style.color.triplet

        assert not picture.display
        picture.show(film, 50, 10)
        await pilot.pause()
        assert picture.region.size == Size(40, 10)
        assert colour() == RED
        picture._turn()
        assert colour() == BLUE
        picture._turn()
        assert colour() == RED
        picture.moving = False
        picture._turn()
        assert colour() == RED
        picture.moving = True
        picture.show(film, 50, 5)
        assert not picture.display  # too low to tell anything
        picture._turn()
        picture.show(film, 50, 10)
        assert picture.display and colour() == RED
        picture.show(None, 50, 10)
        assert not picture.display
        assert str(picture.render()) == ""

    run("blocks", steps)


def test_sixels_are_encoded_once_and_wait_while_covered(film, monkeypatch):
    sent = []

    def encode(image):
        sent.append((image.size, image.getpixel((0, 0))))
        return f"<{len(sent)}>"

    monkeypatch.setattr(module, "image_to_sixels", encode)

    async def steps(app, picture, pilot):
        def written():
            lines = picture.render_lines(picture.size.region)
            assert [line.cell_length for line in lines] == [40] * 10
            return "".join(line.text for line in lines).replace(" ", "")

        picture.show(film, 50, 10)
        await pilot.pause()
        assert picture.render_lines(picture.size.region.shrink((0, 0, 10, 0))) == []
        assert written() == "\x1b[1;1H<1>\x1b[10;41H"
        for _ in range(4):
            picture._turn()
            written()
        assert sent == [((400, 200), RED), ((400, 200), BLUE)]
        app.push_screen(ModalScreen())
        await pilot.pause()
        assert written() == ""
        picture._turn()
        app.pop_screen()
        await pilot.pause()
        assert written() == "\x1b[1;1H<1>\x1b[10;41H"  # it did not move meanwhile
        picture.show(film, 50, 8)
        await pilot.pause()
        assert sent[-1] == ((320, 160), RED)
        assert str(picture.render()) == ""

    run("sixel", steps)


def test_a_real_sixel():
    drawn = module.image_to_sixels(Image.new("RGB", (6, 6), RED))
    assert re.fullmatch(r"\x1bP.*#\d+;2;100;0;0.*\x1b\\", drawn, re.DOTALL)


def test_kitty_forgets_what_is_not_shown_any_more(film, monkeypatch):
    sent = []
    monkeypatch.setattr(tgp, "_send_tgp_message", lambda **said: sent.append(said))

    async def steps(app, picture, pilot):
        picture.show(film, 50, 10)
        await pilot.pause()
        picture._turn()
        await pilot.pause()
        picture._turn()
        await pilot.pause()
        images = {said["i"] for said in sent if "f" in said}
        assert len(images) == 2  # each frame travels once
        picture.show(None, 50, 10)
        assert {said["I"] for said in sent if said.get("a") == "d"} == images

    run("tgp", steps)
