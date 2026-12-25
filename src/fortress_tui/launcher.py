"""Choosing a game: what is seen when the program is started with no world.

So that it can be opened like any other game, with no command to type.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from fortress_tui.i18n import labels
from fortress_tui.library import Card, LibraryError, cards, fetch_all

#: Programs that open a window to type in, and how each is told what to run.
TERMINALS: tuple[tuple[str, ...], ...] = (
    ("x-terminal-emulator", "-e"),
    ("gnome-terminal", "--"),
    ("ptyxis", "--"),
    ("kgx", "-e"),
    ("konsole", "-e"),
    ("xfce4-terminal", "-x"),
    ("kitty",),
    ("alacritty", "-e"),
    ("foot",),
    ("wezterm", "start", "--"),
    ("xterm", "-e"),
)
#: Set for the program started in a window, so that it does not open another.
IN_WINDOW = "FORTRESS_TUI_WINDOW"
BANNER = "F O R T R E S S"


def in_a_window(arguments: Sequence[str] | None) -> bool:
    """Start the program again in a terminal, if it was opened without one.

    That is what a double click does where no window comes with a program.
    Tell whether it was done: then there is nothing else to do here.
    """
    if (
        arguments is not None  # called by another program, which knows where
        or not sys.platform.startswith("linux")  # the others open one themselves
        or sys.stdout.isatty()
        or os.environ.get(IN_WINDOW)
    ):
        return False
    packed = getattr(sys, "frozen", False)
    own = [sys.executable] if packed else [sys.executable, "-m", "fortress_tui"]
    for terminal, *how in TERMINALS:
        found = shutil.which(terminal)
        if found:
            subprocess.Popen(  # noqa: S603 - a terminal of the system
                [found, *how, *own], env={**os.environ, IN_WINDOW: "1"}
            )
            return True
    return False


class Library(App[Card | None]):
    """The games there are; gives the one chosen, or nothing to leave."""

    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: #0e0e12; color: #d8d8d8; align: center middle; }
    #frame { width: 104; max-width: 100%; height: auto; max-height: 100%; }
    #banner { width: 100%; height: 1; content-align: center middle; text-style: bold; color: #e8c170; }
    #tagline { width: 100%; height: 2; content-align: center top; color: #8a8a98; }
    #shelf { height: auto; max-height: 100%; }
    #games {
        width: 34; height: auto; min-height: 9; max-height: 20; padding: 1 1; background: #15151b;
        border: round #e8c170; border-title-color: #e8c170;
    }
    #games > .option-list--option-highlighted { background: #e8c170; color: #0e0e12; text-style: bold; }
    #about {
        width: 1fr; height: auto; min-height: 9; padding: 1 2; margin-left: 1; background: #15151b;
        border: round #4a4a58; border-title-color: #e8c170; border-subtitle-color: #8a8a98;
    }
    #keys { width: 100%; height: 2; content-align: center bottom; color: #8a8a98; }
    """
    BINDINGS = [
        Binding("q,escape,ctrl+q", "leave", show=False),
        Binding("u", "fetch", show=False),
    ]

    def __init__(
        self, shelf: Path, own: Path | None = None, *, language: str = "en",
        source: str | None = None,
    ) -> None:
        super().__init__()
        self._shelf = shelf
        self._own = own
        self._source = source
        self.words = labels(language)
        self._cards: list[Card] = []

    def compose(self) -> ComposeResult:
        with Vertical(id="frame"):
            yield Static(BANNER, id="banner")
            yield Static(self.words["library_tagline"], id="tagline")
            with Horizontal(id="shelf"):
                yield OptionList(id="games")
                yield Static(id="about")
            yield Static(self.words["library_hint"], id="keys")

    def on_mount(self) -> None:
        self.title = self.words["library"]
        self.query_one("#games").border_title = self.words["library"]
        self._fill()

    def _fill(self) -> None:
        """List the games there are now, those fetched before those that came along."""
        self._cards = cards(self._shelf, self._own)
        games = self.query_one("#games", OptionList)
        games.clear_options()
        games.add_options(Option(Text(card.name), card.folder.name) for card in self._cards)
        if self._cards:
            games.highlighted = 0
        else:
            self._tell("", self.words["library_empty"])
        games.focus()

    def _tell(self, heading: str, text: str) -> None:
        about = self.query_one("#about", Static)
        about.border_title = heading
        about.border_subtitle = ""
        about.update(text)

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        card = self._cards[event.option_index]
        self._tell(card.name, card.description or card.name)
        self.query_one("#about").border_subtitle = card.language.upper()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        card = self._cards[event.option_index]
        # A large world takes a moment: say so before the screen goes still.
        self._tell(card.name, self.words["loading"].format(name=card.name))
        self.call_after_refresh(self.exit, card)

    def action_leave(self) -> None:
        """Leave without playing."""
        self.exit(None)

    def action_fetch(self) -> None:
        """Bring every game there is, replacing those fetched before."""
        self._tell("", self.words["library_fetching"])
        self.call_after_refresh(self._fetch)

    def _fetch(self) -> None:
        try:
            names = fetch_all(self._shelf, *([self._source] if self._source else []))
        except LibraryError as exc:
            self._tell("", str(exc))  # those there were are still there
            return
        self._fill()
        self.notify(self.words["library_fetched"].format(names=", ".join(names)))
