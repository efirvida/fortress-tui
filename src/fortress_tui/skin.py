"""Skins: everything that makes the interface belong to one game.

A skin is a YAML file.  Nothing in it is needed: a world without one is shown
with the defaults.  The worlds never know about it.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import yaml
from fortress_engine.events.event_types import EVENT_CATEGORIES
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from rich.errors import StyleSyntaxError
from rich.style import Style
from textual.color import Color, ColorParseError

from fortress_tui.i18n import LABELS

EVENTS = frozenset(name for group in EVENT_CATEGORIES.values() for name in group)

#: How each kind of text looks; ``command`` is what the player types and
#: ``heading`` a first line that is the name of the place and ``place`` that name
#: within it; ``list`` what opens a list, of each ``thing`` and ``way``.
STYLES: dict[str, str] = {
    "command": "bold cyan",
    "heading": "bold",
    "place": "bold",
    "list": "",
    "thing": "bold",
    "way": "bold",
    "error_output": "yellow",
    "system_message": "italic",
    "hint_given": "italic green",
    "episode_started": "",
    "episode_completed": "bold green",
    "game_completed": "bold green",
    "game_over": "bold red",
}

#: Where the usual names of the passages point to, as (column, row).
COMPASS: dict[str, tuple[int, int]] = {
    **dict.fromkeys(("north", "n", "norte"), (0, -1)),
    **dict.fromkeys(("south", "s", "sur"), (0, 1)),
    **dict.fromkeys(("east", "e", "este"), (1, 0)),
    **dict.fromkeys(("west", "w", "oeste"), (-1, 0)),
    **dict.fromkeys(("northeast", "ne", "noreste"), (1, -1)),
    **dict.fromkeys(("northwest", "nw", "noroeste"), (-1, -1)),
    **dict.fromkeys(("southeast", "se", "sureste"), (1, 1)),
    **dict.fromkeys(("southwest", "sw", "suroeste"), (-1, 1)),
}

Panel = Literal["place", "things", "carried", "exits", "map"]


class SkinError(Exception):
    """The skin cannot be used; the message says why."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Colors(_Strict):
    """The palette.  What is left out is derived from the rest."""

    primary: str = "#5fafd7"
    accent: str = "#d7af5f"
    foreground: str = "#d0d0d0"
    background: str = "#121212"
    panel: str = "#1c1c1c"
    dark: bool = True

    @model_validator(mode="after")
    def _colors_exist(self) -> Colors:
        for name in ("primary", "accent", "foreground", "background", "panel"):
            try:
                Color.parse(getattr(self, name))
            except ColorParseError as exc:
                raise ValueError(f"{name}: {exc}") from exc
        return self


class Step(_Strict):
    """Some notes of a sound, each lasting ``ms`` with a silence of ``gap`` ms after it.

    Exactly one of these says which notes:

    - ``hz``: the same one, ``times`` times;
    - ``glide: [from, to, step]``: every one between two;
    - ``noise: [low, high]``: ``times`` ones by chance;
    - ``wave: [height, length, noise]``: ``times`` ones that rise and fall,
      each lowered by chance;
    - ``sound``: all of another sound, ``times`` times.

    ``jitter`` raises each note by chance, up to that part of itself.
    """

    hz: float | None = None
    glide: tuple[float, float, float] | None = None
    noise: tuple[float, float] | None = None
    wave: tuple[float, float, float] | None = None
    sound: str | None = None
    times: int = Field(default=1, ge=1, le=5000)
    ms: float = Field(default=100, ge=0, le=10000)
    gap: float = Field(default=0, ge=0, le=10000)
    jitter: float = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _says_one_thing(self) -> Step:
        said = [
            name for name in ("hz", "glide", "noise", "wave", "sound")
            if getattr(self, name) is not None
        ]
        if len(said) != 1:
            raise ValueError("a step has one of hz, glide, noise, wave or sound")
        if self.glide is not None:
            start, end, step = self.glide
            if step == 0 or (end - start) * step < 0:
                raise ValueError("the step of a glide must lead to its end")
        if self.wave is not None and self.wave[1] == 0:
            raise ValueError("the length of a wave cannot be 0")
        return self


class Cue(_Strict):
    """A sound for an event of the engine.

    ``where`` compares what the event tells; a dot looks inside a part of it.
    """

    event: str
    where: dict[str, Any] = {}
    play: str


class Page(_Strict):
    """A page of a title, shown for some seconds."""

    text: str
    style: str = ""
    play: str | None = None
    seconds: float = Field(default=2, gt=0)


class Drawing(_Strict):
    """A picture of a place, from the folder of the skin.

    With ``seen``, it stands only while the thing with that id is there.
    """

    file: Path
    seen: str | None = None

    @field_validator("file")
    @classmethod
    def _exists(cls, file: Path, info: ValidationInfo) -> Path:
        if info.context is None:
            return file
        file = Path(info.context["folder"]) / file
        if not file.is_file():
            raise ValueError(f"there is no picture '{file}'")
        return file


#: What the original mode takes away from every game.
PLAIN: dict[str, Any] = {
    "panels": [], "item": "", "spaced": False, "typed": False, "extras": False,
    "pictures": {},
}


