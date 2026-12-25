"""Pictures: which way to draw, how they fill the window, and what is sent."""

import re

import pytest
from PIL import Image
from rich.segment import Segment
from rich.style import Style
from textual.geometry import Offset, Size
from textual.strip import Strip
from textual_image import renderable
from textual_image.renderable import tgp

from fortress_tui import pictures as module
from fortress_tui.pictures import Backdrop, lay, legible, readable, way_to_draw

RED, BLUE, BLACK = (255, 0, 0), (0, 0, 255), (0, 0, 0)
CELLS = Size(20, 4)
CORNER = Offset(3, 2)


@pytest.fixture(autouse=True)
def cell(monkeypatch):
    monkeypatch.setattr(module, "get_cell_size", lambda: (10, 20))


@pytest.fixture
def film(tmp_path):
    """Two frames, red and blue, with the shape of the window."""
    path = tmp_path / "film.webp"
    frames = [Image.new("RGB", (200, 80), colour) for colour in (RED, BLUE)]
    frames[0].save(path, save_all=True, append_images=frames[1:], lossless=True)
    return path


def backdrop(way, path, cells=CELLS):
    made = Backdrop(way)
    made.show(path)
    made.fit(cells, BLACK)
    return made


def line(text, width=20, style=Style()):
    return Strip([Segment(text.ljust(width), style)], width)


def behind(made, strip, y=0, x=0, alone=True):
    return made.behind(strip, Offset(x, y), CORNER, alone)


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


def test_a_picture_is_veiled_on_the_side_of_the_text():
    sheet = lay(Image.new("RGB", (200, 80), RED), (200, 80), BLACK)
    reds = [sheet.getpixel((x, 40))[0] for x in (0, 60, 120, 199)]
    assert reds == sorted(reds)
    assert reds[0] == 70 and 220 <= reds[-1] <= 225


def test_a_picture_fades_before_the_end_of_a_taller_window():
    sheet = lay(Image.new("RGB", (200, 80), RED), (200, 400), BLUE)
    tall = round(80 * 1.35)
    assert sheet.getpixel((199, 0))[0] > 200
    assert sheet.getpixel((199, tall - 1))[2] > 245
    assert sheet.getpixel((199, tall)) == BLUE == sheet.getpixel((0, 399))


def test_letters_go_over_the_cells_of_the_picture(film):
    made = backdrop("blocks", film)
    red = Style(color="#ffffff", bold=True)
    drawn = behind(made, line(" go on", style=red), y=1)
    assert drawn.cell_length == 20
    assert drawn.text == "▀go on" + "▀" * 14  # the space between words is text
    letter, blank = list(drawn)[1], list(drawn)[0]
    assert letter.style.bold and letter.style.color.name == "#ffffff"
    # The colour behind a letter is dimmer than that of the picture.
    assert 0 < letter.style.bgcolor.triplet.red < blank.style.bgcolor.triplet.red
    assert blank.style.color.triplet[1:] == (0, 0)


def test_what_is_hidden_wide_or_combined_is_drawn_right(film):
    made = backdrop("blocks", film)
    hidden = Style(color="#000000", bgcolor="#000000")
    strip = Strip([
        Segment("ab", hidden), Segment("e\u0301"), Segment(" ", Style(reverse=True)),
        Segment("世"), Segment("  x"),
    ], 9)
    drawn = behind(made, strip)
    assert drawn.text == "▀▀e\u0301 世▀▀x"
    assert drawn.cell_length == sum(s.cell_length for s in drawn) == 9


def test_what_is_out_of_the_window_or_has_no_picture_stays(film):
    strip = line("go")
    assert behind(backdrop("blocks", None), strip) is strip
    made = backdrop("blocks", film)
    assert behind(made, strip, y=4) is strip
    assert behind(made, strip, y=-1) is strip
    assert behind(made, strip, x=1) is strip


