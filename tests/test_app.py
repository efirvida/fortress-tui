"""The application, played with the keyboard as a person would."""

import asyncio
import re
import runpy
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image
from textual import events
from textual.containers import ScrollableContainer, VerticalScroll
from textual.widgets import OptionList, Static

from fortress_engine.engine.state import WorldState

from fortress_tui import app as module
from fortress_tui.app import FortressApp, Help, Map, Paragraph, Reader, Saves, Title, main, saves_of
from fortress_tui.game import Game, Line, Saved, Turn
from fortress_tui.library import LibraryError
from fortress_tui.pictures import _light
from fortress_tui.skin import Skin, load_skin
from tests.conftest import DEMO, WALK

ROOMY = (120, 40)


def run(steps, skin=None, size=ROOMY, **options):
    """Run *steps*, a coroutine that takes the app and its pilot."""

    async def session():
        options.setdefault("titles", False)
        start = options.pop("start", lambda: Game(DEMO, seed=1))
        app = FortressApp(start, skin or Skin(), **options)
        said = []
        app.speaker.play = said.extend
        app.said = said
        # They go away after some seconds, and the machine may be slow.
        app.noticed = []
        notify = app.notify
        app.notify = lambda said, **how: app.noticed.append(said) or notify(said, **how)
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            await steps(app, pilot)

    asyncio.run(session())


@pytest.fixture(autouse=True)
def pictures_by_hand(monkeypatch):
    """Pictures move only when a test says so."""
    monkeypatch.setattr(module, "PICTURE_PACE", 3600)
    monkeypatch.setattr(module, "MELTING_PACE", 3600)


async def order(app, pilot, *orders):
    for text in orders:
        app.query_one("#command").value = text
        await pilot.press("enter")
        await pilot.pause()


def text(app, selector):
    return str(app.query_one(selector, Static).render())


def story(app):
    return [str(line.render()) for line in app.query(".line")]


def test_the_whole_game():
    async def steps(app, pilot):
        assert story(app)[1] == "Entras en Celda."
        assert text(app, "#bar") == " Cinco habitaciones   Turno: 0"
        await order(app, pilot, *WALK)
        assert story(app)[-4:] == [
            "Entras en Camino.",
            "El viento te da en la cara. ¡Estás fuera!",
            "Has completado la aventura.",
            "La partida ha terminado: Ctrl+L carga la guardada, Ctrl+N empieza otra, Ctrl+Q sale.",
        ]
        assert app.query_one("#command").disabled
        assert app.said == ["fuga"]
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert story(app)[1:] == ["Entras en Celda."]
        assert not app.query_one("#command").disabled
        assert not app.game.is_over

    run(steps, load_skin("demo_5rooms"))


def test_the_panels():
    async def steps(app, pilot):
        await order(app, pilot, "tomar llave", "norte")
        assert text(app, "#panel-place") == "Pasillo"
        assert text(app, "#panel-things") == "Puerta con candado"
        assert text(app, "#panel-carried") == "Llave oxidada"
        assert text(app, "#panel-exits") == "sur → Celda\neste → ?\noeste → ?"
        assert text(app, "#panel-map") == "■\n│\n□"
        assert str(app.query_one("#panel-exits").border_title) == "Salidas"

    run(steps, Skin(reveal="all"))


def test_the_panels_wait_for_the_story_to_tell():
    async def steps(app, pilot):
        def shown():
            return [
                panel.id for panel in app.query(".panel") if panel.display
            ]

        assert text(app, "#panel-place") == "Celda"
        assert shown() == ["panel-place", "panel-things", "panel-carried"]
        assert text(app, "#panel-things") == "nada visto aún"
        await order(app, pilot, "mirar")
        assert text(app, "#panel-things") == "Llave oxidada"
        assert text(app, "#panel-exits") == "norte → ?"
        await order(app, pilot, "tomar llave", "norte")
        assert shown() == [
            "panel-place", "panel-things", "panel-carried", "panel-map",
        ]
        assert text(app, "#panel-place") == "Pasillo"
        assert text(app, "#panel-things") == "nada visto aún"
        await order(app, pilot, "mirar")
        assert text(app, "#panel-things") == "Puerta con candado"
        assert text(app, "#panel-exits") == "sur → Celda\neste → ?\noeste → ?"
        await order(app, pilot, "sur")
        assert text(app, "#panel-exits") == "norte → Pasillo"  # it is not forgotten
        await pilot.press("ctrl+n")
        await pilot.pause()
        assert shown() == ["panel-place", "panel-things", "panel-carried"]

    run(steps)


def test_the_panels_do_not_wait_to_leave_the_last_place(monkeypatch):
    """The story is still being typed, and they are already elsewhere."""
    monkeypatch.setattr("fortress_tui.app.TYPED_AT_ONCE", 0)

    async def steps(app, pilot):
        app._type_all()
        await order(app, pilot, "mirar")
        app._type_all()
        assert text(app, "#panel-things") == "Llave oxidada"
        app.query_one("#command").value = "mirar"
        await pilot.press("enter")  # in the same place nothing changes
        assert app._untyped
        assert text(app, "#panel-things") == "Llave oxidada"
        app.query_one("#command").value = "norte"
        await pilot.press("enter")
        assert app._untyped
        assert text(app, "#panel-place") == "Pasillo"
        assert text(app, "#panel-things") == "nada visto aún"
        assert not app.query_one("#panel-exits").display

    run(steps, Skin(typed=True))


