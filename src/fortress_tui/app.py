"""The terminal application: thin widgets over game, scene, sound and words."""

from __future__ import annotations

import argparse
import os
import sys
from bisect import bisect_right
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import replace
from importlib import metadata
from pathlib import Path
from time import monotonic
from typing import Any

from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import (
    Horizontal,
    ScrollableContainer,
    Vertical,
    VerticalScroll,
)
from textual.geometry import Region
from textual.screen import ModalScreen
from textual.strip import Strip
from textual.suggester import Suggester
from textual.theme import Theme
from textual.widget import Widget
from textual.widgets import Footer, Input, OptionList, Static
from textual.widgets.option_list import Option

from fortress_engine.events.event_types import (
    EPISODE_STARTED,
    GAME_LOADED,
    GAME_SAVED,
    EngineEvent,
)

from fortress_tui.atlas import Atlas, draw
from fortress_tui.game import Game, GameError, Line, Saved, Turn
from fortress_tui.i18n import labels, own_language
from fortress_tui.launcher import Library, in_a_window
from fortress_tui.library import LibraryError, bundled, find
from fortress_tui.notes import keep, notes_of, recall
from fortress_tui.pictures import WAYS, Backdrop, Way, way_to_draw, readable
from fortress_tui.reading import pages, same_place, torn
from fortress_tui.scene import Exit, Scene, Told, look, parts, same
from fortress_tui.skin import Page, Skin, SkinError, load_skin
from fortress_tui.sound import Speaker, cues_for, find_player
from fortress_tui.words import History, complete, names_in, openings

#: Texts kept on screen; older ones are dropped so that long games stay quick.
KEPT_TEXTS = 400
KEPT_EVENTS = 40
#: The edges of the paper: 0 across or a seed down, whole and torn characters.
EDGES = {
    "#top": (0, "▄", "▄▟▙▗▖"),
    "#bottom": (0, "▀", "▀▜▛▝▘"),
    "#left": (1, "█", "▐▐▟▜"),
    "#right": (2, "█", "▌▌▙▛"),
}
#: Narrower than this, the panels would not leave 78 columns to the text.
ROOMY = 112
#: Columns of a page to read, seconds between strokes, and letters in each.
PAPER = 80
TYPING_PACE = 1 / 30
#: Seconds each frame of a picture is seen.
PICTURE_PACE = 0.16
#: Seconds between the steps of a picture that melts into another.
MELTING_PACE = 0.08
TYPED_AT_ONCE = 4
#: Strokes that a turn, or a page, takes to be typed at most: a long text goes
#: faster, so that nobody waits for it nor the terminal is written over and over.
STROKES = 36
#: The same over a picture made of sixels, which a terminal draws again each time.
SIXEL_STROKES = 12
#: The most columns a text takes: longer lines are hard to follow.
MEASURE = 96
#: What can be done with a key, the name of each and whether the foot tells it.
KEYS = (
    ("f1", "help", "key_help", True),
    ("escape", "menu", "key_menu", True),
    ("ctrl+s", "save", "key_save", True),
    ("ctrl+l", "load", "key_load", True),
    ("f6", "map", "map", True),
    ("ctrl+q", "quit", "key_quit", True),
    ("ctrl+n", "new_game", "key_new", False),
    ("f7", "mode", "key_mode", False),
    ("f8", "pictures", "key_pictures", False),
    ("f5", "sound", "key_sound", False),
    ("f4", "theme", "key_theme", False),
    ("f2", "panels", "key_panels", False),
    ("f3", "debug", "key_debug", False),
)
#: What the menu stays open after, to tell how it was left.
SWITCHES = ("mode", "pictures", "sound", "theme", "panels")
#: The theme of the game, enriched and original.
OWN_THEMES = ("game", "game-original")
THEMES = ("textual-dark", "textual-light")


class Words(Suggester):
    """Offers how to finish what is being typed."""

    def __init__(self, finish: Callable[[str], str | None]) -> None:
        super().__init__(use_cache=False, case_sensitive=True)
        self._finish = finish

    async def get_suggestion(self, value: str) -> str | None:
        """Return the whole command suggested, as Textual expects it."""
        return self._finish(value)


class CommandInput(Input):
    """Where commands are typed; the arrows walk through earlier ones."""

    BINDINGS = [
        Binding("up", "back", show=False),
        Binding("down", "forward", show=False),
        Binding("tab", "finish", show=False),
        Binding("pageup", "app.read(-1)", show=False),
        Binding("pagedown", "app.read(1)", show=False),
    ]

    def __init__(self, history: History, suggester: Suggester) -> None:
        super().__init__(id="command", suggester=suggester)
        self._history = history

    def action_back(self) -> None:
        """Show the command before."""
        self._show(self._history.back(self.value))

    def action_forward(self) -> None:
        """Show the command after."""
        self._show(self._history.forward(self.value))

    def action_finish(self) -> None:
        """Accept what is suggested."""
        self.action_cursor_right()

    def _show(self, command: str) -> None:
        self.value = command
        self.cursor_position = len(command)