def test_frames_go_by_unless_it_stands_still(film, tmp_path):
    made = backdrop("blocks", film)
    assert not made.turn()  # still, until told otherwise
    made.moving = True

    def colour():
        drawn = list(behind(made, line("")))[-1].style.bgcolor.triplet
        return "red" if drawn.red > drawn.blue else "blue"

    assert colour() == "red"
    assert made.turn() and colour() == "blue"
    made.show(film)  # it is there already
    assert colour() == "blue"
    assert made.turn() and colour() == "red"
    made.moving = False
    assert not made.turn() and colour() == "red"
    made.moving = True
    Image.new("RGB", (9, 9), BLUE).save(tmp_path / "one.png")
    made.show(tmp_path / "one.png")
    while made.melt():
        assert not made.turn()
    assert colour() == "blue"


def seen(made, y=1):
    """Which picture each column of a row has."""
    colours = [s.style.bgcolor.triplet for s in behind(made, line(""), y=y)]
    return "".join("r" if not c.blue else "b" if not c.red else "m" for c in colours)


@pytest.fixture
def blue(tmp_path):
    Image.new("RGB", (200, 80), BLUE).save(tmp_path / "blue.png")
    return tmp_path / "blue.png"


def test_a_picture_melts_into_the_next_one(film, blue):
    made = backdrop("blocks", film)
    assert not made.melt()  # there is only one
    assert seen(made) == "r" * 20
    made.show(blue)
    rows = [seen(made)]
    while made.melt():
        rows.append(seen(made))
    assert len(rows) == module.STEPS + 1
    assert rows[0] == "r" * 20 and rows[-1] == "b" * 20
    assert all(re.fullmatch("b*m*r*", row) for row in rows)
    assert set(rows[5]) == {"b", "m", "r"}


def test_a_picture_that_melts_can_give_way_to_another(film, blue):
    made = backdrop("blocks", film)
    behind(made, line(""))
    made.show(blue)
    behind(made, line(""))
    made.melt()
    made.show(film)
    assert seen(made) == "b" * 20
    while made.melt():
        pass
    assert seen(made) == "r" * 20


def test_what_runs_late_leaves_out_the_mixture(film, blue):
    made = backdrop("blocks", film)
    behind(made, line(""))
    made.show(blue)
    rows = [seen(made)]
    while made.melt(late=True):
        rows.append(seen(made))
    assert len(rows) == module.STEPS // 2 + 1
    assert rows[-1] == "b" * 20
    assert not any("m" in row for row in rows)


def test_nothing_melts_without_a_picture_or_in_another_window(film, blue):
    made = backdrop("blocks", film)
    behind(made, line(""))
    made.show(None)
    assert not made.melt()
    made.show(film)
    assert not made.melt()
    behind(made, line(""))
    made.show(blue)
    made.fit(Size(20, 5), BLACK)
    assert not made.melt()


@pytest.mark.parametrize("front, back", [
    ((244, 0, 95), (30, 20, 25)), ((255, 0, 0), (0, 0, 0)), ((0, 0, 170), (60, 40, 40)),
    ((250, 250, 0), (240, 240, 240)), ((128, 128, 128), (118, 118, 118)),
])
def test_letters_are_made_legible(front, back):
    letter = legible(front, back)
    light, dark = sorted((module._light(letter) + .05, module._light(back) + .05), reverse=True)
    # A middle grey is the one ground on which nothing has so much contrast.
    assert light / dark >= module.CONTRAST or letter in ((255, 255, 255), BLACK)
    assert letter != front


def test_letters_that_can_be_read_keep_their_colour(film):
    assert legible((255, 255, 85), (20, 10, 10)) == (255, 255, 85)
    dull = Style(color="#f4005f")
    made = backdrop("blocks", film)
    red = list(behind(made, line("go", style=dull)))[0].style
    assert red.color.triplet == legible((244, 0, 95), tuple(red.bgcolor.triplet)) != (244, 0, 95)