def test_a_skin_chooses_what_is_shown_and_where():
    async def steps(app, pilot):
        assert [w.id for w in app.query(".panel")] == ["panel-carried"]
        assert text(app, "#panel-carried") == "nada"
        assert app.query_one("#side").region.x == 0
        assert text(app, "#bar") == " Cinco habitaciones   Llaves: 0"
        assert app.current_theme.primary == "#ff0000"

    run(steps, Skin(
        panels=["carried"], side="left", counters={"Llaves": "llaves"},
        colors={"primary": "#ff0000"},
    ))


def test_without_panels_there_is_no_side():
    async def steps(app, pilot):
        assert not app.query_one("#side").display
        await pilot.press("f2")
        assert not app.query_one("#side").display

    run(steps, Skin(panels=[]))


def test_a_narrow_terminal_is_for_the_text():
    async def steps(app, pilot):
        side = app.query_one("#side")
        assert not side.display
        await pilot.press("f2")
        assert side.display
        await pilot.press("f2")
        assert not side.display
        assert app.query_one("#story").content_region.width >= 78

    run(steps, size=(80, 24))


def test_with_panels_the_text_still_has_its_width():
    async def steps(app, pilot):
        assert app.query_one("#side").display
        assert app.query_one("#story").content_region.width >= 78

    run(steps, size=(module.ROOMY, 24))


def test_a_long_answer_is_read_from_its_beginning():
    async def steps(app, pilot):
        app.game.session.state.get_entity("llave").components["description"] = (
            "\n".join(f"línea {n}" for n in range(60))
        )
        await order(app, pilot, "examinar llave")
        await pilot.pause(0.1)
        window = app.query_one("#story", VerticalScroll)
        asked = list(app.query(".line"))[-2]
        assert str(asked.render()) == "> examinar llave"
        assert asked.region.y == window.region.y
        await pilot.press("pagedown")
        await pilot.pause(0.1)
        assert asked.region.y < window.region.y
        await pilot.press("pageup")
        await pilot.pause(0.1)
        assert window.scroll_y == 0

    run(steps)


def test_only_the_last_texts_are_kept(monkeypatch):
    monkeypatch.setattr(module, "KEPT_TEXTS", 3)

    async def steps(app, pilot):
        await order(app, pilot, "norte", "sur")
        assert story(app) == ["Entras en Pasillo.", "> sur", "Entras en Celda."]

    run(steps)


def test_a_first_line_that_names_the_place_stands_out():
    async def steps(app, pilot):
        app.game.session.state.get_entity("llave").components["description"] = "Celda\nUna."
        await order(app, pilot, "examinar llave")
        shown = list(app.query(".line"))[-1].render()
        assert str(shown) == "Celda\nUna."
        assert [(s.start, s.end) for s in shown.spans if s.style] [-1] == (0, 5)

    run(steps)


def test_the_keys_while_typing():
    async def steps(app, pilot):
        command = app.query_one("#command")
        assert command.placeholder == "¿Qué hace?"
        await pilot.press("enter")
        assert app.game.session.state.turn_number == 0
        await order(app, pilot, "mirar")  # Tab knows only the names told
        await pilot.press("t", "o")
        await pilot.pause()
        await pilot.press("tab")
        assert command.value == "tomar"
        await pilot.press("space", "l")
        await pilot.pause()
        await pilot.press("tab", "enter")
        await pilot.pause()
        assert story(app)[-2:] == ["> tomar llave oxidada", "Tomas: Llave oxidada."]
        await pilot.press("up")
        assert command.value == "tomar llave oxidada"
        await pilot.press("down")
        assert command.value == ""

    run(steps)


def test_help_floats_over_the_game():
    async def steps(app, pilot):
        before = story(app)
        await pilot.press("f1")
        await pilot.pause()
        assert isinstance(app.screen, Help)
        window = app.screen.query_one("#floating")
        assert (window.border_title, window.border_subtitle) == ("Ayuda", "Cualquier tecla: volver")
        said = str(app.screen.query_one("#floating Static").render())
        assert said.startswith("Palabras que se entienden aquí:\natravesar, cruzar, tomar, ")
        assert ", norte, sur, este, oeste.\n\n  f1  Ayuda\n  ^s  Guardar\n" in said
        assert "Depurar" not in said
        await pilot.press("down")  # it all fits: nothing to read further down
        await pilot.pause()
        assert not isinstance(app.screen, Help)
        assert story(app) == before
        assert app.game.session.state.turn_number == 0
        await pilot.press("f1")
        await pilot.pause()
        await pilot.click("#floating")
        await pilot.pause()
        assert not isinstance(app.screen, Help)

    run(steps)


