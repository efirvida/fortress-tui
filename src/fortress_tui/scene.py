"""What the panels show: a projection of the state, computed after each turn.

Nothing of the game is remembered between turns, so undoing or loading needs no
special care.  The only memory is :class:`Told`: what the player has read.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fortress_engine.engine.graph import DualGraphEngine
from fortress_engine.engine.perception import perceive
from fortress_engine.engine.state import WorldState

from fortress_tui.game import Game
from fortress_tui.skin import Skin

#: Each place takes these columns and rows in the map, its links included.
CELL = (4, 2)
LINKS = {(1, 0): "─", (0, 1): "│", (1, 1): "╲", (-1, 1): "╱"}


@dataclass(frozen=True)
class Exit:
    """A passage in sight and where it leads, if the player has been there."""

    name: str
    leads_to: str | None


@dataclass(frozen=True)
class Scene:
    """Everything there is to show around the text."""

    #: ``None`` out of every place, and empty if the texts have not told it.
    place: str | None
    things: tuple[str, ...]
    carried: tuple[str, ...]
    exits: tuple[Exit, ...]
    counters: tuple[tuple[str, str], ...]
    turn: int
    map: tuple[str, ...]
    picture: Path | None = None


def _plain(text: str) -> str:
    """Return *text* without capitals, accents or runs of spaces."""
    bare = unicodedata.normalize("NFD", text.casefold())
    return " ".join("".join(c for c in bare if not unicodedata.combining(c)).split())


class Told:
    """The names the player has read, or typed, and in which place."""

    def __init__(self) -> None:
        # (episode, place, name), in the order learnt; the empty name stands
        # for having been there.
        self._names: dict[tuple[str, str, str], None] = {}

    def hear(self, game: Game, texts: Iterable[str]) -> None:
        """Learn which names of what is here are in *texts*."""
        scene = look(game, Skin())
        here = place_of(game)
        if here is None or scene.place is None:
            return
        self._names[game.episode_id, here, ""] = None
        said = _plain("\n".join(texts))
        found = {
            name: match.start()
            for name in (*scene.things, *(way.name for way in scene.exits))
            if (match := re.search(rf"(?<!\w){re.escape(_plain(name))}(?!\w)", said))
        }
        for name in sorted(found, key=found.__getitem__):
            self._names[game.episode_id, here, name] = None

    def knows(self, episode: str, place: str, name: str) -> bool:
        """Tell whether *name* has been told in *place*."""
        return (episode, place, name) in self._names

    def order(self, episode: str, place: str) -> list[str]:
        """Return the names told in *place*, as they were told."""
        return [name for ep, at, name in self._names if (ep, at) == (episode, place)]

    def places(self, episode: str) -> list[str]:
        """Return where the player has been, in order."""
        return [place for ep, place, name in self._names if ep == episode and not name]

    def dump(self) -> list[list[str]]:
        """Return everything learnt, to keep it."""
        return [list(entry) for entry in self._names]

    def add(self, entries: Iterable[Iterable[str]]) -> None:
        """Learn what another gave with :meth:`dump`."""
        for episode, place, name in entries:
            self._names[episode, place, name] = None


def place_of(game: Game) -> str | None:
    """Return the id of the place the protagonist is in."""
    graph = game.session.episode_manager.graph
    assert graph is not None  # an episode is always in play
    place = perceive(game.session.state, graph).place
    return place.entity_id if place is not None else None


Part = Literal["text", "list", "item"]


def parts(text: str, names: Iterable[str]) -> list[tuple[Part, str]]:
    """Return the lines of *text* and what each is.

    A list is a line that ends with a colon and the names that follow it.
    """
    known = {_plain(name) for name in names}
    found: list[tuple[Part, str]] = []
    for line in text.split("\n"):
        after_colon = bool(found) and found[-1][1].rstrip().endswith(":")
        in_list = after_colon or (bool(found) and found[-1][0] == "item")
        if in_list and _plain(line.partition("(")[0]) in known:
            if after_colon:
                found[-1] = ("list", found[-1][1])
            found.append(("item", line))
        else:
            found.append(("text", line))
    return found


def same(one: str, other: str) -> bool:
    """Tell whether two names differ only in capitals, accents or spaces."""
    return _plain(one) == _plain(other)


def look(
    game: Game,
    skin: Skin,
    size: tuple[int, int] = (28, 11),
    told: Told | None = None,
) -> Scene:
    """Return the scene as the protagonist knows it; the map fits in *size*.

    With *told*, only the things and ways named in it, in the order of the
    telling.  Where one is needs no telling: whoever crosses a door sees where it
    leads.  A way that the skin does not point out yet is just one more thing.
    """
    state = game.session.state
    graph = game.session.episode_manager.graph
    assert graph is not None  # an episode is always in play
    view = perceive(state, graph)
    hidden = {state.active_protagonist_id, *skin.hidden}
    place = view.place
    # In the dark nobody sees the passages, but they still know their own map.
    here = place.entity_id if place is not None else None
    exits: dict[str, str | None] = {}
    unmarked: list[str] = []

    def known(name: str) -> bool:
        return told is None or (
            here is not None and told.knows(game.episode_id, here, name)
        )

    if here is not None and not state.is_dark(here):
        for edge in graph.get_visible_edges(here, state):
            name = edge.passage_name.replace("_", " ")
            if not known(name):
                continue
            if edge.to_anchor in state.visited and edge.to_anchor != here:
                exits[name] = state.get_entity(edge.to_anchor).name
            elif skin.exits == "all":
                exits.setdefault(name, None)
            else:
                unmarked.append(name)
    seen = {t.entity_id for t in view.around}
    things = [
        t.name for t in view.around if t.entity_id not in hidden and known(t.name)
    ]
    if told is not None and here is not None:
        things += [n for n in dict.fromkeys(unmarked) if n not in exits and n not in things]
        things.sort(key=told.order(game.episode_id, here).index)
    drawings = skin.pictures.get(game.episode_id, {}).get(here or "", [])
    return Scene(
        picture=None if here is None or state.is_dark(here) else next(
            (d.file for d in drawings if d.seen is None or d.seen in seen), None
        ),
        place=None if place is None else place.name,
        things=tuple(things),
        carried=tuple(
            t.name for t in view.carried
            if t.entity_id not in hidden
            # What cannot be carried is part of whoever plays, not a belonging.
            and state.get_entity(t.entity_id).components.get("portable", True)
        ),
        exits=tuple(Exit(name, to) for name, to in exits.items()),
        counters=tuple(
            (label, f"{state.get_flag(flag) or 0}")
            for label, flag in skin.counters.items()
        ),
        turn=state.turn_number,
        map=draw_map(graph, state, here, skin, size),
    )


def draw_map(
    graph: DualGraphEngine,
    state: WorldState,
    here: str | None,
    skin: Skin,
    size: tuple[int, int],
) -> tuple[str, ...]:
    """Draw the visited places around *here*; empty if no way has a direction.

    A place that would fall on another, as in a maze, is left out.
    """
    if here is None:
        return ()
    at: dict[str, tuple[int, int]] = {here: (0, 0)}
    taken = {(0, 0)}
    links: dict[tuple[int, int], str] = {}
    reach = (size[0] // 2 // CELL[0], size[1] // 2 // CELL[1])
    pending = [here]
    for place in pending:  # it grows while it is walked
        x, y = at[place]
        for edge in graph.get_visible_edges(place, state):
            way = skin.way(edge.passage_name)
            to = edge.to_anchor
            if way is None or to == place or to not in state.visited:
                continue
            spot = (x + way[0], y + way[1])
            if abs(spot[0]) > reach[0] or abs(spot[1]) > reach[1]:
                continue
            if to not in at and spot not in taken:
                at[to] = spot
                taken.add(spot)
                pending.append(to)
            # Only neighbours can be joined with a line of one character.
            if at.get(to) == spot and max(map(abs, way)) == 1:
                line = way if way in LINKS else (-way[0], -way[1])
                links[(2 * x + way[0], 2 * y + way[1])] = LINKS[line]
    if len(at) == 1:
        return ()
    marks = {(2 * x, 2 * y): "□" for x, y in taken} | {(0, 0): "■"} | links
    columns = [x for x, _ in marks]
    rows = [y for _, y in marks]
    half = CELL[0] // 2
    return tuple(
        "".join(
            marks.get((x, y), " ").ljust(half, "─" if _joined(marks, x, y) else " ")
            for x in range(min(columns), max(columns) + 1)
        ).rstrip()
        for y in range(min(rows), max(rows) + 1)
    )


def _joined(marks: dict[tuple[int, int], str], x: int, y: int) -> bool:
    """Tell whether a horizontal line goes on after this spot."""
    return marks.get((x, y)) == "─" or marks.get((x + 1, y)) == "─"
