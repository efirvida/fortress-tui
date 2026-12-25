"""The large map."""

from fortress_engine.engine.graph import MacroEdge

from fortress_tui.atlas import Atlas, _lay_out, _paint, draw
from fortress_tui.scene import Told
from fortress_tui.skin import Skin


def tell(game, told, *orders):
    """Play as the application does, learning what is typed and told."""
    for order in orders:
        told.hear(game, [order])
        told.hear(game, [order, *(line.text for line in game.play(order).lines)])


def test_the_map_grows_with_the_game(game):
    told = Told()
    assert draw(game, Skin(), told) == Atlas()
    told.hear(game, [line.text for line in game.opening.lines])
    assert draw(game, Skin(), told) == Atlas((
        "╔════════════════════════════╗",
        "║Celda                       ║",
        "╚════════════════════════════╝",
    ), 0, 0, 30, 3)
    tell(game, told, "norte", "mirar")
    assert draw(game, Skin(), told) == Atlas((
        "╔════════════════════════════╗",
        "║Pasillo                     ║",
        "║ sur → Celda                ║",
        "║ este → ?                   ║",
        "║ oeste → ?                  ║",
        "╚════════════════════════════╝",
        "               │",
        "┌────────────────────────────┐",
        "│Celda                       │",
        "│ norte → Pasillo            │",
        "└────────────────────────────┘",
    ), 0, 0, 30, 6)
    tell(game, told, "oeste")
    atlas = draw(game, Skin(), told)
    assert (atlas.x, atlas.y, atlas.height) == (0, 0, 3)
    assert atlas.lines[1] == (
        "║Cocina                      ║────│Pasillo                     │"
    )
    tell(game, told, "deshacer")
    assert draw(game, Skin(), told).lines[1] == "║Pasillo                     ║"


def test_ways_not_walked_are_shown_only_if_the_skin_shows_them(game):
    told = Told()
    told.hear(game, ["celda"])
    tell(game, told, "norte", "mirar")
    assert draw(game, Skin(exits="visited"), told).lines[2:4] == (
        "║ sur → Celda                ║",
        "╚════════════════════════════╝",
    )


def test_places_not_named_are_unknown_and_equal_names_are_one(game):
    told = Told()
    told.hear(game, [])
    assert draw(game, Skin(), told).lines[1] == "║?                           ║"
    state = game.session.state
    state.get_entity("pasillo").name = "Celda"
    told.hear(game, ["celda"])
    tell(game, told, "norte", "mirar celda")
    assert draw(game, Skin(), told).lines == (
        "╔════════════════════════════╗",
        "║Celda                       ║",
        "║ norte → Celda              ║",
        "╚════════════════════════════╝",
    )


def test_nowhere_no_box_is_marked(game):
    told = Told()
    told.hear(game, ["celda"])
    game.session.state.get_entity("hero").spatial_anchor = None
    atlas = draw(game, Skin(), told)
    assert atlas.lines[0][0] == "┌"
    assert atlas.height == 0


def test_boxes_go_where_their_passage_points():
    assert _lay_out(list("abcd"), {
        ("a", "b"): (0, -1), ("c", "b"): (1, 0), ("a", "d"): None,
    }) == {"a": (0, 0), "b": (0, -1), "c": (-1, -1), "d": (1, 0)}


def test_a_long_way_makes_columns_and_not_a_row():
    links = dict.fromkeys(zip("abcd", "bcde"))
    at = _lay_out(list("abcde"), links)
    assert [at[name] for name in "abcde"] == [(0, 0), (1, 0), (1, 1), (1, 2), (1, 3)]
    many = _lay_out(list("abcdefghi"), {("a", name): None for name in "bcdefghi"})
    assert {x for x, _ in many.values()} == {-1, 0, 1}


def test_a_passage_to_the_same_place_is_not_a_way(game):
    told = Told()
    told.hear(game, ["celda, norte"])
    graph = game.session.episode_manager.graph
    graph.add_macro_edge(MacroEdge("x", "celda", "celda", "unidirectional", "arriba"))
    told.hear(game, ["arriba"])
    assert [line.strip("║ ") for line in draw(game, Skin(), told).lines[1:-1]] == [
        "Celda", "norte → ?"
    ]


def test_a_taken_spot_gives_way_to_the_nearest():
    links = {("a", name): (1, 0) for name in "bcdefg"}
    at = _lay_out(list("abcdefg"), links)
    assert [at[name] for name in "bcdefg"] == [
        (1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1)
    ]
    # What is joined to nothing goes near the first.
    assert _lay_out(["a", "b"], {}) == {"a": (0, 0), "b": (1, 0)}


def test_lines_of_every_kind():
    boxes = {name: (name, []) for name in "abcde"}
    boxes["a"] = ("a", ["x" * 60])
    at = {"a": (1, 0), "b": (2, 1), "c": (0, 1), "d": (1, 1), "e": (1, 3)}
    links = {("a", "b"): None, ("c", "a"): None, ("a", "d"): None, ("a", "e"): None}
    lines = _paint(boxes, at, links, None).lines
    assert lines[2].strip() == "│ " + "x" * 40 + "…│"
    assert lines[4] == " " * 46 + "╱" + " " * 23 + "│" + " " * 22 + "╲"
    assert len(lines) == 4 + 1 + 3 + 1 + 3  # nothing reaches the last one
    assert lines[8] == ""