def test_help_is_read_with_the_arrows_in_a_small_terminal():
    async def steps(app, pilot):
        await pilot.press("f1")
        await pilot.pause()
        window = app.screen.query_one("#floating")
        seen = []
        for key in ("down", "pagedown", "up", "pageup"):
            await pilot.press(key)
            await pilot.pause()
            seen.append(window.scroll_y)
        page = window.size.height
        assert seen == [1, 1 + page, page, 0]
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, Help)

    run(steps, size=(60, 10))


def test_help_is_one_more_text_in_the_original_mode():
    async def steps(app, pilot):
        await pilot.press("f1")
        await pilot.pause()
        said = story(app)[-1]
        assert said.startswith("Palabras que se entienden aquí:\natravesar, cruzar, tomar, ")
        assert said.endswith(", norte, sur, este, oeste.")

    run(steps, original=True)


def test_the_credits_go_before_everything_and_only_once(tmp_path):
    world = tmp_path / "world"
    shutil.copytree(DEMO, world)
    with (world / "world.yaml").open("a", encoding="utf-8") as config:
        config.write("\ncredits: |\n  By Ana.\n")

    async def steps(app, pilot):
        assert isinstance(app.screen, Reader)
        assert str(app.screen.query_one("#heading").render()) == "Créditos"
        assert on_paper(app) == "By Ana."
        assert app.said == []  # the title waits, and so does its sound
        await pilot.press("x")
        await pilot.pause()
        assert isinstance(app.screen, Title)
        assert app.said == ["a"]
        await pilot.press("x")
        await pilot.pause(0.3)
        assert len(app.screen_stack) == 1
        app.action_new_game()
        await pilot.pause()
        assert isinstance(app.screen, Title)

    run(steps, TITLES, titles=True, start=lambda: Game(world, seed=1))


def test_the_debug_panel_tells_what_the_engine_says():
    async def steps(app, pilot):
        debug = app.query_one("#debug")
        assert not debug.display
        await order(app, pilot, "tomar llave", "norte", "abrir puerta con llave")
        await pilot.press("f3")
        assert debug.display
        first, last = text(app, "#debug").split("\n")[:2]
        assert first == "episode-01 · 3 · candado_abierto=True"
        assert last.startswith("turn_ended {")
        await pilot.press("f3")
        assert not debug.display

    run(steps)


def test_the_themes_go_round():
    async def steps(app, pilot):
        seen = [app.theme]
        for _ in range(3):
            await pilot.press("f4")
            seen.append(app.theme)
        assert seen == ["game", "textual-dark", "textual-light", "game"]

    run(steps)


def test_muting():
    async def steps(app, pilot):
        await pilot.press("f5")
        assert app.speaker.muted
        await pilot.press("f5")
        assert not app.speaker.muted
        await pilot.pause()
        assert notices(app) == ["Sin sonido", "Con sonido"]

    run(steps, player=["play"])


def test_muting_what_cannot_sound():
    async def steps(app, pilot):
        await pilot.press("f5")
        await pilot.pause()
        assert notices(app) == [
            "No hay ningún programa que reproduzca sonidos"
        ]

    run(steps)


TITLES = Skin(
    sounds={"a": [{"hz": 9}]},
    titles={"episode-01": [
        {"text": "One", "play": "a", "seconds": 60}, {"text": "Two", "seconds": 0.05},
    ]},
)


def test_the_title_goes_on_with_a_key_and_by_itself():
    async def steps(app, pilot):
        assert isinstance(app.screen, Title)
        app.action_new_game()  # not while a title is on
        app.action_help()
        assert isinstance(app.screen, Title)
        assert str(app.screen.query_one("#page").render()) == "One"
        assert str(app.screen.query_one("#hint").render()) == "Pulse una tecla"
        assert app.said == ["a"]
        await pilot.press("ctrl+n")  # not while the title is on
        await pilot.press("x")
        await pilot.pause(0.3)
        assert not isinstance(app.screen, Title)

    run(steps, TITLES, titles=True)


def test_the_title_goes_on_with_the_mouse():
    async def steps(app, pilot):
        await pilot.click("#page")
        await pilot.click("#page")
        await pilot.pause()
        assert not isinstance(app.screen, Title)

    pages = [{"text": text, "seconds": 60} for text in ("One", "Two")]
    run(steps, Skin(titles={"episode-01": pages}), titles=True)


def test_each_page_is_turned_once():
    async def steps(app, pilot):
        title = app.screen
        title._turn(0)  # a timer that arrives late
        assert title._page == 0

    run(steps, TITLES, titles=True)


LETTER = "\n".join(f"line {n}" for n in range(50))


@pytest.fixture
def letter(monkeypatch):
    monkeypatch.setattr(
        Game, "opening", Turn((Line("episode_started", f"{LETTER}\n\nGood day."),)),
        raising=False,
    )
    monkeypatch.setattr(Game, "__setattr__", lambda self, name, value: (
        None if name == "opening" else object.__setattr__(self, name, value)
    ))
    monkeypatch.setattr(module, "TYPING_PACE", 3600)  # typed by hand


def on_paper(app):
    return str(app.screen.query_one("#text", Static).render())


