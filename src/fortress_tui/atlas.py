"""The large map: every place the player has been to, as far as they know it.

Pure: drawn from the state and from what the texts have told.  Places that bear
the same name are one, since whoever plays could not tell them apart; a maze
stays a maze.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import chain

from fortress_tui.game import Game
from fortress_tui.scene import LINKS, Told, place_of
from fortress_tui.skin import Skin

Spot = tuple[int, int]

#: The narrowest and widest a box can be, and what is left between two.
WIDTHS = (30, 44)
GAP = (4, 1)
UNKNOWN = "?"
#: Where to put a place when its passage points nowhere.
AROUND = ((1, 0), (0, 1), (-1, 0), (0, -1))
PLAIN = "┌─┐│└┘"
HERE = "╔═╗║╚╝"


@dataclass(frozen=True)
class Atlas:
    """The lines of the map, and the box of where the player is."""

    lines: tuple[str, ...] = ()
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0


def draw(game: Game, skin: Skin, told: Told) -> Atlas:
    """Draw the places of this episode that the player has been to."""
    state = game.session.state
    graph = game.session.episode_manager.graph
    assert graph is not None  # an episode is always in play
    episode = state.current_episode_id
    places = [p for p in told.places(episode) if p in state.visited]

    names: dict[str, str] = {}
    boxes: dict[str, str] = {}  # place: the first one with its name
    first: dict[str, str] = {}
    for place in places:
        name = state.get_entity(place).name
        if told.knows(episode, place, name):
            names[place] = name
            boxes[place] = first.setdefault(name, place)
        else:
            names[place] = UNKNOWN
            boxes[place] = place

    ways: dict[str, dict[str, None]] = {box: {} for box in boxes.values()}
    links: dict[tuple[str, str], Spot | None] = {}
    for place in places:
        for edge in graph.get_visible_edges(place, state):
            to = edge.to_anchor
            if to == place:
                continue
            been = to in names
            if skin.exits == "visited":
                shown = been
            else:
                shown = told.knows(episode, place, edge.passage_name.replace("_", " "))
            if not shown:
                continue
            ways[boxes[place]][
                f"{edge.passage_name.replace('_', ' ')} → {names.get(to, UNKNOWN)}"
            ] = None
            if been and boxes[to] != boxes[place]:
                links.setdefault((boxes[place], boxes[to]), skin.way(edge.passage_name))
    at = _lay_out(list(ways), links)
    here = place_of(game)
    return _paint(
        {box: (names[box], list(ways[box])) for box in ways},
        at, links, boxes.get(here) if here is not None else None,
    )


def _lay_out(
    boxes: list[str], links: dict[tuple[str, str], Spot | None]
) -> dict[str, Spot]:
    """Give each box a spot next to one it is joined to, in the order found."""
    at: dict[str, Spot] = {}
    for box in boxes:
        start: Spot = (0, 0)
        way: Spot | None = None
        for other in reversed(at):
            if (other, box) not in links and (box, other) not in links:
                continue
            start = at[other]
            way = links.get((other, box))
            back = links.get((box, other))
            if way is None and back is not None:
                way = (-back[0], -back[1])
            break
        # Passages without a direction make three columns, not an endless row.
        wanted = [step for step in AROUND if abs(start[0] + step[0]) <= 1]
        if way is not None:
            wanted.insert(0, way)
        taken = set(at.values())
        middle = start[0] if way is not None else 0
        near = ((start[0] + x, start[1] + y) for x, y in wanted)
        spots = chain(near, _farther(middle, start[1])) if at else [start]
        at[box] = next(spot for spot in spots if spot not in taken)
    return at


def _farther(column: int, row: int) -> Iterator[Spot]:
    """Every spot of three columns, from *row* away."""
    away = 0
    while True:
        for y in (row + away, row - away):
            for x in (column, column + 1, column - 1):
                yield x, y
        away += 1


def _paint(
    boxes: dict[str, tuple[str, list[str]]],
    at: dict[str, Spot],
    links: dict[tuple[str, str], Spot | None],
    here: str | None,
) -> Atlas:
    if not boxes:
        return Atlas()
    texts = [text for _, ways in boxes.values() for text in ways]
    longest = max(map(len, texts), default=0) + 3  # its margin and two sides
    wide = min(max(longest, WIDTHS[0]), WIDTHS[1])
    left = min(x for x, _ in at.values())
    rows = sorted({y for _, y in at.values()})
    heights = {
        row: max(len(boxes[box][1]) for box, (_, y) in at.items() if y == row) + 3
        for row in rows
    }
    tops: dict[int, int] = {}
    top = 0
    for row in rows:
        tops[row] = top
        top += heights[row] + GAP[1]

    paper: dict[Spot, str] = {}

    def write(x: int, y: int, text: str) -> None:
        for column, letter in enumerate(text, x):
            paper[column, y] = letter

    def corner(box: str) -> Spot:
        return (at[box][0] - left) * (wide + GAP[0]), tops[at[box][1]]

    for one, other in links:
        (x, y), (to_x, to_y) = sorted((at[one], at[other]), key=lambda s: (s[1], s[0]))
        step = (to_x - x, to_y - y)
        if step not in LINKS:
            continue  # too far for a line: the box tells where it leads
        column, line = (x - left) * (wide + GAP[0]), tops[y]
        if step == (1, 0):
            write(column + wide, line + 1, LINKS[step] * GAP[0])
        else:
            column += {0: wide // 2, 1: wide + 1, -1: -GAP[0] // 2}[step[0]]
            for below in range(line + 3, tops[to_y]):
                write(column, below, "│" if step[0] == 0 else " ")
            write(column, tops[to_y] - 1, LINKS[step])

    marked = Atlas()
    for box, (name, ways) in boxes.items():
        x, y = corner(box)
        a, b, c, d, e, f = HERE if box == here else PLAIN
        inside = [name[:1].upper() + name[1:], *(f" {way}" for way in ways)]
        write(x, y, a + b * (wide - 2) + c)
        for number, text in enumerate(inside, 1):
            write(x, y + number, d + _cut(text, wide - 2) + d)
        write(x, y + len(inside) + 1, e + b * (wide - 2) + f)
        if box == here:
            marked = Atlas((), x, y, wide, len(inside) + 2)
    width = max(x for x, _ in paper) + 1
    lines = tuple(
        "".join(paper.get((x, y), " ") for x in range(width)).rstrip()
        for y in range(top - GAP[1])
    )
    return replace(marked, lines=lines)


def _cut(text: str, width: int) -> str:
    return (text if len(text) <= width else text[:width - 1] + "…").ljust(width)
