"""The games that can be fetched by name, and those already here."""

from __future__ import annotations

import io
import os
import re
import shutil
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import yaml

#: Where the games are: a folder each, with what fortress-tui shows of them.
GAMES = "https://codeload.github.com/efirvida/fortress-games/tar.gz/refs/heads/main"
#: What a game has besides what is played.
APART = {"docs", "scripts", "tests"}
#: Seconds without an answer.
PATIENCE = 30


class LibraryError(Exception):
    """The game cannot be fetched; the message says why."""


def find(name: str, shelf: Path, source: str = GAMES, again: bool = False) -> Path:
    """Return the folder of the world called *name*, a folder or a game.

    A game that is not on the *shelf* yet is fetched from *source*; one that is,
    only if asked for it *again*.
    """
    if Path(name).is_dir() or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        return Path(name)
    kept = shelf / name
    if again or not kept.is_dir():
        _fetch(name, kept, source)
    return kept


def _fetch(name: str, kept: Path, source: str) -> None:
    """Bring the game *name* to the folder *kept*, whole or not at all."""
    try:
        games = _unpack(kept.parent, source, {name})
    except (OSError, URLError, tarfile.TarError) as exc:
        raise LibraryError(f"{name!r} could not be fetched: {exc}") from exc
    if name not in games:
        raise LibraryError(
            f"there is no game {name!r}; there are: {', '.join(sorted(games))}"
        )


def fetch_all(shelf: Path, source: str = GAMES) -> list[str]:
    """Bring every game there is to the *shelf*; return their names."""
    try:
        return sorted(_unpack(shelf, source, None))
    except (OSError, URLError, tarfile.TarError) as exc:
        raise LibraryError(f"the games could not be fetched: {exc}") from exc


def _unpack(shelf: Path, source: str, wanted: set[str] | None) -> set[str]:
    """Put on the *shelf* the *wanted* games of *source*, or all; tell which there are.

    Each one replaces the one that was there, once it has come whole.
    """
    with urlopen(source, timeout=PATIENCE) as answer:
        packed = io.BytesIO(answer.read())
    shelf.mkdir(parents=True, exist_ok=True)
    with (
        tarfile.open(fileobj=packed, mode="r:gz") as archive,
        tempfile.TemporaryDirectory(dir=shelf) as folder,
    ):
        games = set()
        for member in archive:
            # First goes the folder of the repository, then that of the game.
            _, game, *rest = [*member.name.split("/"), "", ""][:3]
            if rest == ["world.yaml"]:
                games.add(game)
            if (wanted is None or game in wanted) and rest[0] not in APART:
                archive.extract(member, folder, filter="data")
        for name in sorted(games if wanted is None else games & wanted):
            (found,) = Path(folder).glob(f"*/{name}")
            shutil.rmtree(shelf / name, ignore_errors=True)
            found.rename(shelf / name)
    return games


# ---------------------------------------------------------------------------
# The games to choose from
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Card:
    """What is told of a game before it is chosen."""

    folder: Path
    name: str
    language: str
    description: str


def bundled() -> Path | None:
    """Return the folder of the games that come with the program, if any.

    ``FORTRESS_TUI_GAMES`` names one; a program packed in a single file brings
    its own beside its code.
    """
    named = os.environ.get("FORTRESS_TUI_GAMES")
    if named:
        return Path(named)
    packed = getattr(sys, "_MEIPASS", None)
    return Path(packed) / "games" if packed else None


def cards(*shelves: Path | None) -> list[Card]:
    """Return the games on the *shelves*, by name; the first shelf wins.

    A folder is a game if it has a ``world.yaml`` that can be read.
    """
    found: dict[str, Card] = {}
    for shelf in shelves:
        if shelf is None or not shelf.is_dir():
            continue
        for folder in sorted(shelf.iterdir()):
            card = _card(folder)
            if card is not None:
                found.setdefault(folder.name, card)
    return sorted(found.values(), key=lambda card: card.name.casefold())


def _card(folder: Path) -> Card | None:
    try:
        world = yaml.safe_load((folder / "world.yaml").read_text(encoding="utf-8"))
        return Card(
            folder,
            str(world.get("name") or folder.name),
            str(world.get("language") or ""),
            " ".join(str(world.get("description") or "").split()),
        )
    except (OSError, AttributeError, yaml.YAMLError):
        return None
