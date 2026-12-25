"""Pictures of the places, behind the text, as sharp as each terminal can.

The terminal is asked what it can do, not recognised by its name.  It has to be
asked before Textual starts reading what it answers: importing this is enough.
"""

from __future__ import annotations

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
from textual_image._sixel import SixelOptions, image_to_sixels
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
NOTHING = Style()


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


def _colours(image: Image.Image, size: tuple[int, int]) -> list[RGB]:
    """Return the colours of *image* made as small as *size*, row by row."""
    values = iter(image.resize(size, Image.Resampling.BOX).tobytes())
    return list(zip(values, values, values))


class _Sheet:
    """A frame ready to be drawn; each part is prepared when first needed."""

    def __init__(self, frame: Image.Image, way: Way, cells: Size, ground: RGB) -> None:
        self.way = way
        self._cell = get_cell_size() if way in ("sixel", "tgp") else (1, 2)
        columns, rows = cells
        self._image = lay(frame, (columns * self._cell[0], rows * self._cell[1]), ground)
        self._columns, self._rows = cells
        self._halves = _colours(self._image, (columns, rows * 2))
        dimmed = Image.blend(self._image, Image.new("RGB", self._image.size, ground), 0.5)
        self._cells = _colours(dimmed, (columns, rows))
        self._sixels: dict[tuple[int, int, int], str] = {}
        self._kitty: renderable.TGPImage | None = None
        #: Lines drawn already, by where they are: most do not change.
        self.drawn: dict[Offset, tuple[Strip, Strip]] = {}

    def under(self, x: int, y: int) -> RGB:
        """Return the colour behind a letter, dimmer than the rest."""
        return self._cells[y * self._columns + x]

    def halves(self, x: int, y: int) -> tuple[RGB, RGB]:
        """Return the colours of the upper and lower half of a cell."""
        return (
            self._halves[2 * y * self._columns + x],
            self._halves[(2 * y + 1) * self._columns + x],
        )

    def sixels(self, y: int, start: int, end: int) -> str:
        """Return the cells of a row from *start* to before *end* as sixels."""
        if (y, start, end) not in self._sixels:
            across, down = self._cell
            self._sixels[y, start, end] = image_to_sixels(
                self._image.crop((start * across, y * down, end * across, (y + 1) * down)),
                SixelOptions(colors=96),
            )
        return self._sixels[y, start, end]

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
        self._sent: dict[int, tuple[_Sheet, Strip, list[Cell]]] = {}
        self._sheets: dict[int, _Sheet] = {}
        self._at = 0
        self._cells = Size(0, 0)
        self._ground: RGB = (0, 0, 0)

    def show(self, path: Path | None) -> None:
        """Put the picture at *path*, if any."""
        if path == self.path:
            return
        self.forget()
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
        self.begin_again()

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
        if self._at not in self._sheets:
            self._sheets[self._at] = _Sheet(
                self._frames[self._at], self.way, self._cells, self._ground
            )
        sheet = self._sheets[self._at]
        if self.way == "sixel":
            if alone and strip.cell_length == columns:
                was, had, known = self._sent.get(at.y, (None, None, None))
                if was is not sheet:
                    known = None
                cells = known if had == strip and known else _by_column(_cells_of(strip))
                self._sent[at.y] = sheet, strip, cells
                return _over_sixels(cells, known, sheet, at.y, corner + at)
            self._sent.pop(at.y, None)
        before, drawn = sheet.drawn.get(at, (None, strip))
        if before != strip:
            drawn = _over_cells(strip, sheet, at)
            sheet.drawn[at] = strip, drawn
        return drawn


def _over_cells(strip: Strip, sheet: _Sheet, at: Offset) -> Strip:
    """Return the letters over cells that have the colours of the picture."""
    x, y = at
    drawn: list[Segment] = []
    for letter, style, wide in _cells_of(strip):
        if letter:
            drawn.append(Segment(letter, style + _paint(None, sheet.under(x, y))))
        elif sheet.way == "tgp":
            drawn.append(sheet.kitty(x, y))
        else:
            drawn.append(Segment("▀", _paint(*sheet.halves(x, y))))
        x += wide
    return Strip(drawn, strip.cell_length)


def _over_sixels(
    now: list[Cell], known: list[Cell] | None, sheet: _Sheet, y: int, start: Offset
) -> Strip:
    """Return a row of sixels and the letters written over it.

    What the terminal has where nothing is written stays: that is the picture.
    So, if it is *known* what the row had, only what changes is sent.
    """
    columns = len(now)
    end = Control.move_to(start.x + columns, start.y).segment.text
    if now is known:
        return _as_it_goes(end, columns)
    old = known or [None] * columns
    # The picture is missing where there was something and there is nothing now.
    bare = [x for x in range(columns) if not now[x][0] and (old[x] is None or old[x][0])]
    first, last = (bare[0], bare[-1] + 1) if bare else (0, 0)
    written: list[str] = []
    if bare:
        written += [Control.move_to(start.x + first, start.y).segment.text,
                    sheet.sixels(y, first, last)]
    at = -1
    for x, (letter, style, wide) in enumerate(now):
        if letter and wide and (first <= x < last or now[x] != old[x]):
            if at != x:
                written.append(Control.move_to(start.x + x, start.y).segment.text)
            written.append((style + _paint(None, sheet.under(x, y))).render(letter))
            at = x + wide
    # Textual goes on writing from where the line ends.
    return _as_it_goes("".join((*written, end)), columns)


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