class Title(ModalScreen[None]):
    """The pages before an episode; any key goes on."""

    def __init__(self, pages: Sequence[Page], speaker: Speaker, hint: str) -> None:
        super().__init__()
        self._pages = list(pages)
        self._speaker = speaker
        self._hint = hint
        self._page = -1

    def compose(self) -> ComposeResult:
        yield Static(id="page")
        yield Static(self._hint, id="hint")

    def on_mount(self) -> None:
        self._turn(0)

    def on_key(self, event: events.Key) -> None:
        event.stop()
        self._speaker.hush()
        self._turn(self._page + 1)

    def on_click(self) -> None:
        self._speaker.hush()
        self._turn(self._page + 1)

    def _turn(self, number: int) -> None:
        """Show page *number*, unless it was turned already."""
        if number != self._page + 1 or number > len(self._pages):
            return
        self._page = number
        if number == len(self._pages):
            self.dismiss()
        else:
            page = self._pages[number]
            self.query_one("#page", Static).update(
                Text(page.text, style=Style.parse(page.style), justify="center")
            )
            self._speaker.play([page.play] if page.play else [])
            self.set_timer(page.seconds, lambda: self._turn(number + 1))


class Story(VerticalScroll):
    """The texts told, over the picture of the place."""

    def __init__(self, backdrop: Backdrop) -> None:
        super().__init__(id="story", can_focus=False)
        self._backdrop = backdrop

    def on_resize(self) -> None:
        self.app._keep_measure()  # the texts keep their lines short in any width

    def render_lines(self, crop: Region) -> list[Strip]:
        lines = super().render_lines(crop)
        # The texts, one after another and as wide as this, cover all but the end.
        told = self.children[-1].region.bottom if self.children else 0
        bare = max(0, min(told - self.region.y - crop.y, len(lines)))
        # The bar is drawn on its own over the last column.
        wide = self.scrollable_content_region.width - crop.x
        rest = Region(crop.x, crop.y + bare, crop.width, crop.height - bare)
        drawn = self.illustrate(self, rest, [line.crop(0, wide) for line in lines[bare:]])
        return lines[:bare] + [
            Strip.join((line, whole.crop(wide)))
            for line, whole in zip(drawn, lines[bare:])
        ]

    def illustrate(self, widget: Widget, crop: Region, lines: list[Strip]) -> list[Strip]:
        """Put the picture behind the *lines* of a *widget* in this window."""
        window = self.scrollable_content_region
        self._backdrop.fit(window.size, self.background_colors[1].rgb)
        # Nothing may be over a row of sixels: neither a screen nor a notice.
        alone = (
            self._backdrop.way == "sixel"
            and self.screen.is_active
            and not self.screen.query("Toast")
        )
        if not self.screen.is_active:
            self._backdrop.begin_again()
        start = widget.region.offset + crop.offset - window.offset
        return [
            self._backdrop.behind(line, start + (0, number), window.offset, alone)
            for number, line in enumerate(lines)
        ]


class Paragraph(Static):
    """A text of the story that knows what it says, to be dressed again."""

    def __init__(
        self, line: Line, around: Scene, place: str | None, ways: Sequence[Exit]
    ) -> None:
        super().__init__(classes=f"line {line.kind}")
        self.line = line
        #: Those the player may know to be ways: another is just one more thing.
        self.ways = [way.name for way in ways]
        self.names = [*around.things, *around.carried, *(way.name for way in around.exits)]
        self.place = place
        #: The rows that the next painting is about, if not all.
        self._rows: tuple[int, int] | None = None
        #: For a width, the letter each row starts with.
        self._starts: tuple[int, list[int]] = (0, [])

    def type_to(self, text: Text, first: int, last: int) -> None:
        """Show *text*, which is new only between those two letters.

        Only their rows are painted again, and one more on each side in case
        the terminal breaks the lines a little differently: writing the whole
        text for a few letters is what makes typing slow.
        """
        wide = max(1, self.content_region.width)
        if self._starts[0] != wide:
            plain, at, starts = text.plain, 0, []
            for line in text.wrap(self.app.console, wide):
                at = max(at, plain.find(line.plain, at))
                starts.append(at)
                at += len(line.plain)
            self._starts = (wide, starts)
        starts = self._starts[1]
        self._rows = (max(0, bisect_right(starts, first) - 2), bisect_right(starts, last))
        self.update(text, layout=False)

    def refresh(self, *regions: Region, **how: Any) -> Paragraph:
        if self._rows is not None and not regions:
            top, bottom = self._rows
            # Whole rows: the picture behind is drawn row by row.
            regions = (
                Region(-self.content_offset.x, top, self.outer_size.width, bottom - top + 1),
            )
        self._rows = None
        return super().refresh(*regions, **how)

    def render_lines(self, crop: Region) -> list[Strip]:
        lines = super().render_lines(crop)
        story = self.parent
        if not isinstance(story, Story):
            return lines
        lines = story.illustrate(self, crop, lines)
        # Letters over a picture are legible already; paper has its own colours.
        bare = self.app.backdrop.path is None and self.app.skin.extras
        return [readable(line) for line in lines] if bare else lines

    def dress(self, skin: Skin) -> Text:
        """Return the text as *skin* shows it."""

        def style(part: str) -> Style:
            return Style.parse(skin.style_of(part) if skin.extras else "")

        text = Text(style=Style.parse(skin.style_of(self.line.kind)))
        said = self.line.text.strip("\n")
        if self.line.kind == "command":
            return text.append(f"{skin.prompt} {said}")
        before = None
        apart = False
        for part, line in parts(said, self.names):
            if before is not None:
                text.append("\n")
                # A list, and what follows it, stand apart.
                if apart or skin.spaced and line and (before, part) not in (
                    ("text", "text"), ("list", "item"), ("item", "item")
                ):
                    text.append("\n")
                apart = False
            if part == "item":
                name = line.partition(" (")[0]
                way = any(same(name, one) for one in self.ways)
                text.append(skin.item)
                text.append(line, style("way" if way else "thing"))
            elif part == "list":
                text.append(line, style("list"))
            elif before is None and self.place and self.place in line:
                start, name, end = line.partition(self.place)
                text.append(start)
                text.append(name, Style.parse(skin.style_of("heading"))
                            if name == line else style("place"))
                text.append(end)
                apart = skin.spaced and bool(end)
            else:
                text.append(line)
            before = part
        return text


