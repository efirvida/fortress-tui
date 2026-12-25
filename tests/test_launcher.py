"""Choosing a game, and opening a window to play in when there is none."""

import asyncio
import subprocess
import sys

import pytest
from textual.widgets import OptionList, Static

from fortress_tui import launcher
from fortress_tui.launcher import Library, in_a_window
from fortress_tui.library import Card

CAVE = "name: The Cave\nlanguage: en\ndescription: Dark and deep.\n"
ATTIC = "name: El desván\nlanguage: es\n"


@pytest.fixture
def shelf(tmp_path):
    for name, text in (("cave", CAVE), ("attic", ATTIC)):
        (tmp_path / "shelf" / name).mkdir(parents=True)
        (tmp_path / "shelf" / name / "world.yaml").write_text(text, encoding="utf-8")
    return tmp_path / "shelf"


def run(steps, *where, **options):
    """Run *steps* in the library and return what it gave."""

    async def session():
        app = Library(*where, **options)
        app.noticed = []
        app.notify = lambda said, **how: app.noticed.append(said)
        async with app.run_test(size=(110, 30)) as pilot:
            await pilot.pause()
            await steps(app, pilot)
        return app.return_value

    return asyncio.run(session())


def about(app):
    window = app.query_one("#about", Static)
    return window.border_title, str(window.render()), window.border_subtitle


def names(app):
    return [str(option.prompt) for option in app.query_one(OptionList).options]


def test_the_games_are_listed_and_told_about(shelf):
    async def steps(app, pilot):
        assert app.title == "Juegos"
        assert app.query_one("#games").border_title == "Juegos"
        assert str(app.query_one("#tagline", Static).render()) == (
            "Aventuras conversacionales, para jugar escribiendo"
        )
        assert names(app) == ["El desván", "The Cave"]
        assert about(app) == ("El desván", "El desván", "ES")
        await pilot.press("down")
        await pilot.pause()
        assert about(app) == ("The Cave", "Dark and deep.", "EN")

    assert run(steps, shelf, language="es") is None


def test_a_game_is_chosen_with_enter(shelf):
    async def steps(app, pilot):
        await pilot.press("down", "enter")
        assert about(app) == ("The Cave", "Opening The Cave…", "")
        await pilot.pause()

    assert run(steps, shelf) == Card(shelf / "cave", "The Cave", "en", "Dark and deep.")


@pytest.mark.parametrize("key", ["q", "escape", "ctrl+q"])
def test_leaving_gives_no_game(shelf, key):
    async def steps(app, pilot):
        await pilot.press(key)
        await pilot.pause()

    assert run(steps, shelf) is None


def test_the_games_that_come_along_are_there_too(shelf, tmp_path):
    own = tmp_path / "own"
    (own / "cave").mkdir(parents=True)
    (own / "cave" / "world.yaml").write_text("name: An older cave\n")
    (own / "well").mkdir()
    (own / "well" / "world.yaml").write_text("name: The Well\n")

    async def steps(app, pilot):
        assert names(app) == ["El desván", "The Cave", "The Well"]

    run(steps, shelf, own)


def test_with_no_games_they_can_be_fetched(tmp_path, pack):
    source = pack(**{"cave/world.yaml": CAVE, "attic/world.yaml": ATTIC})

    async def steps(app, pilot):
        assert names(app) == []
        assert about(app) == ("", "There are no games here yet. Press U to fetch them.", "")
        app.action_fetch()
        assert about(app) == ("", "Fetching the games…", "")
        await pilot.pause()
        assert names(app) == ["El desván", "The Cave"]
        assert app.noticed == ["Games ready: attic, cave"]
        assert about(app)[0] == "El desván"

    run(steps, tmp_path / "shelf", source=source)


def test_games_that_cannot_be_fetched_say_why(shelf, tmp_path):
    async def steps(app, pilot):
        await pilot.press("u")
        await pilot.pause()
        heading, said, _ = about(app)
        assert (heading, said[:35]) == ("", "the games could not be fetched: <ur")
        assert names(app) == ["El desván", "The Cave"]  # those there were
        assert app.noticed == []

    run(steps, shelf, source=(tmp_path / "none").as_uri())


def test_fetching_asks_the_place_of_the_games_by_default(shelf, monkeypatch):
    asked = []
    monkeypatch.setattr(launcher, "fetch_all", lambda *where: asked.append(where) or [])

    async def steps(app, pilot):
        await pilot.press("u")
        await pilot.pause()

    run(steps, shelf)
    assert asked == [(shelf,)]


# -- A window to play in ----------------------------------------------------


@pytest.fixture
def no_window(monkeypatch):
    """A program opened with a double click where no terminal comes with it."""
    started = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False, raising=False)
    monkeypatch.delenv(launcher.IN_WINDOW, raising=False)
    monkeypatch.setattr(
        subprocess, "Popen", lambda command, env: started.append((command, env[launcher.IN_WINDOW]))
    )
    monkeypatch.setattr(
        launcher.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "konsole" else None
    )
    return started


def test_a_terminal_is_opened_when_there_is_none(no_window, monkeypatch):
    assert in_a_window(None) is True
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert in_a_window(None) is True
    assert no_window == [
        (["/usr/bin/konsole", "-e", sys.executable, "-m", "fortress_tui"], "1"),
        (["/usr/bin/konsole", "-e", sys.executable], "1"),
    ]


def test_without_any_terminal_it_goes_on_as_it_is(no_window, monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    assert in_a_window(None) is False
    assert no_window == []


def test_no_terminal_is_opened_when_it_is_not_needed(no_window, monkeypatch):
    assert in_a_window([]) is False  # called with arguments of its own
    with monkeypatch.context() as patch:
        patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert in_a_window(None) is False
    with monkeypatch.context() as patch:
        patch.setenv(launcher.IN_WINDOW, "1")
        assert in_a_window(None) is False
    for system in ("win32", "darwin"):
        with monkeypatch.context() as patch:
            patch.setattr(sys, "platform", system)
            assert in_a_window(None) is False
    assert no_window == []
