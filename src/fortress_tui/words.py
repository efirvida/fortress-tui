"""Help while typing: earlier commands and the words the world understands."""

from __future__ import annotations

from collections.abc import Iterable

from fortress_engine.entities.loader import Vocabulary

from fortress_tui.scene import Scene


class History:
    """The commands given, to walk through them with the arrows."""

    def __init__(self) -> None:
        self._given: list[str] = []
        self._at = 0
        self._draft = ""

    def add(self, command: str) -> None:
        """Remember *command*, once if it is the same again."""
        if self._given[-1:] != [command]:
            self._given.append(command)
        self._at = len(self._given)

    def back(self, typed: str) -> str:
        """Return the command before; *typed* is kept if it was a new one."""
        if self._at == len(self._given):
            self._draft = typed
        self._at = max(self._at - 1, 0)
        return self._given[self._at] if self._given else typed

    def forward(self, typed: str) -> str:
        """Return the command after, or what was being typed."""
        if self._at == len(self._given):
            return typed
        self._at += 1
        return (
            self._given[self._at] if self._at < len(self._given) else self._draft
        )


def openings(vocabulary: Vocabulary | None) -> list[str]:
    """Return every word a command may start with, those of the world first."""
    if vocabulary is None:
        return []
    groups = (
        *vocabulary.verbs.values(),
        *vocabulary.system_commands.values(),
        *(
            (name, *others) for name, others in vocabulary.directions.items()
        ),
    )
    return list(dict.fromkeys(
        word for group in groups for word in group if len(word) > 2
    ))


def names_in(scene: Scene, panels: Iterable[str]) -> list[str]:
    """Return the names the player can read in the *panels* shown."""
    shown = {
        "things": scene.things,
        "carried": scene.carried,
        "exits": tuple(way.name for way in scene.exits),
    }
    return [name for panel in panels for name in shown.get(panel, ())]


def complete(typed: str, first: list[str], names: list[str]) -> str | None:
    """Return *typed* finished: a verb if it is one word, then a name."""
    start, space, last = typed.rpartition(" ")
    if not last:
        return None
    for word in names if space else first:
        if word.lower().startswith(last.lower()) and len(word) > len(last):
            return f"{start}{space}{last}{word[len(last):].lower()}"
    return None