class Reader(ModalScreen[None]):
    """A long text typed page by page, on a screen of its own.

    A key finishes the page being typed, or turns it; Escape goes to the game.
    """

    def __init__(
        self, heading: str, text: str, hint: str, typed: bool = True
    ) -> None:
        super().__init__()
        self._heading = heading
        self._text = text
        self._hint = hint
        self._pages: list[str] = []
        self._page = 0
        self._start = 0 if typed else len(text)
        self._typed = self._start

    def compose(self) -> ComposeResult:
        yield Static(self._heading, id="heading")
        yield Static(id="text")
        yield Static(self._hint, id="reading")

    def on_mount(self) -> None:
        self.set_interval(TYPING_PACE, self._type)

    def on_resize(self, event: events.Resize) -> None:
        # Besides the text there are the heading, a blank line and the keys.
        found = pages(
            self._text,
            max(1, min(event.size.width, PAPER) - 1),
            max(1, event.size.height - 3),
        )
        if found == self._pages:
            return  # told again of the same size: go on typing
        self._page = same_place(self._pages, self._page, found)
        self._pages = found
        if self._typed:
            self._typed = len(found[self._page])
        self._show()

    def on_key(self, event: events.Key) -> None:
        event.stop()
        if event.key == "escape":
            self.dismiss()
        else:
            self._go_on()

    def on_click(self) -> None:
        self._go_on()

    def _type(self) -> None:
        """Type a little more, once nothing covers this screen."""
        page = self._pages[self._page]
        if self.app.screen is self and self._typed < len(page):
            # A full page takes what a turn does, and no more.
            self._typed += self.app.letters_at_once(len(page))
            self._show()

    def _go_on(self) -> None:
        if self._typed < len(self._pages[self._page]):
            self._typed = len(self._pages[self._page])
        elif self._page + 1 < len(self._pages):
            self._page += 1
            self._typed = self._start
        else:
            self.dismiss()
            return
        self._show()

    def _show(self) -> None:
        typed = self._pages[self._page][:self._typed]
        self.query_one("#text", Static).update(Text(typed))


class Help(ModalScreen[None]):
    """What can be typed and pressed, floating over the game; any key closes it."""

    def __init__(self, heading: str, text: Text, hint: str) -> None:
        super().__init__()
        self._heading = heading
        self._text = text
        self._hint = hint

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="floating", can_focus=False) as window:
            window.border_title = self._heading
            window.border_subtitle = self._hint
            yield Static(self._text)

    def on_key(self, event: events.Key) -> None:
        event.stop()
        window = self.query_one("#floating", VerticalScroll)
        if event.key in ("up", "down", "pageup", "pagedown") and window.max_scroll_y:
            far = window.size.height if event.key.startswith("page") else 1
            back = event.key in ("up", "pageup")
            window.scroll_relative(y=-far if back else far, animate=False)
        else:
            self.dismiss()

    def on_click(self) -> None:
        self.dismiss()


class Saves(ModalScreen[str | None]):
    """The games kept, to go on with one; gives its slot, or nothing to start."""

    BINDINGS = [Binding("escape", "start", show=False)]

    def __init__(self, saved: list[Saved], words: dict[str, str]) -> None:
        super().__init__()
        self._saved = saved
        self._words = words

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="floating", can_focus=False) as window:
            window.border_title = self._words["saves"]
            window.border_subtitle = self._words["choosing"]
            yield OptionList(
                *(
                    Option(Text(self._told(save)), save.slot, disabled=not save.loadable)
                    for save in self._saved
                ),
                Option(Text(self._words["start"])),
            )

    def _told(self, save: Saved) -> str:
        said = self._words["saved"].format(
            episode=save.episode, turn=save.turn, slot=save.slot,
            when=save.when.strftime("%Y-%m-%d %H:%M"),
        )
        return said if save.loadable else self._words["outdated"].format(saved=said)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(event.option_id)

    def action_start(self) -> None:
        """Leave the games kept where they are."""
        self.dismiss(None)


class Menu(ModalScreen[str | None]):
    """Everything that can be done besides playing; gives the action chosen."""

    BINDINGS = [Binding("escape", "play", show=False)]

    def __init__(
        self, heading: str, hint: str, choices: Sequence[tuple[str, str, str]], at: str = ""
    ) -> None:
        super().__init__()
        self._heading = heading
        self._hint = hint
        self._choices = choices
        self._at = at

    def on_mount(self) -> None:
        actions = [action for action, _, _ in self._choices]
        self.query_one(OptionList).highlighted = actions.index(self._at)

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="floating", can_focus=False) as window:
            window.border_title = self._heading
            window.border_subtitle = self._hint
            yield OptionList(*(
                Option(Text.assemble((f"{key:>7}  ", "dim"), label), action)
                for action, key, label in self._choices
            ))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.dismiss(event.option_id)

    def action_play(self) -> None:
        """Go back to the game."""
        self.dismiss(None)