def lines(first, last):
    return "\n".join(f"line {n}" for n in range(first, last))


INTRODUCED = TITLES.model_copy(update={"introduction": True})


def test_an_introduction_is_typed_page_by_page(letter):
    async def steps(app, pilot):
        reader = app.screen_stack[1]
        assert isinstance(app.screen, Title)
        reader._type()  # waits for the title to go
        assert reader._typed == 0
        await pilot.press("x")
        await pilot.pause(0.3)
        assert app.screen is reader and isinstance(reader, Reader)
        app.action_help()  # nothing of the game answers yet
        assert on_paper(app) == ""
        reader._type()
        assert on_paper(app) == "line"
        reader._type()
        assert on_paper(app) == "line 0\nl"
        reader.on_resize(events.Resize(app.size, app.size))  # the same size again
        assert reader._typed == 8
        await pilot.press("space")
        assert on_paper(app) == lines(0, 37)
        reader._type()  # nothing left to type
        assert on_paper(app) == lines(0, 37)
        await pilot.click("#text")
        assert on_paper(app) == ""
        await pilot.press("x")
        assert on_paper(app) == f"{lines(37, 50)}\n\nGood day."
        await pilot.press("x")
        await pilot.pause()
        assert story(app) == ["Good day."]
        await order(app, pilot, "norte")
        assert story(app)[-1] == "Entras en Pasillo."

    run(steps, INTRODUCED, titles=True)


def test_an_introduction_can_be_skipped_and_fits_another_size(letter):
    async def steps(app, pilot):
        await pilot.resize_terminal(80, 24)
        await pilot.pause(0.1)
        assert on_paper(app) == ""
        await pilot.press("x", "x", "x")
        assert on_paper(app) == lines(21, 42)
        await pilot.resize_terminal(80, 13)
        await pilot.pause(0.1)
        assert on_paper(app) == lines(20, 30)
        await pilot.press("escape")
        await pilot.pause()
        assert story(app) == ["Good day."]

    run(steps, INTRODUCED)


def in_sight(app):
    """The story as it is seen: without what has the colour of the ground."""
    seen = []
    for line in app.query(".line"):
        text = line.render()
        hidden = [
            span.start for span in text.spans
            if getattr(span.style, "foreground", None) is not None
            and span.style.foreground == span.style.background
        ]
        seen.append(str(text)[:min(hidden, default=None)])
    return seen


TYPED = Skin(typed=True, styles={"episode_started": "underline"})


def test_the_story_is_typed(monkeypatch):
    monkeypatch.setattr(module, "TYPING_PACE", 3600)  # typed by hand

    async def steps(app, pilot):
        opening = story(app)
        assert opening[1] == "Entras en Celda."  # it has its place from the start
        assert in_sight(app) == ["", ""]
        app._type()
        app._type()
        assert in_sight(app) == [opening[0][:8], ""]
        app.push_screen(Reader("", "a letter", ""))
        app._type()  # waits for what covers it
        app.pop_screen()
        assert in_sight(app) == [opening[0][:8], ""]
        await order(app, pilot, "")  # Enter shows the rest
        assert in_sight(app) == opening
        app._type()  # nothing left
        await order(app, pilot, "norte")
        assert in_sight(app)[2:] == ["> norte", ""]
        for _ in range(5):
            app._type()
        assert in_sight(app)[-1] == "Entras en Pasillo."
        for key in ("f4", "ctrl+n"):
            await order(app, pilot, "sur")
            assert in_sight(app)[-1] == ""
            await pilot.press(key)
            await pilot.pause()
            assert in_sight(app)[0] == (opening[0] if key != "ctrl+n" else "")
            assert len(app._untyped) == (0 if key != "ctrl+n" else 2)

    run(steps, TYPED)


def test_the_panels_do_not_get_ahead_of_what_is_typed(monkeypatch):
    monkeypatch.setattr(module, "TYPING_PACE", 3600)

    async def steps(app, pilot):
        await order(app, pilot, "mirar")
        assert text(app, "#panel-things") == "nada visto aún"
        while app._untyped:
            assert text(app, "#panel-things") == "nada visto aún"
            app._type()
        assert text(app, "#panel-things") == "Llave oxidada"

    run(steps, TYPED)


def test_the_map(monkeypatch):
    monkeypatch.setattr(module, "TYPING_PACE", 3600)

    async def steps(app, pilot):
        await order(app, pilot, "norte", "mirar", "oeste")
        await pilot.press("f6")
        await pilot.pause(0.1)
        assert isinstance(app.screen, Map)
        assert not app._untyped
        app.action_map()  # only one
        drawn = app.screen.query_one("#atlas Static", Static).render()
        assert str(drawn).splitlines()[1].startswith("║Cocina")
        assert len([s for s in drawn.spans if "bold" in str(s.style) or s.style.bold]) == 3
        window = app.screen.query_one("#atlas", ScrollableContainer)
        assert window.scroll_offset == (0, 0)
        seen = []
        for key in ("right", "down", "left", "up", "pagedown", "pageup"):
            await pilot.press(key)
            await pilot.pause(0.05)
            seen.append(tuple(window.scroll_offset))
        assert seen == [(8, 0), (8, 3), (0, 3), (0, 0), (0, window.max_scroll_y), (0, 0)]
        await pilot.press("f6")
        await pilot.pause()
        assert len(app.screen_stack) == 1

    run(steps, TYPED, size=(40, 10))


