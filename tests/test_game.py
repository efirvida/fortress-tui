"""The game: engine in, texts and events out."""

import sys

import pytest
from fortress_engine.events.event_types import GAME_OVER, EngineEvent

from fortress_tui.game import Game, GameError, Line, Turn
from tests.conftest import DEMO, WALK


def test_the_opening_is_not_lost(game):
    assert [line.text for line in game.opening.lines] == [
        "La fuga\nDespiertas en una celda. La puerta está abierta. "
        "Alguien ha olvidado cerrarla, o quiere que salgas.",
        "Entras en Celda.",
    ]
    assert {line.kind for line in game.opening.lines} == {"episode_started"}


def test_what_the_world_says_of_itself(game):
    assert (game.name, game.language, game.world_id) == (
        "Cinco habitaciones", "es", "demo_5rooms"
    )
    assert game.question == ""
    assert game.episode_id == "episode-01"


def test_a_turn_tells_what_kind_each_text_is(game):
    turn = game.play("tomar llave")
    assert turn.lines == (Line("action_output", "Tomas: Llave oxidada."),)
    assert [e.type for e in turn.events].count("turn_ended") == 1
    assert game.play("tomar luna").lines == (
        Line("error_output", "No ves «luna» por aquí."),
    )


def test_the_bundled_world_can_be_won(game):
    for order in WALK:
        assert not game.is_over
        turn = game.play(order)
        assert "error_output" not in {line.kind for line in turn.lines}, order
    assert game.is_over
    assert Line("episode_completed", "El viento te da en la cara. ¡Estás fuera!") in turn.lines
    assert game.play("mirar") == Turn(())


def test_nothing_typed_is_nothing_done(game):
    assert game.play("  ") == Turn(())
    assert game.session.state.turn_number == 0


def _die(game, order):
    """Play *order* as if it killed the protagonist."""
    play = game.session.orchestrator.execute_turn

    def deadly(text):
        play(text)
        game.session.event_bus.emit(
            EngineEvent.create(GAME_OVER, 1, {"reason": "player_death"})
        )

    game.session.orchestrator.execute_turn = deadly
    turn = game.play(order)
    game.session.orchestrator.execute_turn = play
    return turn


def test_a_death_can_be_undone(game):
    turn = _die(game, "tomar llave")
    assert turn.lines[-1].kind == "system_message"
    assert not game.is_over
    game.play("deshacer")
    assert game.session.state.get_entity("llave").spatial_anchor == "celda"


def test_a_death_with_nothing_to_undo_is_the_end(game):
    _die(game, "mirar")
    assert game.is_over


def test_a_saved_game_goes_on_in_another(tmp_path):
    saves = tmp_path / "deep" / "games.db"
    first = Game(DEMO, saves=saves)
    first.play("tomar llave")
    first.play("guardar")
    second = Game(DEMO, saves=saves)
    second.play("cargar")
    assert second.session.state.get_entity("llave").spatial_anchor == "hero"


def test_what_is_not_a_world_says_why(tmp_path):
    with pytest.raises(GameError, match=r"world\.yaml not found at "):
        Game(tmp_path)
    (tmp_path / "world.yaml").write_text("world_id: x", encoding="utf-8")
    with pytest.raises(GameError, match="^Invalid world config in "):
        Game(tmp_path)


def test_the_logic_does_not_need_a_terminal():
    import subprocess

    code = (
        "import sys, fortress_tui.game, fortress_tui.scene, fortress_tui.sound,"
        " fortress_tui.words; sys.exit('textual.app' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_a_game_is_kept_and_taken_up_without_words_of_the_world(tmp_path):
    game = Game(DEMO, saves=tmp_path / "saves.db", seed=1)
    assert [line.text for line in game.load().lines] == ["No hay partida guardada en la ranura 1."]
    assert [line.text for line in game.save().lines] == ["Partida guardada en la ranura 1."]
    for order in WALK:
        game.play(order)
    assert game.is_over
    assert game.save() == Turn(())
    assert [line.text for line in game.load().lines] == [
        "Partida cargada de la ranura 1.", "Entras en Celda.",
    ]
    assert not game.is_over
    assert game.play("norte").lines