class Map(ModalScreen[None]):
    """The places known so far, to walk over with the arrows."""

    BINDINGS = [
        Binding("escape,f6,enter,space", "dismiss", show=False),
        Binding("left", "move(-8, 0)", show=False),
        Binding("right", "move(8, 0)", show=False),
        Binding("up", "move(0, -3)", show=False),
        Binding("down", "move(0, 3)", show=False),
        Binding("pageup", "move(0, -15)", show=False),
        Binding("pagedown", "move(0, 15)", show=False),
    ]

    def __init__(self, atlas: Atlas, heading: str, hint: str, style: str) -> None:
        super().__init__()
        self._atlas = atlas
        self._heading = heading
        self._hint = hint
        self._style = style

    def compose(self) -> ComposeResult:
        atlas = self._atlas
        text = Text(no_wrap=True)
        for number, line in enumerate(atlas.lines):
            start = len(text)
            text.append(line + "\n")
            if atlas.y <= number < atlas.y + atlas.height:
                text.stylize(self._style, start + atlas.x, start + atlas.x + atlas.width)
        yield Static(self._heading, id="heading")
        with ScrollableContainer(id="atlas", can_focus=False):
            yield Static(text)
        yield Static(self._hint, id="reading")

    def on_mount(self) -> None:
        self.call_after_refresh(self._center)

    def _center(self) -> None:
        """Put where the player is in the middle."""
        window = self.query_one("#atlas", ScrollableContainer)
        window.scroll_to(
            self._atlas.x + (self._atlas.width - window.size.width) // 2,
            self._atlas.y + (self._atlas.height - window.size.height) // 2,
            animate=False,
        )

    def action_move(self, x: int, y: int) -> None:
        """Move over the map."""
        self.query_one("#atlas", ScrollableContainer).scroll_relative(
            x, y, animate=False
        )