def test_a_line_without_picture_is_made_readable_too():
    yellow = Style(color="#ffff55", bgcolor="#e0e0e0", bold=True)
    hidden = Style(color="#e0e0e0", bgcolor="#e0e0e0")
    plain = Style(color="#ffff55")
    strip = Strip([Segment("go", yellow), Segment("on", hidden), Segment("up", plain),
                   Segment("!", None)], 7)
    drawn = readable(strip)
    first, *rest = drawn
    assert rest == list(strip)[1:] and drawn.cell_length == 7
    assert first.style.color.triplet == legible((255, 255, 85), (224, 224, 224))
    assert first.style.bold and first.style.bgcolor == yellow.bgcolor


def test_a_line_is_drawn_again_only_if_it_changes(film):
    made = backdrop("blocks", film)
    first = behind(made, line("go"))
    assert behind(made, line("go")) is first
    assert behind(made, line("on")).text.startswith("on")
    made.fit(Size(20, 5), BLACK)
    assert behind(made, line("go")) is not first


@pytest.fixture
def encoded(monkeypatch):
    """What is turned into sixels: its width in cells."""
    sent = []
    monkeypatch.setattr(
        module, "image_to_sixels",
        lambda image: sent.append(image.width // 10) or f"<{image.width // 10}>",
    )
    return sent


def written(strip):
    """What a line sends, without colours."""
    assert strip.cell_length == 20
    assert [bool(segment.control) for segment in strip] == [True]
    return re.sub(r"\x1b\[[\d;]*m", "", strip.text).replace("\x1b", "")


def test_sixels_go_under_the_letters(film, encoded):
    made = backdrop("sixel", film)
    # The row, if some cell has no text, and the letters over it.
    assert written(behind(made, line(" go  on"), y=1)) == (
        "[4;4H<20>[4;5Hgo[4;9Hon[4;24H"
    )
    assert written(behind(made, line("go"), y=2)) == "[5;4H<20>[5;4Hgo[5;24H"
    assert written(behind(made, line("x" * 20), y=3)) == "[6;4H" + "x" * 20 + "[6;24H"


def test_only_what_changes_is_sent_again(film, encoded):
    made = backdrop("sixel", film)
    behind(made, line("go"), y=1)
    assert written(behind(made, line("go"), y=1)) == "[4;24H"
    assert written(behind(made, line("go on"), y=1)) == "[4;6H on[4;24H"
    assert encoded == [20]
    # Where a letter goes away the row comes back, with its other letters.
    assert written(behind(made, line("go"), y=1)) == "[4;4H<20>[4;4Hgo[4;24H"
    made.begin_again()
    assert written(behind(made, line("go"), y=1)) == "[4;4H<20>[4;4Hgo[4;24H"
    assert encoded == [20]  # what was encoded is kept
    made.fit(Size(20, 5), BLACK)
    assert written(behind(made, line("go"), y=1)) == "[4;4H<20>[4;4Hgo[4;24H"
    assert encoded == [20] * 2


def test_a_row_that_melts_is_sent_once(film, blue, encoded):
    made = backdrop("sixel", film)
    behind(made, line("go"), y=1)
    made.show(blue)
    assert written(behind(made, line("go"), y=1)) == "[4;24H"
    sent = ""
    while made.melt():
        sent += written(behind(made, line("go"), y=1))
    # Whole and at once, with nothing between both pictures.
    assert encoded == [20, 20]
    assert sent == "[4;24H" * 2 + "[4;4H<20>[4;4Hgo[4;24H" + "[4;24H" * 7
    assert made._between is None


def test_the_rows_of_sixels_melt_from_the_top_down(film, blue, encoded):
    made = backdrop("sixel", film)
    behind(made, line("go"))
    made.show(blue)
    rows = made._cells.height
    new = []
    while made.melt():
        new.append([y for y in range(rows) if made._row(y)[0] is made._sheets[0]])
    assert rows == 4
    assert new == [
        [0], [0], [0, 1], [0, 1], [0, 1, 2], [0, 1, 2], *[[0, 1, 2, 3]] * 4,
    ]


def test_what_is_written_over_a_row_sent_again_is_too(film, encoded):
    made = backdrop("sixel", film)
    text = "x" * 7 + "世" + "x" * 9
    behind(made, Strip([Segment(text + "xx")], 20))
    drawn = written(behind(made, Strip([Segment(text + "  ")], 20)))
    assert drawn == "[3;4H<20>[3;4H" + text + "[3;24H"
    drawn = written(behind(made, Strip([Segment("  " + text[2:] + "  ")], 20)))
    assert drawn == "[3;4H<20>[3;6H" + text[2:] + "[3;24H"


def test_wide_letters_take_two_columns_over_sixels(film, encoded):
    strip = Strip([Segment("世 x" + " " * 16)], 20)
    drawn = written(behind(backdrop("sixel", film), strip))
    assert drawn == "[3;4H<20>[3;4H世 x[3;24H"


def test_under_something_else_sixels_give_way_to_cells(film, encoded):
    made = backdrop("sixel", film)
    behind(made, line("go"), y=1)
    assert behind(made, line("go"), y=1, alone=False).text == "go" + "▀" * 18
    assert behind(made, line("go", 9), y=1).text == "go" + "▀" * 7
    # And then the whole row is sent again.
    assert written(behind(made, line("go"), y=1)) == "[4;4H<20>[4;4Hgo[4;24H"


def test_sixels_do_not_move(film, encoded):
    made = backdrop("sixel", film)
    made.moving = True
    assert not made.can_move and not made.turn()
    assert len(made._frames) == 1  # the others are not even read


def test_a_real_sixel_says_its_height(film):
    drawn = behind(backdrop("sixel", film), line("")).text
    assert '"1;1;200;20#0;2;' in drawn


def test_a_piece_of_sixels_is_the_picture():
    """Read back dot by dot, as a terminal does."""
    image = Image.new("RGB", (30, 8), RED)
    image.paste(BLUE, (4, 5, 9, 7))
    image.paste((0, 255, 0), (20, 0, 21, 8))
    said = module.image_to_sixels(module.with_palette(image))
    assert said.startswith('\x1bPq"1;1;30;8#') and said.endswith("\x1b\\")
    drawn, palette = {}, {}
    x = top = colour = 0
    for number, shade, times, dots, move in re.findall(
        r"#(\d+)(?:;2;([\d;]+))?|(?:!(\d+))?([?-~])|([$-])", said[3:-2].partition("8")[2]
    ):
        if number:
            colour = int(number)
            if shade:
                palette[colour] = tuple(int(n) for n in shade.split(";"))
        elif dots:
            for _ in range(int(times or 1)):
                for dot in range(6):
                    if ord(dots) - 63 >> dot & 1:
                        assert (x, top + dot) not in drawn
                        drawn[x, top + dot] = palette[colour]
                x += 1
        else:
            x, top = 0, top + 6 * (move == "-")
    assert len(drawn) == 30 * 8
    for spot, shade in drawn.items():
        assert all(abs(a - b / 2.55) <= 1 for a, b in zip(shade, image.getpixel(spot)))


def test_kitty_shows_each_cell_of_a_picture_sent_once(film, monkeypatch):
    sent = []
    monkeypatch.setattr(tgp, "_send_tgp_message", lambda **said: sent.append(said))
    made = backdrop("tgp", film)
    drawn = behind(made, line("go"), y=1)
    assert drawn.cell_length == sum(s.cell_length for s in drawn) == 20
    behind(made, line("on"), y=2)
    placed = [said for said in sent if said.get("a") == "p"]
    assert [(said["c"], said["r"]) for said in placed] == [CELLS]
    number = placed[0]["i"]
    marks = [module._NUMBER_TO_DIACRITIC[n] for n in (1, 2, number >> 24 & 255)]
    third = list(drawn)[2]
    assert third.text == chr(module._PLACEHOLDER) + "".join(map(chr, marks))
    assert third.style.color.triplet == (number >> 16 & 255, number >> 8 & 255, number & 255)
    made.show(None)
    assert [said["I"] for said in sent if said.get("a") == "d"] == [number]


def test_a_window_too_wide_for_kitty_is_drawn_with_blocks(film):
    made = backdrop("tgp", film, Size(300, 4))
    assert behind(made, line("", 300)).text == "▀" * 300