class Skin(_Strict):
    """How a game is shown."""

    colors: Colors = Colors()
    styles: dict[str, str] = {}
    labels: dict[str, str] = {}
    side: Literal["left", "right"] = "right"
    panels: list[Panel] = ["place", "things", "carried", "exits", "map"]
    #: ``visited`` keeps quiet about the ways not walked yet.
    exits: Literal["all", "visited"] = "all"
    #: Ids of things the panels never name.
    hidden: list[str] = []
    #: What to call the flags worth following; without any, the turn is shown.
    counters: dict[str, str] = {}
    compass: dict[str, tuple[int, int]] = {}
    #: Pages before each episode, by its id.
    titles: dict[str, list[Page]] = {}
    #: By episode and place, its picture, or several to take the first that suits.
    pictures: dict[str, dict[str, list[Drawing]]] = {}
    #: Whether what an episode tells when it starts has a screen of its own;
    #: then the story begins with its last paragraph.
    introduction: bool = False
    #: Whether the story is typed letter by letter instead of shown at once.
    typed: bool = False
    #: What the panels name: only what the texts have told in that place, or
    #: everything there is.
    reveal: Literal["told", "all"] = "told"
    #: Goes before each name in a list of the story, such as some spaces.
    item: str = ""
    #: Whether a blank line sets the place and the lists of a text apart.
    spaced: bool = False
    #: Whether there are panels, a map and the keys at the foot.
    extras: bool = True
    #: Whether the places known are drawn, in a panel and with its key.  A game
    #: that asks whoever plays to draw them says no.
    map: bool = True
    #: Whether the name of the game and the counters are on top.
    bar: bool = True
    #: Whether the text is on a sheet of torn paper.
    paper: bool = False
    #: The most columns the game takes; 0 is all.
    columns: int = Field(default=0, ge=0)
    #: Goes before each command.
    prompt: str = ">"
    #: Fields of this skin with another value in the original mode, which shows
    #: the game as it was when published.
    original: dict[str, Any] = {}
    sounds: dict[str, list[Step]] = {}
    cues: list[Cue] = []

    @field_validator("pictures", mode="before")
    @classmethod
    def _one_picture(cls, pictures: Any) -> Any:
        """Accept a bare file where there is only one."""
        return {
            episode: {
                place: [{"file": files}] if isinstance(files, str) else files
                for place, files in places.items()
            }
            for episode, places in pictures.items()
        }

    @model_validator(mode="after")
    def _everything_exists(self) -> Skin:
        if not self.map:
            self.panels = [name for name in self.panels if name != "map"]
        for label in self.labels:
            if label not in LABELS:
                raise ValueError(f"unknown label '{label}'")
        for kind in self.styles:
            if kind not in EVENTS and kind not in STYLES:
                raise ValueError(f"styles: unknown event '{kind}'")
        pages = [page for title in self.titles.values() for page in title]
        for style in (*self.styles.values(), *(page.style for page in pages)):
            try:
                Style.parse(style)
            except StyleSyntaxError as exc:
                raise ValueError(str(exc)) from exc
        for cue in self.cues:
            if cue.event not in EVENTS:
                raise ValueError(f"cues: unknown event '{cue.event}'")
        for name in (
            *(cue.play for cue in self.cues),
            *(page.play for page in pages if page.play is not None),
        ):
            if name not in self.sounds:
                raise ValueError(f"unknown sound '{name}'")
        for name in self.sounds:
            self._check_sound(name, ())
        if self.original:
            self.as_original()  # tells what is wrong in it
        return self

    def _check_sound(self, name: str, within: tuple[str, ...]) -> None:
        if name in within:
            raise ValueError(f"sound '{name}' plays itself")
        if name not in self.sounds:
            raise ValueError(f"unknown sound '{name}'")
        for step in self.sounds[name]:
            if step.sound is not None:
                self._check_sound(step.sound, (*within, name))

    def style_of(self, kind: str) -> str:
        """Return how texts of *kind* look."""
        return self.styles.get(kind, STYLES.get(kind, ""))

    def as_original(self) -> Skin:
        """Return this skin for the original mode."""
        own = self.model_dump(exclude_unset=True, exclude={"original"})
        return Skin(**{**own, **PLAIN, **self.original})

    def way(self, passage: str) -> tuple[int, int] | None:
        """Return where a passage of that name points to, if anywhere."""
        name = passage.lower()
        return self.compass.get(name, COMPASS.get(name))


#: Where a world keeps its own skin, within its folder.
OWN_SKIN = Path("tui", "skin.yaml")


def load_skin(
    world_id: str, path: str | Path | None = None, world: str | Path | None = None
) -> Skin:
    """Return the skin at *path*, or else that of the world.

    A world has its own in its folder, *world*, or one bundled here for its id;
    without any, it gets a plain one.
    """
    source: Any
    if path is not None:
        source = Path(path)
    elif world is not None and (Path(world) / OWN_SKIN).is_file():
        source = Path(world) / OWN_SKIN
    else:
        source = files("fortress_tui") / "skins" / f"{world_id}.yaml"
    if path is None and not source.is_file():
        return Skin()
    try:
        written = yaml.safe_load(source.read_text(encoding="utf-8"))
        return Skin.model_validate(
            {} if written is None else written,
            context={"folder": Path(str(source)).parent},
        )
    except (AttributeError, OSError, TypeError, ValidationError, yaml.YAMLError) as exc:
        raise SkinError(f"{source}: {exc}") from exc