def test_what_was_read_is_kept_with_the_game(tmp_path):
    notes = tmp_path / "notes.json"

    def start():
        return Game(DEMO, seed=1, saves=tmp_path / "saves.db")

    async def first(app, pilot):
        await order(app, pilot, "norte", "mirar", "guardar")
        assert notes.exists()

    async def second(app, pilot):
        await order(app, pilot, "cargar")
        assert text(app, "#panel-exits") == "sur → Celda\neste → ?\noeste → ?"

    async def without(app, pilot):
        await order(app, pilot, "cargar")
        assert text(app, "#panel-exits") == ""

    run(first, game=start(), notes=notes)
    run(second, game=start(), notes=notes)
    run(without, game=start())


SAID = "Estás en Celda.\nHúmeda.\nVes:\nLlave oxidada\nNorte\nNada más."


@pytest.fixture
def said(monkeypatch):
    play = Game.play
    monkeypatch.setattr(Game, "play", lambda game, command: (
        play(game, command) and Turn((Line("action_output", SAID),))
    ))


def test_a_text_is_laid_out_by_its_parts(said):
    async def steps(app, pilot):
        await order(app, pilot, "mirar")
        assert story(app)[-1] == (
            "Estás en Celda.\n\nHúmeda.\n\n"
            "Ves:\n  - Llave oxidada\n  - Norte\n\nNada más."
        )
        shown = list(app.query(module.Paragraph))[-1].dress(app.skin)
        assert [
            (shown.plain[span.start:span.end], str(span.style))
            for span in shown.spans if str(span.style) != "none"
        ] == [
            ("Celda", "bold"), ("Ves:", "red"),
            ("Llave oxidada", "green"), ("Norte", "blue"),
        ]

    run(steps, Skin(item="  - ", spaced=True, styles={
        "list": "red", "thing": "green", "way": "blue"
    }))


def test_a_way_not_walked_yet_looks_like_one_more_thing(said):
    """Its colour would give away the secret ones."""
    skin = Skin(exits="visited", styles={"thing": "green", "way": "blue"})

    async def steps(app, pilot):
        def colours():
            shown = list(app.query(module.Paragraph))[-1].dress(app.skin)
            return {
                shown.plain[span.start:span.end]: str(span.style) for span in shown.spans
            }

        await order(app, pilot, "mirar")
        assert colours()["Norte"] == colours()["Llave oxidada"] == "green"
        await order(app, pilot, "norte", "sur", "mirar")
        assert colours()["Norte"] == "blue"

    run(steps, skin)


def test_without_a_layout_a_text_is_as_told(said):
    async def steps(app, pilot):
        await order(app, pilot, "mirar")
        assert story(app)[-1] == SAID

    run(steps)


def test_the_original_mode_and_back(said):
    skin = Skin(
        item="- ", spaced=True, counters={"Llaves": "llaves"},
        original={"prompt": "$", "bar": False, "paper": True, "columns": 60},
    )

    async def steps(app, pilot):
        def on():
            return [
                name for name in ("#top", "#bar", "#side", "#prompt", "Footer", "#bottom")
                if app.query_one(name).display
            ]

        await order(app, pilot, "mirar")
        assert on() == ["#top", "#prompt", "#bottom"]
        assert app.theme == "game-original"
        assert app.query_one("#command").placeholder == ""
        assert app.query_one("#middle").region.width == 60
        assert app.query_one("#middle").region.x == 30
        assert story(app)[-2:] == ["$ mirar", SAID]
        assert set(text(app, "#top")) == set("▄▟▙▗▖")
        assert set(text(app, "#left")) == set("█▐▟▜\n")
        assert app.query_one("#left").region.x == 30
        assert app.query_one("#right").region.right == 90
        await pilot.press("f6")
        await pilot.press("f2")
        assert len(app.screen_stack) == 1 and "#side" not in on()
        await pilot.press("f7")
        await pilot.pause()
        assert on() == ["#bar", "#side", "Footer"]
        assert app.theme == "game"
        assert app.query_one("#command").placeholder == "¿Qué hace?"
        assert app.query_one("#middle").region.width == 120
        assert story(app)[-2] == "> mirar"
        assert "- Norte" in story(app)[-1]
        assert text(app, "#panel-things") == "Llave oxidada"
        await pilot.press("f4", "f7")
        await pilot.pause()
        assert app.theme == "game-original"
        app.push_screen(Reader("", "a letter", ""))
        app.action_mode()  # not while something is on
        assert app.theme == "game-original"

    run(steps, skin, original=True)


def test_in_the_original_mode_an_introduction_is_not_typed(letter):
    async def steps(app, pilot):
        assert on_paper(app) == lines(0, 37)
        await pilot.press("x")
        assert on_paper(app) == f"{lines(37, 50)}\n\nGood day."

    run(steps, INTRODUCED, original=True)


