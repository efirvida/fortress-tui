"""Games fetched by name."""

import io
import tarfile

import pytest

from fortress_tui.library import LibraryError, find


@pytest.fixture
def pack(tmp_path):
    """Write a repository of games and return its address."""
    def write(**files):
        path = tmp_path / "games.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name, text in {"README.md": "", **files}.items():
                member = tarfile.TarInfo(f"games-main/{name}")
                member.size = len(text)
                archive.addfile(member, io.BytesIO(text.encode()))
        return path.as_uri()
    return write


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
