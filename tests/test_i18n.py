"""What the interface says, and in which language."""

import locale

import pytest

from fortress_tui.i18n import CATALOG, labels, own_language


def test_every_language_says_everything():
    for language, words in CATALOG.items():
        assert set(words) == set(CATALOG["en"]), language


def test_labels_fall_back_to_english_and_a_skin_has_the_last_word():
    assert labels("es")["place"] == "Lugar"
    assert labels("es-MX")["place"] == "Lugar"
    assert labels("tlh")["place"] == "Place"
    assert labels("es", {"place": "Sitio"})["place"] == "Sitio"


@pytest.mark.parametrize("variables,spoken", [
    ({"LANG": "es_ES.UTF-8"}, "es"),
    ({"LANG": "en_US.UTF-8", "LC_MESSAGES": "es_AR"}, "es"),
    ({"LANG": "es_ES", "LC_MESSAGES": "fr_FR", "LC_ALL": "en_GB.UTF-8"}, "en"),
    ({"LANG": "C"}, "c"),
])
def test_the_system_tells_the_language_of_whoever_plays(monkeypatch, variables, spoken):
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    assert own_language() == spoken


@pytest.mark.parametrize("told,spoken", [(("pt_BR", "UTF-8"), "pt"), ((None, None), "en")])
def test_where_the_system_says_it_otherwise(monkeypatch, told, spoken):
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(locale, "getlocale", lambda: told)
    assert own_language() == spoken
