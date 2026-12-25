"""Pictures of the places, behind the text, as sharp as each terminal can.

The terminal is asked what it can do, not recognised by its name.  It has to be
asked before Textual starts reading what it answers: importing this is enough.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

from PIL import Image, ImageOps, ImageSequence
from rich.cells import cell_len
from rich.color import Color
from rich.color_triplet import ColorTriplet
from rich.console import Console
from rich.control import Control
from rich.segment import ControlType, Segment
from rich.style import Style
from textual.geometry import Offset, Size
from textual.strip import Strip
from textual_image import renderable
from textual_image._terminal import get_cell_size
from textual_image.renderable.tgp import _NUMBER_TO_DIACRITIC, _PLACEHOLDER

#: ``sixel`` and ``tgp`` are sharp; ``blocks`` paints two colours in each cell.
Way = Literal["sixel", "tgp", "blocks", "none"]
WAYS: tuple[Way, ...] = get_args(Way)
RGB = tuple[int, int, int]
#: A letter, its style and its width.
Cell = tuple[str, Style, int]
#: How much of the picture is seen, from the side of the text to the other.
VEIL = (70, 225)
#: How much taller than it is may a picture be cut to fill the window.
STRETCH = 1.35
#: A picture melts into the next one in so many steps.
STEPS = 10
#: Columns of the pieces that sixels are sent in: a whole row.  A terminal keeps
#: each piece as a picture of its own, and with a thousand of them every key
#: typed takes it seconds.
TILE = 1000
#: The least contrast of a letter with what is behind (WCAG 2, level AAA).
CONTRAST = 7
#: Colours of a picture made of sixels, and of one seen only for a moment.
COLOURS, FEW = 255, 16
NOTHING = Style()
#: For each of the six dots of a sixel, and each colour, what that dot adds.
_DOTS = [
    [bytes(1 << dot if n == colour else 0 for n in range(256)) for colour in range(COLOURS)]
    for dot in range(6)
]
_REPEATED = re.compile(rb"(.)\1{3,}")


def way_to_draw() -> Way:
    """Return the best way to draw in this terminal."""
    if renderable.Image is renderable.SixelImage:
        return "sixel"
    if renderable.Image is renderable.TGPImage:
        return "tgp"
    return "blocks" if Console().color_system in ("truecolor", "256") else "none"


@lru_cache(maxsize=65536)
def _paint(front: RGB | None, back: RGB) -> Style:
    """Return the style of a cell with these colours."""
    return Style.from_color(
        None if front is None else Color.from_triplet(ColorTriplet(*front)),
        Color.from_triplet(ColorTriplet(*back)),
    )


def _light(colour: RGB) -> float:
    """Return how bright a colour is seen, from 0 to 1."""
    red, green, blue = (
        n / 3294 if n <= 10 else ((n / 255 + 0.055) / 1.055) ** 2.4 for n in colour
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@lru_cache(maxsize=65536)
def legible(front: RGB, back: RGB) -> RGB:
    """Return *front*, as much lighter or darker as it takes to be read."""
    behind = _light(back) + 0.05
    end = 255 if 1.05 / behind > behind / 0.05 else 0
    for tenths in range(10):
        colour = tuple(round(n + (end - n) * tenths / 10) for n in front)
        light = _light(colour) + 0.05
        if max(light, behind) / min(light, behind) >= CONTRAST:
            return colour
    return (end, end, end)


def _written(style: Style, back: RGB) -> Style:
    """Return the style of a letter over that colour."""
    if style.color is None or style.color.is_default or style.reverse:
        return style + _paint(None, back)
    return style + _paint(legible(tuple(style.color.get_truecolor()), back), back)


def readable(strip: Strip) -> Strip:
    """Return a line whose letters can be read; what is hidden stays hidden."""
    return Strip([
        Segment(text, _written(style, tuple(style.bgcolor.get_truecolor())), control)
        if style and style.bgcolor and style.color != style.bgcolor
        else Segment(text, style, control)
        for text, style, control in strip
    ], strip.cell_length)


def lay(frame: Image.Image, size: tuple[int, int], ground: RGB) -> Image.Image:
    """Return *frame* over a sheet of *size* pixels, veiled where the text goes.

    It takes the whole width from the top, and fades away before its end if the
    sheet is taller.
    """
    width, height = size
    tall = min(height, round(width * frame.height / frame.width * STRETCH))
    picture = ImageOps.fit(frame, (width, tall), Image.Resampling.LANCZOS)
    low, high = VEIL
    veil = Image.linear_gradient("L").rotate(90).resize((width, tall)).point(
        [round(low + (high - low) * (n / 255) ** 1.5) for n in range(256)]
    )
    if tall < height:
        end = Image.linear_gradient("L").rotate(180).point([min(255, n * 3) for n in range(256)])
        veil = Image.composite(veil, Image.new("L", veil.size), end.resize(veil.size))
    sheet = Image.new("RGB", size, ground)
    sheet.paste(picture, (0, 0), veil)
    return sheet


def with_palette(image: Image.Image, colours: int = COLOURS) -> Image.Image:
    """Return *image* with no more than so many colours."""
    return image.quantize(
        colours, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
    )


def image_to_sixels(image: Image.Image) -> str:
    """Return what a terminal has to be told to draw an *image* with palette."""
    width, height = image.size
    dots, palette = image.tobytes(), image.getpalette() or []
    said = [b'\x1bPq"1;1;%d;%d' % (width, height)]
    said += [
        b"#%d;2;%d;%d;%d" % (n, *(round(v / 2.55) for v in palette[3 * n:3 * n + 3]))
        for n in sorted(set(dots))
    ]
    none = int.from_bytes(b"?" * width, "big")
    for top in range(0, height, 6):
        rows = [dots[y * width:(y + 1) * width] for y in range(top, min(top + 6, height))]
        for colour in sorted(set(b"".join(rows))):
            # The rows of dots are added as if each were a single number.
            band = none + sum(
                int.from_bytes(row.translate(_DOTS[dot][colour]), "big")
                for dot, row in enumerate(rows)
            )
            said.append(b"#%d%b$" % (colour, _REPEATED.sub(
                lambda run: b"!%d%b" % (len(run[0]), run[1]),
                band.to_bytes(width, "big").rstrip(b"?"),
            )))
        said.append(b"-")
    return (b"".join(said) + b"\x1b\\").decode("ascii")


def _colours(image: Image.Image, size: tuple[int, int]) -> list[RGB]:
    """Return the colours of *image* made as small as *size*, row by row."""
    values = iter(image.resize(size, Image.Resampling.BOX).tobytes())
    return list(zip(values, values, values))


def _cell(way: Way) -> tuple[int, int]:
    """Return how many dots of a picture fit in a cell."""
    return tuple(get_cell_size()) if way in ("sixel", "tgp") else (1, 2)


class _Sheet:
    """A frame ready to be drawn; each part is prepared when first needed."""

    def __init__(
        self, image: Image.Image, way: Way, cells: Size, ground: RGB, colours: int = COLOURS
    ) -> None:
        self.way = way
        self._colours = colours
        self._palette: Image.Image | None = None
        self._image = image
        self._cell = _cell(way)
        self._columns, self._rows = columns, rows = cells
        self._ground = ground
        self._halves = _colours(self._image, (columns, rows * 2))
        dimmed = Image.blend(self._image, Image.new("RGB", self._image.size, ground), 0.5)
        self._cells = _colours(dimmed, (columns, rows))
        self._sixels: dict[tuple[int, int], str] = {}
        self._kitty: renderable.TGPImage | None = None
        #: Lines drawn already, by where they are: most do not change.
        self.drawn: dict[Offset, tuple[Strip, Strip]] = {}

    def halfway(self, other: _Sheet) -> _Sheet:
        """Return this picture and *other*, half and half."""
        return _Sheet(
            Image.blend(self._image, other._image, 0.5), self.way,
            Size(self._columns, self._rows), self._ground, FEW,
        )

    def under(self, x: int, y: int) -> RGB:
        """Return the colour behind a letter, dimmer than the rest."""
        return self._cells[y * self._columns + x]

    def halves(self, x: int, y: int) -> tuple[RGB, RGB]:
        """Return the colours of the upper and lower half of a cell."""
        return (
            self._halves[2 * y * self._columns + x],
            self._halves[(2 * y + 1) * self._columns + x],
        )

    def sixels(self, y: int, tile: int) -> str:
        """Return a piece of a row as sixels."""
        if self._palette is None:
            self._palette = with_palette(self._image, self._colours)
        if (y, tile) not in self._sixels:
            across, down = self._cell
            end = min((tile + 1) * TILE, self._columns)
            self._sixels[y, tile] = image_to_sixels(
                self._palette.crop(
                    (tile * TILE * across, y * down, end * across, (y + 1) * down)
                )
            )
        return self._sixels[y, tile]

    def kitty(self, x: int, y: int) -> Segment:
        """Return the cell that shows a part of the picture sent to the terminal."""
        if self._kitty is None:
            self._kitty = renderable.TGPImage(self._image)
            self._kitty._send_image_to_terminal(*self._image.size)
            self._kitty._create_virtual_placement(self._columns, self._rows)
        number = self._kitty.terminal_image_id or 0
        marks = (_NUMBER_TO_DIACRITIC[n] for n in (y, x, number >> 24 & 255))
        return Segment(
            chr(_PLACEHOLDER) + "".join(map(chr, marks)),
            Style.from_color(Color.from_rgb(number >> 16 & 255, number >> 8 & 255, number & 255)),
        )

    def forget(self) -> None:
        """Take the picture out of the terminal."""
        if self._kitty is not None:
            self._kitty.cleanup()


class Backdrop:
    """A picture, moving if it has several frames, behind the lines of a window."""

    def __init__(self, way: Way) -> None:
        self.way = way
        self.moving = False
        self.path: Path | None = None
        self._frames: list[Image.Image] = []
        #: What the terminal has in each row of sixels: they are not sent again.
        self._sent: dict[int, tuple[list[_Sheet], Strip, list[Cell]]] = {}
        self._sheets: dict[int, _Sheet] = {}
        #: The picture that was before, while some of it is still seen, and the
        #: one between it and the new one.
        self._leaving: _Sheet | None = None
        self._between: _Sheet | None = None
        self._step = 0
        self._late = False
        self._at = 0
        self._cells = Size(0, 0)
        self._ground: RGB = (0, 0, 0)

    def show(self, path: Path | None) -> None:
        """Put the picture at *path*, if any; the one before melts into it."""
        if path == self.path:
            return
        before = self._sheets.pop(self._at, None) if path is not None else None
        sent = dict(self._sent) if before is not None else {}
        self.forget()
        self._leaving, self._step, self._sent = before, 0, sent
        self.path = path
        self._at = 0
        self._frames = []
        if path is not None:
            with Image.open(path) as image:
                self._frames = [
                    frame.convert("RGB") for frame in (
                        ImageSequence.Iterator(image) if self.can_move else [image]
                    )
                ]

    def fit(self, cells: Size, ground: RGB) -> None:
        """Make it as large as the window, over the colour of its background."""
        if self.way == "tgp" and max(cells) > len(_NUMBER_TO_DIACRITIC):
            self.way = "blocks"  # there are no marks for so many cells
        if (cells, ground) != (self._cells, self._ground):
            self.forget()
            self._cells, self._ground = cells, ground

    def forget(self) -> None:
        """Drop what was ready to be drawn."""
        for sheet in self._sheets.values():
            sheet.forget()
        self._sheets.clear()
        self._part()
        self.begin_again()

    def _part(self) -> None:
        """Take away what is left of the picture before."""
        for sheet in (self._leaving, self._between):
            if sheet is not None:
                sheet.forget()
        self._leaving = self._between = None

    def melt(self, late: bool = False) -> bool:
        """Show more of the new picture; tell whether anything changed.

        A terminal or a machine that runs *late* goes twice as fast: that leaves
        out the mixture of both pictures, which is half of the work.
        """
        if self._leaving is None:
            return False
        self._step += 1 + late
        self._late = late
        if self._step >= STEPS:
            self._part()
        return True

    def _row(self, y: int) -> list[_Sheet]:
        """Return the picture that is seen in each column of a row."""
        columns, rows = self._cells
        if self._at not in self._sheets:
            across, down = _cell(self.way)
            self._sheets[self._at] = _Sheet(
                lay(self._frames[self._at], (columns * across, rows * down), self._ground),
                self.way, self._cells, self._ground,
            )
        sheet = self._sheets[self._at]
        if self._leaving is None:
            return [sheet] * columns
        if self.way == "sixel":
            # A row is sent once, whole, from the top down: nothing in between.
            new = self._step > int(y / rows * (STEPS - 1))
            return [sheet if new else self._leaving] * columns
        if self._between is None and not self._late:
            self._between = self._leaving.halfway(sheet)
        middle = self._leaving if self._late else self._between
        stages = (self._leaving, middle, sheet)
        # From one side to the other, a little later the lower it is.
        seen = []
        for x in range(columns):
            far = 0.8 * x / columns + 0.2 * y / rows
            stage = self._step - int(far * (STEPS - 1))
            seen.append(stages[max(0, min(stage, 2))])
        return seen

    def begin_again(self) -> None:
        """Count on nothing being in the terminal: something else was drawn."""
        self._sent.clear()

    @property
    def can_move(self) -> bool:
        """Whether the terminal can keep up with a picture that moves.

        So many sixels a second leave no time to type.
        """
        return self.way in ("tgp", "blocks")

    def turn(self) -> bool:
        """Go to the next frame; tell whether there is one."""
        if not (self.moving and self.can_move) or len(self._frames) < 2:
            return False
        self._at = (self._at + 1) % len(self._frames)
        return True

    def behind(self, strip: Strip, at: Offset, corner: Offset, alone: bool) -> Strip:
        """Return a line of text with the picture behind.

        The line starts *at* that cell of the window, whose *corner* is there in
        the terminal.  Something else is drawn over it unless it is *alone*.
        """
        columns, rows = self._cells
        if not (
            self._frames and 0 <= at.y < rows and at.x + strip.cell_length <= columns
        ):
            return strip
        sheets = self._row(at.y)
        if self.way == "sixel":
            if alone and strip.cell_length == columns:
                was, had, known = self._sent.get(at.y, ([None] * columns, None, []))
                cells = known if had == strip else _by_column(_cells_of(strip))
                self._sent[at.y] = sheets, strip, cells
                old = [
                    cell if before is now else None
                    for cell, before, now in zip(known or cells, was, sheets)
                ]
                return _over_sixels(cells, old, sheets, at.y, corner + at)
            self._sent.pop(at.y, None)
        if self._leaving is not None:
            return _over_cells(strip, sheets, at)
        ready = sheets[0].drawn
        before, drawn = ready.get(at, (None, strip))
        if before != strip:
            drawn = _over_cells(strip, sheets, at)
            ready[at] = strip, drawn
        return drawn


def _over_cells(strip: Strip, sheets: list[_Sheet], at: Offset) -> Strip:
    """Return the letters over cells that have the colours of the picture."""
    x, y = at
    drawn: list[Segment] = []
    for letter, style, wide in _cells_of(strip):
        sheet = sheets[x]
        if letter:
            drawn.append(Segment(letter, _written(style, sheet.under(x, y))))
        elif sheet.way == "tgp":
            drawn.append(sheet.kitty(x, y))
        else:
            drawn.append(Segment("▀", _paint(*sheet.halves(x, y))))
        x += wide
    return Strip(drawn, strip.cell_length)


def _over_sixels(
    now: list[Cell], old: list[Cell | None], sheets: list[_Sheet], y: int, start: Offset
) -> Strip:
    """Return the tiles of a row and the letters written over them.

    What the terminal has where nothing is written stays: that is the picture.
    So only what is not as it was in the *old* row is sent.
    """
    columns = len(now)
    # The picture is missing where there was something and there is nothing now.
    tiles = sorted({
        x // TILE for x in range(columns)
        if not now[x][0] and (old[x] is None or old[x][0])
    })
    written: list[str] = []
    for tile in tiles:
        written += [Control.move_to(start.x + tile * TILE, start.y).segment.text,
                    sheets[tile * TILE].sixels(y, tile)]
    at = -1
    for x, (letter, style, wide) in enumerate(now):
        if letter and wide and (
            now[x] != old[x] or not {x // TILE, (x + wide - 1) // TILE}.isdisjoint(tiles)
        ):
            if at != x:
                written.append(Control.move_to(start.x + x, start.y).segment.text)
            written.append(_written(style, sheets[x].under(x, y)).render(letter))
            at = x + wide
    # Textual goes on writing from where the line ends.
    written.append(Control.move_to(start.x + columns, start.y).segment.text)
    return _as_it_goes("".join(written), columns)


def _as_it_goes(written: str, columns: int) -> Strip:
    """Return a line that takes those *columns* and is sent untouched."""
    return Strip([Segment(written, None, ((ControlType.CURSOR_FORWARD, 0),))], columns)


def _by_column(cells: list[Cell]) -> list[Cell]:
    """Return what there is in each column; a wide letter goes on without width."""
    return [
        (letter, style, 0 if more else wide)
        for letter, style, wide in cells for more in range(wide)
    ]


def _cells_of(strip: Strip) -> list[Cell]:
    """Return each letter of a line, its style and its width.

    The letter is empty where the picture is to be seen: what is blank or
    hidden, but for the space between two words.
    """
    cells: list[Cell] = []
    for text, style, _ in strip:
        style = style or NOTHING
        hidden = style.color is not None and style.color == style.bgcolor
        for letter in text:
            wide = cell_len(letter)
            if not wide and cells:  # goes over the one before
                before, own, width = cells[-1]
                cells[-1] = (before and before + letter, own, width)
            elif hidden or letter == " " and not style.reverse:
                cells.extend([("", style, 1)] * wide)
            else:
                cells.append((letter, style, wide))
    for i in range(1, len(cells) - 1):
        if not cells[i][0] and cells[i - 1][0].strip() and cells[i + 1][0]:
            cells[i] = (" ", cells[i][1], 1)
    return cells
