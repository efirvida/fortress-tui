"""The panels and the map: a projection of the state."""

import pytest
from fortress_engine.engine.graph import MacroEdge

from fortress_tui.scene import Exit, Scene, draw_map, look
from fortress_tui.skin import Skin


def play(game, *orders):
    for order in orders:
        game.play(order)
    return game


def test_the_first_scene(game):
    assert look(game, Skin()) == Scene(
        place="Celda", things=("Llave oxidada",), carried=(),
        exits=(Exit("norte", None),), counters=(), turn=0, map=(),
    )


def test_exits_tell_where_they_lead_once_known(game):
    play(game, "norte")
    assert look(game, Skin()).exits == (
        Exit("sur", "Celda"), Exit("este", None), Exit("oeste", None)
    )
    assert look(game, Skin(exits="visited")).exits == (Exit("sur", "Celda"),)


def test_a_skin_hides_things_and_follows_flags(game):
    play(game, "tomar llave", "norte", "abrir puerta con llave")
    skin = Skin(hidden=["puerta"], counters={"Abierto": "candado_abierto", "Otro": "x"})
    scene = look(game, skin)
    assert (scene.things, scene.carried) == ((), ("Llave oxidada",))
    assert scene.counters == (("Abierto", "True"), ("Otro", "0"))


def test_what_cannot_be_carried_is_not_a_belonging(game):
    play(game, "tomar llave")
    game.session.state.get_entity("llave").components["portable"] = False
    assert look(game, Skin()).carried == ()


def test_the_map_grows_and_follows_the_player(game):
    play(game, "norte")
    assert look(game, Skin()).map == ("■", "│", "□")
    play(game, "oeste")
    assert look(game, Skin()).map == ("■───□", "    │", "    □")
    play(game, "norte", "sur", "este", "sur", "tomar llave", "norte",
         "abrir puerta con llave", "este")
    assert look(game, Skin()).map == (
        "□", "│", "□───□───■", "    │", "    □",
    )


def test_undoing_takes_the_map_back(game):
    play(game, "norte", "deshacer")
    assert look(game, Skin()).map == ()


def test_the_map_fits_where_it_is_told(game):
    play(game, "norte", "oeste", "norte")
    assert look(game, Skin(), (28, 5)).map == ("■", "│", "□───□")
    assert look(game, Skin(), (4, 2)).map == ()


def test_in_the_dark_no_exit_is_seen(game):
    game.session.state.get_entity("celda").components["dark"] = True
    assert look(game, Skin()).exits == ()


def test_nowhere_there_is_nothing(game):
    state = game.session.state
    state.get_entity("hero").spatial_anchor = None
    scene = look(game, Skin())
    assert (scene.place, scene.exits, scene.map) == (None, (), ())


def edge(way, to, start="celda"):
    return MacroEdge(f"{start}_{way}", start, to, "unidirectional", way)


@pytest.mark.parametrize("edges, drawn", [
    ([edge("sureste", "cocina")], ("■", "  ╲", "    □")),
    ([edge("suroeste", "cocina")], ("    ■", "  ╱", "□")),
    # A maze: two places would fall on the same spot, and one leads to itself.
    ([edge("sur", "cocina"), edge("s", "jardin"), edge("este", "celda")], ("■", "│", "□")),
    # Two steps away there is no line of one character to draw.
    ([edge("lejos", "cocina")], ("■       □",)),
])
def test_ways_of_every_kind(game, edges, drawn):
    from fortress_engine.engine.graph import DualGraphEngine

    graph = DualGraphEngine()
    for each in edges:
        graph.add_macro_edge(each)
    game.session.state.visited.update({"cocina", "jardin"})
    skin = Skin(compass={"lejos": (2, 0)})
    assert draw_map(graph, game.session.state, "celda", skin, (28, 11)) == drawn
