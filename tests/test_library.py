"""Games fetched by name."""

import sys
from pathlib import Path

import pytest

from fortress_tui.library import Card, LibraryError, bundled, cards, fetch_all, find


def files(folder):
    return {str(f.relative_to(folder)): f.read_text() for f in folder.rglob("*") if f.is_file()}


@pytest.fixture
def source(pack):
    return pack(**{
        "cave/world.yaml": "one", "cave/tui/skin.yaml": "skin", "cave/LICENSE": "free",
        "cave/tests/test_it.py": "", "cave/docs/a.md": "", "cave/scripts/b.py": "",
        "cavern/world.yaml": "other", "notes/tests/world.yaml": "",
    })


def test_a_game_is_fetched_once_with_only_what_is_played(tmp_path, source, pack):
    shelf = tmp_path / "far" / "shelf"
    kept = find("cave", shelf, source)
    assert kept == shelf / "cave"
    assert files(shelf) == {
        "cave/world.yaml": "one", "cave/tui/skin.yaml": "skin", "cave/LICENSE": "free",
    }
    pack(**{"cave/world.yaml": "two"})
    assert find("cave", shelf, source) == kept
    assert files(kept)["world.yaml"] == "one"
    assert find("cave", shelf, source, again=True) == kept
    assert files(shelf) == {"cave/world.yaml": "two"}  # nothing is left of the old one


def test_a_folder_is_played_where_it_is(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cave").mkdir()
    for name in ("cave", str(tmp_path), "worlds/none", "../cave"):
        assert str(find(name, tmp_path / "shelf", "file:///none")) == name
    assert not (tmp_path / "shelf").exists()


def test_an_unknown_game_tells_which_there_are(tmp_path, source):
    with pytest.raises(LibraryError) as told:
        find("cove", tmp_path / "shelf", source)
    assert str(told.value) == "there is no game 'cove'; there are: cave, cavern"
    assert files(tmp_path / "shelf") == {}


def test_a_failure_leaves_the_game_that_there_was(tmp_path, source):
    shelf = tmp_path / "shelf"
    find("cave", shelf, source)
    broken = tmp_path / "broken"
    broken.write_bytes(b"no")
    for bad in (broken.as_uri(), (tmp_path / "none").as_uri()):
        with pytest.raises(LibraryError, match="^'cave' could not be fetched: "):
            find("cave", shelf, bad, again=True)
    assert files(shelf / "cave")["world.yaml"] == "one"


def test_nothing_is_written_out_of_the_shelf(tmp_path, pack):
    source = pack(**{"cave/world.yaml": "", "cave/../../../out": "bad"})
    with pytest.raises(LibraryError, match="^'cave' could not be fetched: "):
        find("cave", tmp_path / "a" / "shelf", source)
    assert not list(tmp_path.rglob("out"))


def test_every_game_is_fetched_at_once(tmp_path, source, pack):
    shelf = tmp_path / "shelf"
    assert fetch_all(shelf, source) == ["cave", "cavern"]
    assert files(shelf) == {
        "cave/world.yaml": "one", "cave/tui/skin.yaml": "skin", "cave/LICENSE": "free",
        "cavern/world.yaml": "other",
    }
    pack(**{"cave/world.yaml": "two"})
    assert fetch_all(shelf, source) == ["cave"]
    # What is not there any more stays as it was; what is, is replaced whole.
    assert files(shelf) == {"cave/world.yaml": "two", "cavern/world.yaml": "other"}


def test_games_that_cannot_be_fetched_leave_those_that_there_were(tmp_path, source):
    shelf = tmp_path / "shelf"
    fetch_all(shelf, source)
    with pytest.raises(LibraryError, match="^the games could not be fetched: "):
        fetch_all(shelf, (tmp_path / "none").as_uri())
    assert sorted(files(shelf))[0] == "cave/LICENSE"


def world(folder, text):
    folder.mkdir(parents=True)
    (folder / "world.yaml").write_text(text, encoding="utf-8")
    return folder


def test_the_games_of_several_shelves_are_told_by_name(tmp_path):
    mine, theirs = tmp_path / "mine", tmp_path / "theirs"
    cave = world(mine / "cave", "name: The Cave\nlanguage: en\ndescription: |\n  Dark\n  and  deep.\n")
    world(theirs / "cave", "name: An older cave\n")
    attic = world(theirs / "attic", "world_id: attic\n")
    world(theirs / "torn", "name: [\n")
    world(theirs / "list", "- a\n- list\n")
    (theirs / "notes").mkdir()
    (theirs / "a_file").write_text("")
    assert cards(mine, None, tmp_path / "none", theirs) == [
        Card(attic, "attic", "", ""),
        Card(cave, "The Cave", "en", "Dark and deep."),
    ]
    assert cards() == []


def test_the_games_that_come_with_the_program(tmp_path, monkeypatch):
    monkeypatch.delenv("FORTRESS_TUI_GAMES", raising=False)
    assert bundled() is None
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert bundled() == tmp_path / "games"
    monkeypatch.setenv("FORTRESS_TUI_GAMES", "/somewhere/else")
    assert bundled() == Path("/somewhere/else")
