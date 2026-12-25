"""Skins: the bundled ones are right, and a wrong one says what is wrong."""

import re
from pathlib import Path

import pytest

import fortress_tui
from fortress_tui.i18n import CATALOG, labels
from fortress_tui.skin import Skin, SkinError, load_skin

BUNDLED = sorted((Path(fortress_tui.__file__).parent / "skins").glob("*.yaml"))


@pytest.mark.parametrize("file", BUNDLED, ids=lambda f: f.stem)
def test_bundled_skins_are_right(file):
    assert load_skin(file.stem) == load_skin("anything", file)


def test_a_world_without_skin_has_the_plain_one():
    assert load_skin("nobody_knows") == Skin()


def test_an_empty_skin_is_the_plain_one(tmp_path):
    (tmp_path / "s.yaml").write_text("", encoding="utf-8")
    assert load_skin("x", tmp_path / "s.yaml") == Skin()


@pytest.mark.parametrize("text, why", [
    ("colours: {}", "Extra inputs are not permitted"),
    ("colors: {primary: nocolor}", "failed to parse 'nocolor' as a color"),
    ("labels: {nose: x}", "unknown label 'nose'"),
    ("styles: {boom: red}", "styles: unknown event 'boom'"),
    ("styles: {game_over: not-a-style}", "not-a-style"),
    ("cues: [{event: boom, play: a}]", "cues: unknown event 'boom'"),
    ("cues: [{event: game_over, play: a}]", "unknown sound 'a'"),
    ("titles: {e: [{text: x, play: a}]}", "unknown sound 'a'"),
    ("sounds: {a: [{sound: b}]}", "unknown sound 'b'"),
    ("sounds: {a: [{sound: b}], b: [{sound: a}]}", "sound 'a' plays itself"),
    ("sounds: {a: [{ms: 3}]}", "a step has one of hz, glide, noise, wave or sound"),
    ("sounds: {a: [{hz: 3, noise: [1, 2]}]}", "a step has one of"),
    ("sounds: {a: [{glide: [1, 9, -1]}]}", "the step of a glide must lead to its end"),
    ("sounds: {a: [{glide: [1, 9, 0]}]}", "the step of a glide must lead to its end"),
    ("sounds: {a: [{wave: [1, 0, 1]}]}", "the length of a wave cannot be 0"),
    ("- a list", "Input should be a valid dictionary"),
    ("pictures: {e: {p: none.png}}", "there is no picture '"),
    ("pictures: {e: 3}", "has no attribute 'items'"),
    ("a: [", "while parsing"),
])
def test_a_wrong_skin_says_why(tmp_path, text, why):
    file = tmp_path / "s.yaml"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(SkinError, match=f"(?s)^{re.escape(str(file))}: .*{re.escape(why)}"):
        load_skin("x", file)


def test_a_skin_that_is_not_there_says_so(tmp_path):
    with pytest.raises(SkinError, match="No such file"):
        load_skin("x", tmp_path / "none.yaml")


def test_styles_and_ways_have_defaults_a_skin_replaces():
    plain = Skin()
    own = Skin(styles={"command": "red"}, compass={"up": (0, -2), "north": (1, 0)})
    assert (plain.style_of("command"), own.style_of("command")) == ("bold cyan", "red")
    assert plain.style_of("action_output") == ""
    assert (plain.way("Norte"), plain.way("up")) == ((0, -1), None)
    assert (own.way("up"), own.way("north"), own.way("sur")) == ((0, -2), (1, 0), (0, 1))


def test_every_language_says_everything():
    for known in CATALOG.values():
        assert known.keys() == CATALOG["en"].keys()


def test_labels_follow_the_world_then_the_skin():
    assert labels("es")["exits"] == "Salidas"
    assert labels("ES-cu")["exits"] == "Salidas"
    assert labels("fr")["exits"] == "Exits"
    assert labels("es", {"exits": "Puertas"})["exits"] == "Puertas"


def test_a_skin_may_call_the_panels_its_own_way(tmp_path):
    file = tmp_path / "skin.yaml"
    file.write_text("labels: {carried: Bag, exits: Ways}")
    assert load_skin("x", file).labels == {"carried": "Bag", "exits": "Ways"}


def test_pictures_are_in_the_folder_of_the_skin(tmp_path):
    (tmp_path / "a.png").touch()
    file = tmp_path / "s.yaml"
    file.write_text(
        "pictures: {e: {p: a.png, q: [{file: a.png, seen: cat}, {file: a.png}]}}\n"
        "original: {bar: false}",
        encoding="utf-8",
    )
    skin = load_skin("x", file)
    places = skin.pictures["e"]
    assert [(d.file, d.seen) for d in places["p"]] == [(tmp_path / "a.png", None)]
    assert [(d.file, d.seen) for d in places["q"]] == [
        (tmp_path / "a.png", "cat"), (tmp_path / "a.png", None),
    ]
    assert skin.as_original().pictures == {}


def test_a_world_brings_its_own_skin(tmp_path):
    own = tmp_path / "tui" / "skin.yaml"
    assert load_skin("demo_5rooms", None, tmp_path) == load_skin("demo_5rooms")
    own.parent.mkdir()
    own.write_text("prompt: '$'", encoding="utf-8")
    assert load_skin("demo_5rooms", None, tmp_path) == Skin(prompt="$")
    other = tmp_path / "other.yaml"
    other.write_text("prompt: '%'", encoding="utf-8")
    assert load_skin("demo_5rooms", other, tmp_path) == Skin(prompt="%")