def test_the_end_is_typed_in_its_order(monkeypatch):
    monkeypatch.setattr(module, "TYPING_PACE", 3600)

    async def steps(app, pilot):
        await order(app, pilot, *WALK)
        assert in_sight(app)[-4:] == ["", "", "", ""]
        while app._untyped:
            app._type()
        assert in_sight(app)[-1] == (
            "La partida ha terminado: Ctrl+L carga la guardada, Ctrl+N empieza otra, Ctrl+Q sale."
        )
        assert in_sight(app) == story(app)

    run(steps, TYPED)


def test_a_new_episode_shows_its_title():
    async def steps(app, pilot):
        from fortress_engine.events.event_types import EPISODE_STARTED, EngineEvent

        play = app.game.session.orchestrator.execute_turn

        def next_episode(order):
            play(order)
            app.game.session.event_bus.emit(EngineEvent.create(EPISODE_STARTED, 0, {}))

        app.game.session.orchestrator.execute_turn = next_episode
        app._titles = True
        await order(app, pilot, "mirar")
        assert isinstance(app.screen, Title)

    run(steps, TITLES)


def test_the_command_line(monkeypatch, tmp_path, capsys):
    seen = []
    monkeypatch.setattr(FortressApp, "run", lambda self: seen.append(self))
    monkeypatch.setattr(module, "find_player", lambda: ["play"])
    monkeypatch.setattr(module, "way_to_draw", lambda: "tgp")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    main([str(DEMO)])
    main([str(DEMO), "--mute", "--no-titles", "--seed", "3", "--pictures", "none",
          "--saves", str(tmp_path / "x.db")])
    assert [a.speaker.can_play for a in seen] == [True, False]
    assert [a._titles for a in seen] == [True, False]
    assert seen[0].skin == load_skin("demo_5rooms")
    assert seen[1].game.session.state.chance == "3"
    assert [a.backdrop.way for a in seen] == ["tgp", "none"]
    assert saves_of("demo-5rooms") == tmp_path / ".local/share/fortress-tui/demo-5rooms.db"
    assert saves_of("demo-5rooms").parent.is_dir()
    fetched = []

    def find(name, shelf, again):
        fetched.append((name, shelf, again))
        if name == "cove":
            raise LibraryError("no cove")
        return DEMO if name == "demo" else Path(name)

    monkeypatch.setattr(module, "find", find)
    main(["demo", "--update"])
    assert seen[-1].game.world_id == seen[0].game.world_id
    with pytest.raises(SystemExit, match="^fortress-tui: no cove$"):
        main(["cove"])
    shelf = tmp_path / ".local/share/fortress-tui/games"
    assert fetched == [("demo", shelf, True), ("cove", shelf, False)]
    with pytest.raises(SystemExit, match=r"^fortress-tui: world\.yaml not found at "):
        main([str(tmp_path)])
    with pytest.raises(SystemExit, match="^fortress-tui: .*No such file"):
        main([str(DEMO), "--skin", str(tmp_path / "none.yaml")])


def test_it_runs_as_a_module(monkeypatch):
    called = []
    monkeypatch.setattr(module, "main", lambda: called.append(True))
    runpy.run_module("fortress_tui", run_name="__main__")
    assert called == [True]


def test_the_keys_that_save_and_load(tmp_path):
    def start():
        return Game(DEMO, seed=1, saves=tmp_path / "saves.db")

    async def steps(app, pilot):
        await order(app, pilot, *WALK[:2])
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert story(app)[-1] == "Partida guardada en la ranura 1."
        await order(app, pilot, *WALK[2:])
        assert app.query_one("#command").disabled
        texts = len(story(app))
        await pilot.press("ctrl+s")  # nothing to keep once it is over
        await pilot.pause()
        assert len(story(app)) == texts
        await pilot.press("ctrl+l")
        await pilot.pause()
        assert story(app)[-2:] == ["Partida cargada de la ranura 1.", "Entras en Pasillo."]
        assert text(app, "#panel-place") == "Pasillo"
        assert app.query_one("#command").has_focus
        await order(app, pilot, "sur")
        assert text(app, "#panel-place") == "Celda"
        await pilot.press("f6")
        app.action_save()  # not from the map
        app.action_load()
        await pilot.pause()
        assert isinstance(app.screen, Map)

    run(steps, start=start, notes=tmp_path / "notes.json")


@pytest.fixture
def kept(tmp_path):
    """Start a game when two of it are kept, the last one in slot 2."""
    path = tmp_path / "saves.db"
    game = Game(DEMO, seed=1, saves=path)
    game.play("guardar 1")
    for command in WALK[:2]:
        game.play(command)
    game.play("guardar 2")
    return lambda: Game(DEMO, seed=1, saves=path)


def offered(app):
    choices = app.screen.query_one(OptionList)
    return [str(choices.get_option_at_index(n).prompt) for n in range(choices.option_count)]