class FortressApp(App[str | None]):
    """Any world of fortress-engine, played in a terminal."""

    CSS_PATH = "app.tcss"
    ENABLE_COMMAND_PALETTE = False

    def __init__(
        self,
        start: Callable[[], Game],
        skin: Skin,
        *,
        player: list[str] | None = None,
        titles: bool = True,
        game: Game | None = None,
        notes: Path | None = None,
        original: bool = False,
        pictures: Way = "blocks",
        library: bool = False,
    ) -> None:
        self._start = start
        #: Whether there are other games to go back to.
        self._library = library
        self.game = game or start()
        self._skins = (skin, skin.as_original())
        self.skin = self._skins[original]
        self.words = labels(self.game.language, skin.labels)
        super().__init__()
        self.title = self.game.name
        self.speaker = Speaker(skin, player)
        self.scene: Scene | None = None
        self._told = Told()
        self._notes = notes
        self.backdrop = Backdrop(pictures)
        #: When the picture was last given the chance to melt.
        self._melted = monotonic()
        self._way_told = pictures in ("sixel", "tgp")  # nothing to warn about
        self._pictured = True
        self._titles = titles
        self._credits = self.game.credits  # told once
        self._offered = False  # the games kept, once too
        self._history = History()
        self._openings = openings(self.game.vocabulary)
        self._recent: deque[EngineEvent] = deque(maxlen=KEPT_EVENTS)
        self._untyped: deque[tuple[Paragraph, Text]] = deque()
        self._letters = 0  # already typed of the first of them
        self._strokes = TYPED_AT_ONCE  # letters typed at once in this turn
        # Shown at the foot, so they speak the language of the world.
        for key, action, label, told in KEYS:
            self._bindings.key_to_bindings.pop(key, None)  # Textual has its own
            self.bind(key, action, description=self.words[label], show=told)

    # -- What there is ------------------------------------------------------

    def compose(self) -> ComposeResult:
        rich = self._skins[0]
        side = Vertical(
            *(Static(id=f"panel-{name}", classes="panel") for name in rich.panels),
            id="side",
        )
        middle = [Story(self.backdrop), side]
        yield Static(id="top")
        yield Static(id="bar")
        yield Horizontal(
            Static(id="left"),
            *(middle if rich.side == "right" else middle[::-1]),
            Static(id="right"),
            id="middle",
        )
        yield Static(id="debug")
        yield Horizontal(
            Static(id="prompt"),
            CommandInput(self._history, Words(self._finish)),
            id="order",
        )
        yield Static(id="bottom")
        yield Footer()

    def on_mount(self) -> None:
        for own, skin in zip(OWN_THEMES, self._skins):
            colors = skin.colors
            self.register_theme(Theme(
                name=own,
                primary=colors.primary,
                accent=colors.accent,
                foreground=colors.foreground,
                background=colors.background,
                surface=colors.background,
                panel=colors.panel,
                dark=colors.dark,
            ))
        self._dress()
        for name in self._skins[0].panels:
            self.query_one(f"#panel-{name}").border_title = self.words[name]
        self.query_one("#debug").display = False
        # Each blink would make a terminal draw its sixels again.
        self.query_one(CommandInput).cursor_blink = self.backdrop.way != "sixel"
        if self._skins[0].typed or self._skins[1].typed:
            self.set_interval(TYPING_PACE, self._type)
        self.set_interval(PICTURE_PACE, self._move_picture)
        self.set_interval(MELTING_PACE, self._melt_picture)
        self._begin()

    def on_resize(self, event: events.Resize) -> None:
        """Make room for the text in a narrow terminal."""
        self.backdrop.begin_again()
        self._make_room(event.size.width)

    def _make_room(self, width: int) -> None:
        self.query_one("#side").display = bool(self.skin.panels) and width >= ROOMY
        self._keep_measure()

    def _margin(self) -> int:
        """Return the columns left blank after a text, so its lines are not too long."""
        wide = self.query_one(Story).scrollable_content_region.width
        return max(2, wide - MEASURE - 1) if self.skin.extras else 0

    def _keep_measure(self) -> None:
        """Give every text the margin the window asks for now."""
        margin = self._margin()
        for line in self.query(Paragraph):
            line.styles.padding = (0, margin, 1, 1)

    def _show_picture(self) -> None:
        """Put the place behind the story."""
        path = self.scene.picture if self.scene is not None and self._pictured else None
        if path is not None and not self._way_told:
            self._way_told = True
            self.notify(self.words[f"pictures_{self.backdrop.way}"], timeout=10)
        self.backdrop.show(None if self.backdrop.way == "none" else path)
        self.query_one(Story).refresh()

    def _move_picture(self) -> None:
        """Go to the next frame of the picture, if it is in sight."""
        if len(self.screen_stack) == 1 and self.backdrop.turn():
            self.query_one(Story).refresh()

    def letters_at_once(self, letters: int) -> int:
        """Return how many of so many *letters* to type each time."""
        strokes = SIXEL_STROKES if self.backdrop.way == "sixel" and self._pictured else STROKES
        return max(TYPED_AT_ONCE, -(-letters // strokes))

    def _melt_picture(self) -> None:
        """Let more of the picture of a new place through, if it is in sight."""
        now = monotonic()
        late = now - self._melted > 2 * MELTING_PACE
        self._melted = now
        if len(self.screen_stack) == 1 and self.backdrop.melt(late):
            self.query_one(Story).refresh()

    @property
    def _own_theme(self) -> str:
        return OWN_THEMES[self._skins.index(self.skin)]

    def _dress(self) -> None:
        """Put on the skin of the mode in use."""
        skin = self.skin
        self.theme = self._own_theme
        self.screen_stack[0].set_class(not skin.extras, "plain")
        self.query_one("#bar").display = skin.bar
        self.query_one(Footer).display = skin.extras
        self.query_one("#prompt", Static).update(Text(skin.prompt))
        for name, (length, whole, bitten) in EDGES.items():
            edge = self.query_one(name, Static)
            edge.display = skin.paper
            cut = torn(500, whole, bitten, seed=length)
            edge.update(Text("\n".join(cut) if length else cut, no_wrap=True))
        for part in ("#top", "#bar", "#middle", "#order", "#bottom"):
            self.query_one(part).styles.max_width = skin.columns or None
        self._make_room(self.size.width)

    def _begin(self) -> None:
        """Show a game that has just started."""
        command = self.query_one(CommandInput)
        command.disabled = False
        self._ask()
        command.focus()
        opening = self.game.opening
        self._tell(opening)
        if self._credits:
            self.push_screen(
                Reader(self.words["credits"], self._credits, self.words["reading"], typed=False),
                lambda _: self._offer(),
            )
            self._credits = ""
        else:
            self._offer()

    def _offer(self) -> None:
        """Let a game kept go on, when the program starts and there is any."""
        saved = [] if self._offered else self.game.saved
        self._offered = True
        if saved:
            self.push_screen(Saves(saved, self.words), self._start_or_go_on)
        else:
            self._present(self.game.opening)

    def _start_or_go_on(self, slot: str | None) -> None:
        if slot is None:
            self._present(self.game.opening)
            return
        turn = self.game.load(slot)
        loaded = any(event.type == GAME_LOADED for event in turn.events)
        if loaded:  # the beginning is not part of it
            self._type_all()
            self._told = Told()
            self.query_one("#story").remove_children()
        self._follow(turn)
        if not loaded:
            self._present(self.game.opening)

    def _ask(self) -> None:
        self.query_one(CommandInput).placeholder = (
            (self.game.question or self.words["question"]) if self.skin.extras else ""
        )

    def push_screen(self, *args: Any, **options: Any) -> Any:
        """Go to another screen, which is drawn over the picture."""
        self.backdrop.begin_again()
        return super().push_screen(*args, **options)

    # -- What happens -------------------------------------------------------

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Play the command typed."""
        command = event.value.strip()
        event.input.clear()
        self._type_all()
        if not command:
            return
        self._history.add(command)
        asked = self._write(Line("command", command))
        self._told.hear(self.game, [command])  # also where it is typed
        self._follow(self.game.play(command), command, asked)

    def _follow(self, turn: Turn, command: str = "", asked: Static | None = None) -> None:
        """Show everything that came of a turn, and leave in sight what was *asked*."""
        self._note(turn)
        self._recent.extend(turn.events)
        self._tell(turn, command)
        self.speaker.play(cues_for(self.skin, turn.events))
        if any(e.type == EPISODE_STARTED for e in turn.events):
            self._present(turn)
        if self.game.is_over:
            self._write(Line("system_message", self.words["over"]), self.skin.typed)
        self.query_one(CommandInput).disabled = self.game.is_over
        self._read_from(asked or self.query(Paragraph).last())

    def _note(self, turn: Turn) -> None:
        """Keep or recall what has been read, along with a saved game."""
        for event in turn.events if self._notes is not None else ():
            if event.type == GAME_SAVED:
                keep(self._notes, str(event.payload["save_slot"]), self._told)
            elif event.type == GAME_LOADED:
                recall(self._notes, str(event.payload["save_slot"]), self._told)

    def _tell(self, turn: Turn, command: str = "") -> None:
        self._told.hear(self.game, [command, *(line.text for line in turn.lines)])
        before = self.scene
        self._look()
        around = look(self.game, self.skin.model_copy(update={"exits": "all"}))
        for line in turn.lines:
            if self.skin.introduction and line.kind == EPISODE_STARTED:
                line = Line(line.kind, line.text.strip().rpartition("\n\n")[2])
            self._write(line, self.skin.typed, around)
        self._arrive(before)
        self._show_scene()

    def _arrive(self, before: Scene | None) -> None:
        """Leave the last place behind at once, though the text is still typed.

        What there is here waits for the story to tell it.
        """
        scene = self.scene
        assert scene is not None  # it has just been looked at
        if self._untyped and before is not None and before.place != scene.place:
            self._refresh_panels(replace(scene, things=(), exits=()))

    def _look(self) -> None:
        self.scene = look(
            self.game, self.skin, told=self._told if self.skin.reveal == "told" else None
        )
        self._show_picture()

    def _show_scene(self) -> None:
        if not self._untyped and self.scene is not None:  # else, once it is typed
            self._refresh_panels(self.scene)

    def _write(
        self, line: Line, typed: bool = False, around: Scene | None = None
    ) -> Paragraph:
        """Add a text to the story, at once or to be *typed*."""
        story = self.query_one("#story", VerticalScroll)
        assert self.scene is not None  # nothing is told before there is a scene
        shown = Paragraph(
            line, around or self.scene, self.scene.place, look(self.game, self.skin).exits
        )
        text = shown.dress(self.skin)
        shown.update(self._hide(text, 0) if typed else text)
        shown.styles.padding = (0, self._margin(), 1, 1)
        if typed:
            self._untyped.append((shown, text))
            # However long, what a turn tells is typed in about a second.
            left = sum(len(text) for _, text in self._untyped) - self._letters
            self._strokes = self.letters_at_once(left)
        story.mount(shown)
        for old in list(story.children)[:-KEPT_TEXTS]:
            old.remove()
        return shown

    def _hide(self, text: Text, letters: int) -> Text:
        """Leave in sight only the first *letters*.

        The rest keeps its place, so no word jumps and nothing has to scroll.
        """
        ground = self.theme_variables["background"]
        text = text.copy()
        text.stylize(Style(
            color=ground, bgcolor=ground, reverse=False, underline=False, strike=False
        ), letters)
        return text

    def _type(self) -> None:
        """Type a little more of the story, once nothing covers it."""
        if not self._untyped or len(self.screen_stack) > 1:
            return
        # What is hidden takes its place already: nothing has to be laid out again.
        shown, text = self._untyped[0]
        before = self._letters
        self._letters += self._strokes
        if self._letters < len(text):
            shown.type_to(self._hide(text, self._letters), before, self._letters)
        else:
            shown.update(text, layout=False)
            self._untyped.popleft()
            self._letters = 0
            self._show_scene()

    def _type_all(self) -> None:
        """Show at once whatever was still to be typed."""
        for shown, text in self._untyped:
            shown.update(text, layout=False)
        self._untyped.clear()
        self._letters = 0
        self._show_scene()

    def _read_from(self, line: Static) -> None:
        """Leave the end in sight, or *line* on top if what follows is longer."""
        story = self.query_one("#story", VerticalScroll)
        self.call_after_refresh(
            story.scroll_to_widget, line, animate=False, top=True, force=True
        )

    def _present(self, turn: Turn) -> None:
        """Show what goes before an episode: its title, then its introduction."""
        told = [line.text for line in turn.lines if line.kind == EPISODE_STARTED]
        # What is on top is seen first.
        if self.skin.introduction and told:
            self.push_screen(Reader(
                self.words["introduction"], "\n\n".join(told), self.words["reading"],
                typed=self.skin.extras,
            ))
        titles = self.skin.titles.get(self.game.episode_id, [])
        if self._titles and titles:
            self.push_screen(Title(titles, self.speaker, self.words["any_key"]))

    def _finish(self, typed: str) -> str | None:
        assert self.scene is not None  # nobody types before the game begins
        return complete(
            typed, self._openings, names_in(self.scene, self.skin.panels)
        )

    # -- Panels -------------------------------------------------------------

    def _refresh_panels(self, scene: Scene) -> None:
        words = self.words
        counters = scene.counters or ((words["turn"], str(scene.turn)),)
        self.query_one("#bar", Static).update(Text.assemble(
            (f" {self.game.name}", "bold"),
            "   ",
            "   ".join(f"{label}: {value}" for label, value in counters),
        ))
        # With nothing told there may well be something: it is not denied.
        every = self.skin.reveal == "all"
        texts = {
            "place": _capital(words["dark"] if scene.place is None else scene.place),
            "things": "\n".join(scene.things)
            or words["nothing" if every else "unseen"],
            "carried": "\n".join(scene.carried) or words["nothing"],
            "exits": "\n".join(
                f"{way.name} → {way.leads_to or words['unknown']}"
                for way in scene.exits
            ) or (words["nothing"] if every else ""),
            "map": "\n".join(scene.map),
        }
        for name in self.skin.panels:
            panel = self.query_one(f"#panel-{name}", Static)
            panel.update(Text(texts[name], no_wrap=name == "map"))
            panel.display = bool(texts[name])
        self._refresh_debug()

    def _refresh_debug(self) -> None:
        state = self.game.session.state
        flags = ", ".join(
            f"{name}={value}" for name, value in sorted(state.flag_book.items())
            if value is not False
        )
        self.query_one("#debug", Static).update(Text(
            f"{state.current_episode_id} · {state.turn_number} · {flags}\n"
            + "\n".join(
                f"{event.type} {event.payload}" for event in reversed(self._recent)
            )
        ))

    # -- Keys ---------------------------------------------------------------

    def action_read(self, way: int) -> None:
        """Go back or forward in the story, a page at a time."""
        story = self.query_one("#story", VerticalScroll)
        if way < 0:
            story.scroll_page_up(animate=False)
        else:
            story.scroll_page_down(animate=False)

    def action_help(self) -> None:
        """Tell the words of the world; no turn goes by."""
        if len(self.screen_stack) > 1:
            return  # something goes before the game
        said = self.words["help"].replace("{words}", ", ".join(self._openings))
        if not self.skin.extras:
            self._type_all()
            self._read_from(self._write(Line("system_message", said)))
            return
        text = Text(said + "\n")
        for key, label in self._keys():
            text.append(f"\n{key:>7}  ", f"bold {self.skin.colors.accent}")
            text.append(label)
        self.push_screen(Help(self.words["key_help"], text, self.words["closing"]))

    def _mapped(self) -> bool:
        """Tell whether this game, as it is shown now, draws the places known."""
        return self.skin.extras and self.skin.map

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        """Leave out of the foot the key of a map that is not drawn."""
        return action != "map" or self._mapped()

    def _keys(self) -> list[tuple[str, str]]:
        """Return each key as it is shown, and what it is for."""
        return [
            (self.get_key_display(self._bindings.key_to_bindings[key][0]), self.words[label])
            for key, action, label, _ in KEYS
            if action not in ("debug", "menu")  # the engine's own, and where this is told
            and (action != "map" or self._mapped())
        ]

    def _as_it_is(self, action: str, label: str) -> str:
        """Return what the menu calls an action: how it is now, if it has ways."""
        if action == "mode":
            return self.words["menu_rich" if self.skin.extras else "menu_original"]
        if action == "sound" and self.speaker.can_play:
            return self.words["sound_off" if self.speaker.muted else "sound_on"]
        if action == "pictures" and self.backdrop.way != "none":
            return self.words[
                "pictures_off" if not self._pictured
                else "pictures_moving" if self.backdrop.moving else "pictures_still"
            ]
        return self.words[label]

    def action_menu(self, at: str = "") -> None:
        """Offer everything that can be done besides playing, with *at* chosen."""
        if len(self.screen_stack) > 1:
            return  # something goes before the game
        keys = {
            action: self.get_key_display(self._bindings.key_to_bindings[key][0])
            for key, action, _, _ in KEYS
        }
        choices = [("", "esc", self.words["menu_continue"])]
        choices += [
            (action, keys[action], self._as_it_is(action, label))
            for _, action, label, _ in KEYS
            if action not in ("debug", "menu", "quit")
            and (action != "map" or self._mapped())
        ]
        if self._library:
            choices.append(("library", "", self.words["menu_library"]))
        choices.append(("quit", keys["quit"], self.words["key_quit"]))
        self.push_screen(
            Menu(self.words["key_menu"], self.words["menu_hint"], choices, at), self._chosen
        )

    async def _chosen(self, action: str | None) -> None:
        if action:
            await self.run_action(action)
        if action in SWITCHES:
            self.action_menu(action)  # it stays, and tells how things are now

    def action_library(self) -> None:
        """Leave this game to choose another."""
        self.exit("library")

    def action_panels(self) -> None:
        """Show or hide the side."""
        side = self.query_one("#side")
        side.display = not side.display and bool(self.skin.panels)

    def action_pictures(self) -> None:
        """Go from still pictures to moving ones, to none, and back."""
        picture = self.backdrop
        if picture.way == "none":
            self.notify(self.words["pictures_none"])
            return
        if self._pictured and picture.can_move and not picture.moving:
            picture.moving = True
        else:
            self._pictured = not self._pictured
            picture.moving = False
        self._show_picture()
        self.notify(self.words[
            "pictures_off" if not self._pictured
            else "pictures_moving" if picture.moving else "pictures_still"
        ])

    def action_map(self) -> None:
        """Show the places known so far."""
        if len(self.screen_stack) > 1 or not self._mapped():
            return  # something goes before the game, or it is not drawn
        self._type_all()  # the map does not get ahead of the story
        self.push_screen(Map(
            draw(self.game, self.skin, self._told),
            self.words["map"],
            self.words["moving"],
            f"bold {self.skin.colors.accent}",
        ))

    def action_debug(self) -> None:
        """Show or hide what the engine says to the interface."""
        debug = self.query_one("#debug")
        debug.display = not debug.display

    def action_theme(self) -> None:
        """Go to the next theme: that of the game, a dark and a light one."""
        self._type_all()  # what is hidden has the colour of the old one
        themes = (self._own_theme, *THEMES)
        self.theme = themes[(themes.index(self.theme) + 1) % len(themes)]

    def action_mode(self) -> None:
        """Go from the enriched mode to the original one, or back."""
        if len(self.screen_stack) > 1:
            return  # something goes before the game
        self._type_all()
        self.skin = self._skins[1 - self._skins.index(self.skin)]
        self._dress()
        for line in self.query(Paragraph):
            line.update(line.dress(self.skin))
        self._look()
        self._show_scene()
        self._ask()
        self.notify(self.words["mode_rich" if self.skin.extras else "mode_original"])

    def action_sound(self) -> None:
        """Mute, or stop being muted."""
        if not self.speaker.can_play:
            self.notify(self.words["sound_none"])
            return
        self.speaker.muted = not self.speaker.muted
        self.speaker.hush()
        self.notify(self.words["sound_off" if self.speaker.muted else "sound_on"])

    def action_save(self) -> None:
        """Keep the game."""
        if len(self.screen_stack) > 1 or self.game.is_over:
            return  # there is nothing to keep
        self._type_all()
        self._follow(self.game.save())

    def action_load(self) -> None:
        """Go on with the game kept."""
        if len(self.screen_stack) > 1:
            return  # something goes before the game
        self._type_all()
        self._follow(self.game.load())
        self.query_one(CommandInput).focus()

    def action_new_game(self) -> None:
        """Start again from the beginning."""
        if len(self.screen_stack) > 1:
            return  # something goes before the game
        self.speaker.hush()
        self.game = self._start()
        self._recent.clear()
        self._type_all()
        self._told = Told()
        self.query_one("#story").remove_children()
        self._begin()

    def on_unmount(self) -> None:
        self.backdrop.forget()
        self.speaker.close()


def _capital(name: str) -> str:
    return name[:1].upper() + name[1:]


def _own_folder() -> Path:
    """Return where this program keeps what is its own, as each system does."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "fortress-tui"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "fortress-tui"
    return Path.home() / ".local" / "share" / "fortress-tui"


def saves_of(world_id: str) -> Path:
    """Return where the games of a world are saved."""
    return _own_folder() / f"{world_id}.db"


def main(arguments: Sequence[str] | None = None) -> None:
    """Play the world given in the command line, or let one be chosen."""
    parser = argparse.ArgumentParser(
        prog="fortress-tui", description="Play a world of fortress-engine."
    )
    parser.add_argument(
        "world", nargs="?",
        help="folder of a world, or name of a game to fetch from fortress-games"
        " (default: choose among the games there are)",
    )
    parser.add_argument("--version", action="version", version=f"fortress-tui {_version()}")
    parser.add_argument("--update", action="store_true", help="fetch the game again")
    parser.add_argument("--skin", help="YAML file with the look of the game (default: tui/skin.yaml in its folder)")
    parser.add_argument("--saves", type=Path, help="where games are saved")
    parser.add_argument("--seed", type=int, help="repeat the luck of a game")
    parser.add_argument("--mute", action="store_true", help="play no sounds")
    parser.add_argument(
        "--no-titles", action="store_true", help="skip the pages before episodes"
    )
    parser.add_argument(
        "--original", action="store_true", help="show the game as when published"
    )
    parser.add_argument(
        "--pictures", choices=("auto", *WAYS), default="auto",
        help="how to draw the places (default: as well as the terminal can)",
    )
    args = parser.parse_args(arguments)
    if args.world is None and in_a_window(arguments):
        return  # it goes on in a terminal of its own
    shelf = _own_folder() / "games"
    way = way_to_draw() if args.pictures == "auto" else args.pictures

    def play(world: Path, chosen: bool) -> str | None:
        """Play the world in that folder; tell how it was left."""
        saves = args.saves or saves_of(world.resolve().name)

        def start() -> Game:
            return Game(world, saves=saves, seed=args.seed, cache=_own_folder() / "cache")

        try:
            game = start()
            skin = load_skin(game.world_id, args.skin, world)
        except (GameError, SkinError) as exc:
            raise SystemExit(f"fortress-tui: {exc}") from exc
        return FortressApp(
            start,
            skin,
            player=None if args.mute else find_player(),
            titles=not args.no_titles,
            game=game,
            notes=notes_of(saves),
            original=args.original,
            pictures=way,
            library=chosen,
        ).run()

    if args.world is not None:
        print(f"{args.world}…", file=sys.stderr)  # fetching, or a large world, takes seconds
        try:
            world = find(args.world, shelf, again=args.update)
        except LibraryError as exc:
            raise SystemExit(f"fortress-tui: {exc}") from exc
        play(world, False)
        return
    while True:
        card = Library(shelf, bundled(), language=own_language()).run()
        if card is None or play(card.folder, True) != "library":
            return


def _version() -> str:
    try:
        return metadata.version("fortress-tui")
    except metadata.PackageNotFoundError:
        return "?"
