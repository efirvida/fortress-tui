"""The panels and the map: a projection of the state."""

import pytest
from fortress_engine.engine.graph import MacroEdge

from fortress_tui.scene import Exit, Scene, Told, draw_map, look, parts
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


def test_only_what_was_told_in_a_place_is_named(game):
    told = Told()

    def named():
        scene = look(game, Skin(), told=told)
        return scene.place, scene.things, scene.exits

    assert named() == ("Celda", (), ())
    told.hear(game, ["Una CELDA.", "Hay una llave oxidadas, y el nortes."])
    assert named() == ("Celda", (), ())
    told.hear(game, ["mirar llave  oxídada", "¿Norte?"])
    assert named() == ("Celda", ("Llave oxidada",), (Exit("norte", None),))
    play(game, "norte")
    told.hear(game, ["sur"])
    assert named() == ("Pasillo", (), (Exit("sur", "Celda"),))
    play(game, "sur")
    assert named()[2] == (Exit("norte", "Pasillo"),)


def test_a_way_not_pointed_out_is_one_more_thing(game):
    """In the order of the text, so nothing gives it away."""
    skin = Skin(exits="visited")
    told = Told()

    def named():
        scene = look(game, skin, told=told)
        return scene.things, scene.exits

    assert named() == ((), ())
    told.hear(game, ["Celda. Norte, llave oxidada."])
    assert named() == (("norte", "Llave oxidada"), ())
    play(game, "norte", "sur")
    assert named() == (("Llave oxidada",), (Exit("norte", "Pasillo"),))
    # Who asks for everything is not told which ways are still to be found.
    assert look(game, skin).things == ("Llave oxidada",)


def test_in_the_dark_only_the_place_is_learnt(game):
    told = Told()
    state = game.session.state
    state.get_entity("celda").components["dark"] = True
    told.hear(game, ["Celda, norte, llave oxidada"])
    state.get_entity("celda").components["dark"] = False
    scene = look(game, Skin(), told=told)
    assert (scene.place, scene.things, scene.exits) == ("Celda", (), ())


def test_nowhere_nothing_is_learnt(game):
    told = Told()
    hero = game.session.state.get_entity("hero")
    hero.spatial_anchor = None
    told.hear(game, ["Celda"])
    assert look(game, Skin(), told=told).place is None
    hero.spatial_anchor = "celda"
    assert look(game, Skin(), told=told).place == "Celda"


def test_only_the_names_after_a_colon_are_a_list():
    text = "Roble\nUsted ve:\nRoble\nMaza (39)\nY nada más:\nfin\nMaza"
    assert parts(text, ["maza", "Roble"]) == [
        ("text", "Roble"), ("list", "Usted ve:"), ("item", "Roble"),
        ("item", "Maza (39)"), ("text", "Y nada más:"), ("text", "fin"),
        ("text", "Maza"),
    ]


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