def test_a_game_kept_is_offered_before_starting(kept):
    async def steps(app, pilot):
        assert isinstance(app.screen, Saves)
        window = app.screen.query_one("#floating")
        assert window.border_title == "Partidas guardadas"
        assert window.border_subtitle == "↑ ↓ Intro: elegir  ·  Esc: empezar"
        last, first, start = offered(app)
        when = r"\d{4}-\d\d-\d\d \d\d:\d\d"
        name = re.escape(app.game.saved[0].episode)
        assert re.fullmatch(rf"{name}  ·  turno 2  ·  {when}  ·  ranura 2", last)
        assert re.fullmatch(rf"{name}  ·  turno 0  ·  {when}  ·  ranura 1", first)
        assert start == "Empezar desde el principio"
        await pilot.press("enter")
        await pilot.pause()
        assert len(app.screen_stack) == 1  # neither title nor introduction
        assert story(app) == ["Partida cargada de la ranura 2.", "Entras en Pasillo."]
        assert text(app, "#panel-place") == "Pasillo"
        assert app.query_one("#command").has_focus
        app.action_new_game()  # that is not asked again
        await pilot.pause()
        assert isinstance(app.screen, Title)
        assert text(app, "#panel-place") == "Celda"

    run(steps, TITLES, titles=True, start=kept)


@pytest.mark.parametrize("keys", [["escape"], ["up", "enter"]])
def test_a_game_kept_may_be_left_there(kept, keys):
    async def steps(app, pilot):
        await pilot.press(*keys)
        await pilot.pause()
        assert isinstance(app.screen, Title)
        assert text(app, "#panel-place") == "Celda"
        assert [save.slot for save in app.game.saved] == ["2", "1"]

    run(steps, TITLES, titles=True, start=kept)


def test_a_game_kept_that_does_not_open_leaves_the_beginning(kept, monkeypatch):
    async def steps(app, pilot):
        before = story(app)
        monkeypatch.setattr(app.game.session.orchestrator._save_system, "load",
                            lambda slot, state: None)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, Title)
        assert story(app)[:-1] == before
        assert story(app)[-1] == "No hay partida guardada en la ranura 2."

    run(steps, TITLES, titles=True, start=kept)


def test_a_game_of_another_version_is_told_but_cannot_be_chosen(kept, monkeypatch):
    old = Saved("2", "Uno", 7, datetime(2026, 1, 2, 3, 4), False)
    monkeypatch.setattr(Game, "saved", [old])

    async def steps(app, pilot):
        assert offered(app) == [
            "Uno  ·  turno 7  ·  2026-01-02 03:04  ·  ranura 2"
            "  (de otra versión, no puede seguir)",
            "Empezar desde el principio",
        ]
        await pilot.press("enter")  # the only one that can be
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert text(app, "#panel-place") == "Celda"

    run(steps, start=kept)


@pytest.fixture
def illustrated(tmp_path):
    """The cell has a picture with its key and another without it."""
    for name in ("with", "without"):
        Image.new("RGB", (40, 20)).save(tmp_path / f"{name}.png")
    return Skin(pictures={"episode-01": {"celda": [
        {"file": tmp_path / "with.png", "seen": "llave"},
        {"file": tmp_path / "without.png"},
    ]}})


def shown(app):
    return app.backdrop.path.stem if app.backdrop.path else None


def notices(app):
    return app.noticed


def test_the_picture_follows_what_there_is(illustrated):
    async def steps(app, pilot):
        assert shown(app) == "with"  # from the moment of entering
        assert notices(app) == [app.words["pictures_blocks"]]
        await order(app, pilot, "tomar llave")
        assert shown(app) == "without"
        await order(app, pilot, "norte")
        assert shown(app) is None  # nobody drew it
        await order(app, pilot, "sur")
        assert shown(app) == "without"
        assert len(notices(app)) == 1  # said once
        await pilot.press("f7")
        await pilot.pause()
        assert shown(app) is None
        await pilot.press("f7")
        await pilot.pause()
        assert shown(app) == "without"

    run(steps, illustrated)


def test_nothing_is_seen_in_the_dark(illustrated, monkeypatch):
    monkeypatch.setattr(WorldState, "is_dark", lambda state, place: True)

    async def steps(app, pilot):
        assert shown(app) is None

    run(steps, illustrated)


def test_pictures_stop_and_go_away_with_a_key(illustrated):
    async def steps(app, pilot):
        for state in ((True, "with"), (False, None), (False, "with")):
            await pilot.press("f8")
            await pilot.pause()
            assert (app.backdrop.moving, shown(app)) == state
        assert notices(app) == [
            app.words["pictures_blocks"],
            "Imágenes con movimiento", "Sin imágenes", "Imágenes quietas",
        ]

    run(steps, illustrated)


def test_sixels_have_no_movement_to_choose(illustrated):
    async def steps(app, pilot):
        for name in (None, "with"):
            await pilot.press("f8")
            await pilot.pause()
            assert (app.backdrop.moving, shown(app)) == (False, name)
        assert notices(app) == ["Sin imágenes", "Imágenes quietas"]

    run(steps, illustrated, pictures="sixel")


