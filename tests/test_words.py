"""Help while typing."""

import pytest

from fortress_tui.scene import look
from fortress_tui.skin import Skin
from fortress_tui.words import History, complete, names_in, openings


def test_the_arrows_walk_through_what_was_given():
    past = History()
    assert (past.back("x"), past.forward("x")) == ("x", "x")
    for order in ("mirar", "norte", "norte"):
        past.add(order)
    assert past.back("aho") == "norte"
    assert past.back("norte") == "mirar"
    assert past.back("mirar") == "mirar"
    assert past.forward("mirar") == "norte"
    assert past.forward("norte") == "aho"
    assert past.forward("aho") == "aho"


def test_the_first_words_are_those_of_the_world(game):
    words = openings(game.vocabulary)
    assert words[:3] == ["atravesar", "cruzar", "tomar"]
    assert {"norte", "cortar"} <= set(words)
    assert "ir" not in words  # too short to need help
    assert openings(None) == []


def test_only_names_the_player_can_read_are_offered(game):
    game.play("tomar llave")
    scene = look(game, Skin())
    assert names_in(scene, ["place", "carried", "exits"]) == ["Llave oxidada", "norte"]
    assert names_in(scene, ["exits"]) == ["norte"]


@pytest.mark.parametrize("typed, whole", [
    ("to", "tomar"),
    ("TO", "TOmar"),
    ("tomar", None),
    ("tomar ll", "tomar llave oxidada"),
    ("tomar to", None),
    ("tomar ", None),
    ("", None),
])
def test_finishing_a_command(typed, whole):
    assert complete(typed, ["tomar"], ["Llave oxidada"]) == whole
