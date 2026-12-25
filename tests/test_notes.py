"""What was read, kept with a saved game."""

from fortress_tui.notes import keep, notes_of, recall
from fortress_tui.scene import Told


def told(*entries):
    known = Told()
    known.add(entries)
    return known


CELL = ("one", "cell", "")
KEY = ("one", "cell", "Key")


def test_each_slot_has_its_own(tmp_path):
    path = notes_of(tmp_path / "game.db")
    assert path == tmp_path / "game.notes.json"
    keep(path, "1", told(CELL))
    keep(path, "2", told(CELL, KEY))
    first, second, none = Told(), Told(), Told()
    recall(path, "1", first)
    recall(path, "2", second)
    recall(path, "3", none)
    assert first.dump() == [list(CELL)]
    assert second.dump() == [list(CELL), list(KEY)]
    assert none.dump() == []
    assert second.places("one") == ["cell"]
    assert second.places("two") == []


def test_wrong_notes_are_none(tmp_path):
    path = tmp_path / "notes.json"
    known = Told()
    for text in ("{", "[]", '{"1": 3}', '{"1": [["a"]]}'):
        path.write_text(text)
        recall(path, "1", known)
    assert known.dump() == []
    keep(tmp_path / "no" / "such", "1", known)  # the game goes on
