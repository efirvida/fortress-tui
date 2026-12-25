"""What the panels show: a projection of the state, computed after each turn.

Pure: nothing is remembered between turns, so undoing or loading a game needs
no special care.
"""

from __future__ import annotations

from dataclasses import dataclass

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

    place: str | None
    things: tuple[str, ...]
    carried: tuple[str, ...]
    exits: tuple[Exit, ...]
    counters: tuple[tuple[str, str], ...]
    turn: int
    map: tuple[str, ...]


def look(game: Game, skin: Skin, size: tuple[int, int] = (28, 11)) -> Scene:
    """Return the scene as the protagonist knows it; the map fits in *size*."""
    state = game.session.state
    graph = game.session.episode_manager.graph
    assert graph is not None  # an episode is always in play
    view = perceive(state, graph)
    hidden = {state.active_protagonist_id, *skin.hidden}
    place = view.place
    # In the dark nobody sees the passages, but they still know their own map.
    here = place.entity_id if place is not None else None
    exits: dict[str, str | None] = {}
    if here is not None and not state.is_dark(here):
        for edge in graph.get_visible_edges(here, state):
            name = edge.passage_name.replace("_", " ")
            known = edge.to_anchor in state.visited and edge.to_anchor != here
            if known:
                exits[name] = state.get_entity(edge.to_anchor).name
            elif skin.exits == "all":
                exits.setdefault(name, None)
    return Scene(
        place=place.name if place is not None else None,
        things=tuple(
            t.name for t in view.around if t.entity_id not in hidden
        ),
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