def test_sixels_are_sent_whole_after_another_screen(illustrated):
    """The other screen was drawn over them."""
    async def steps(app, pilot):
        app.clear_notifications()
        await pilot.pause()
        app.refresh(layout=True)
        await pilot.pause()
        assert app.backdrop._sent
        await pilot.press("f1")
        await pilot.pause()
        assert not app.backdrop._sent
        await pilot.press("escape")
        await pilot.pause()
        assert app.backdrop._sent

    run(steps, illustrated, pictures="sixel")


def test_the_picture_fills_the_window_behind_the_texts(illustrated):
    """Every cell of the window has it, also around and between the texts."""
    async def steps(app, pilot):
        await order(app, pilot, "mirar")
        window = app.query_one("#story").region
        assert window.width == 120 - 32
        plain = app.query_one("#story").background_colors[1].rich_color
        lines = app.screen._compositor.render_strips()
        for y in range(window.y, window.y + 20):
            row = lines[y].crop(0, window.width - 1)  # the last is the bar
            assert row.cell_length == window.width - 1
            grounds = {segment.style.bgcolor for segment in row}
            assert plain not in grounds and None not in grounds, y
        assert "".join(s.text for s in lines[window.y]).startswith("▀La fuga▀")

    run(steps, illustrated)


def test_the_texts_do_not_touch_the_panels():
    async def steps(app, pilot):
        story = app.query_one("#story")
        app._write(Line("system_message", "x " * 300))
        await pilot.pause()
        line = app.query(Paragraph).last()
        assert story.scrollable_content_region.right - line.content_region.right == 2
        await pilot.press("f7")  # as many columns as there were
        await pilot.pause()
        assert story.scrollable_content_region.right - line.content_region.right == 0

    run(steps)


def test_the_picture_moves_only_in_sight(illustrated):
    async def steps(app, pilot):
        turned = []
        app.backdrop.turn = lambda: turned.append(1) or len(turned) == 1
        app._move_picture()
        app._move_picture()
        assert len(turned) == 2
        await pilot.press("f1")
        await pilot.pause()
        app._move_picture()
        assert len(turned) == 2

    run(steps, illustrated)


def test_a_picture_melts_only_in_sight(illustrated):
    async def steps(app, pilot):
        melted = []
        app.backdrop.melt = lambda late: melted.append(1) or len(melted) == 1
        app._melt_picture()
        app._melt_picture()
        assert len(melted) == 2
        await pilot.press("f1")
        await pilot.pause()
        app._melt_picture()
        assert len(melted) == 2

    run(steps, illustrated)


def test_a_picture_that_runs_late_melts_faster(illustrated, monkeypatch):
    async def steps(app, pilot):
        late = []
        app.backdrop.melt = late.append
        clock = [app._melted]
        monkeypatch.setattr(module, "monotonic", lambda: clock[0])
        monkeypatch.setattr(module, "MELTING_PACE", 1)
        for passed in (1, 2, 3, 1):
            clock[0] += passed
            app._melt_picture()
        assert late == [False, False, True, False]

    run(steps, illustrated)


def test_the_window_keeps_its_width_when_the_story_overflows():
    """Another width would have the picture made again."""
    async def steps(app, pilot):
        story = app.query_one("#story")
        before = story.scrollable_content_region.width
        assert story.max_scroll_y == 0
        app._write(Line("system_message", "x\n" * 100))
        await pilot.pause()
        assert story.max_scroll_y > 0
        assert story.scrollable_content_region.width == before

    run(steps)


def test_a_terminal_without_colours_says_so_instead(illustrated):
    async def steps(app, pilot):
        assert shown(app) is None
        await pilot.press("f8")
        await pilot.pause()
        assert notices(app) == ["Esta terminal tiene muy pocos colores para mostrar imágenes."] * 2

    run(steps, illustrated, pictures="none")


def too_dim(app):
    """The letters on the screen with less contrast than what can be read."""
    dim = []
    for strip in app.screen._compositor.render_strips():
        for text, style, _ in strip:
            if any(map(str.isalnum, text)) and style.color and style.bgcolor:
                light, dark = sorted((
                    _light(tuple(colour.get_truecolor())) + .05
                    for colour in (style.color, style.bgcolor)
                ), reverse=True)
                if light / dark < 4.5:
                    dim.append((text.strip(), round(light / dark, 1)))
    return dim


@pytest.mark.parametrize("primary", ["#aa0000", "#c8c8c8"])
def test_every_text_can_be_read(primary):
    """Also on bars darker, or lighter, than the text."""
    async def steps(app, pilot):
        await order(app, pilot, "mirar")
        for _ in range(3):
            assert (app.theme, too_dim(app)) == (app.theme, [])
            await pilot.press("f4")
            await pilot.pause()
        for key, window in (("f1", "#floating"), ("f6", "#heading")):
            await pilot.press(key)
            await pilot.pause()
            shown = app.screen.query_one(window)
            behind = {text for text, _ in too_dim(app)}
            assert not behind & {str(shown.border_subtitle), str(shown.render())}
            await pilot.press("escape")
            await pilot.pause()

    run(steps, Skin(colors={"primary": primary, "background": "#0a0a0a"}))
