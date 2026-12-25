"""Pictures of the places, as sharp as each terminal can show them.

The terminal is asked what it can do, not recognised by its name.  It has to be
asked before Textual starts reading what it answers: importing this is enough.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, get_args

from PIL import Image, ImageSequence
from rich.console import Console
from rich.control import Control
from rich.segment import ControlType, Segment
from rich.style import Style
from textual.app import RenderResult
from textual.geometry import Region, Size
from textual.strip import Strip
from textual.widget import Widget
from textual_image import renderable
from textual_image._sixel import image_to_sixels
from textual_image._terminal import get_cell_size

#: ``sixel`` and ``tgp`` are sharp; ``blocks`` paints two colours in each cell.
Way = Literal["sixel", "tgp", "blocks", "none"]
WAYS: tuple[Way, ...] = get_args(Way)
#: Seconds each frame is seen.
PACE = 0.16
#: Fewer rows than these tell nothing.
LEAST_ROWS = 6


def way_to_draw() -> Way:
    """Return the best way to draw in this terminal."""
    if renderable.Image is renderable.SixelImage:
        return "sixel"
    if renderable.Image is renderable.TGPImage:
        return "tgp"
    return "blocks" if Console().color_system in ("truecolor", "256") else "none"


def fit(image: tuple[int, int], room: tuple[int, int], cell: tuple[int, int]) -> Size:
    """Return the columns and rows an image takes, whole, in some *room*."""
    (width, height), (columns, rows), (across, down) = image, room, cell
    columns = min(columns, rows * down * width // (height * across))
    return Size(columns, max(1, round(columns * across * height / (width * down))))


class Picture(Widget):
    """A picture, moving if it has several frames."""

    def __init__(self, way: Way) -> None:
        super().__init__(id="picture")
        self.way = way
        self.moving = True
        self.path: Path | None = None
        self._frames: list[Image.Image] = []
        self._ready: dict[int, str | renderable.TGPImage | renderable.HalfcellImage] = {}
        self._at = 0
        self._cells = Size(0, 0)

    def on_mount(self) -> None:
        self.display = False
        self.set_interval(PACE, self._turn)

    def on_unmount(self) -> None:
        self._forget()

    def show(self, path: Path | None, columns: int, rows: int) -> None:
        """Show the picture at *path*, if any, within *columns* and *rows*."""
        if path != self.path:
            self._forget()
            self.path = path
            self._at = 0
            self._frames = []
            if path is not None:
                with Image.open(path) as image:
                    self._frames = [
                        frame.convert("RGB") for frame in ImageSequence.Iterator(image)
                    ]
        self.display = bool(self._frames) and rows >= LEAST_ROWS and columns > 0
        if not self.display:
            return
        cells = fit(self._frames[0].size, (columns, rows), get_cell_size())
        if cells != self._cells:
            self._forget()
            self._cells = cells
            self.styles.width, self.styles.height = cells
        self.refresh()

    def _forget(self) -> None:
        """Drop what was ready to be drawn, also from the terminal."""
        for drawn in self._ready.values():
            if not isinstance(drawn, str):
                drawn.cleanup()
        self._ready.clear()

    def _turn(self) -> None:
        """Go to the next frame, while it is in sight."""
        if self.moving and self.display and len(self._frames) > 1 and self.screen.is_active:
            self._at = (self._at + 1) % len(self._frames)
            self.refresh()

    def _drawn(self) -> str | renderable.TGPImage | renderable.HalfcellImage:
        """Return the frame in turn, which is prepared only once."""
        if self._at not in self._ready:
            frame, (columns, rows) = self._frames[self._at], self._cells
            if self.way == "sixel":
                across, down = get_cell_size()
                self._ready[self._at] = image_to_sixels(
                    frame.resize((columns * across, rows * down), Image.Resampling.LANCZOS)
                )
            else:
                draw = renderable.TGPImage if self.way == "tgp" else renderable.HalfcellImage
                self._ready[self._at] = draw(frame, columns, rows)
        return self._ready[self._at]

    def render(self) -> RenderResult:
        drawn = self._drawn() if self._frames else ""
        return "" if isinstance(drawn, str) else drawn

    def render_lines(self, crop: Region) -> list[Strip]:
        """Draw; sixels are not text, so they go along with the last line."""
        if self.way != "sixel":
            return super().render_lines(crop)
        ground = Style(bgcolor=self.background_colors[1].rich_color)
        blank = Segment(" " * crop.width, ground)
        lines = [Strip([blank], crop.width) for _ in range(crop.height)]
        if lines and self._frames and self.screen.is_active:  # else, something covers it
            corner = self.region.offset
            end = corner + (crop.right, crop.bottom - 1)
            lines[-1] = Strip([
                blank,
                Segment(Control.move_to(*corner).segment.text),
                Segment(str(self._drawn()), None, ((ControlType.CURSOR_FORWARD, 0),)),
                # Textual goes on writing from where the line ends.
                Segment(Control.move_to(*end).segment.text),
            ], crop.width)
        return lines
