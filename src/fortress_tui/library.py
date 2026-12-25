"""The games that can be fetched by name, and those already here."""

from __future__ import annotations

import io
import re
import shutil
import tarfile
import tempfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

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
        with urlopen(source, timeout=PATIENCE) as answer:
            packed = io.BytesIO(answer.read())
        kept.parent.mkdir(parents=True, exist_ok=True)
        with (
            tarfile.open(fileobj=packed, mode="r:gz") as archive,
            tempfile.TemporaryDirectory(dir=kept.parent) as folder,
        ):
            games = set()
            for member in archive:
                # First goes the folder of the repository, then that of the game.
                _, game, *rest = [*member.name.split("/"), "", ""][:3]
                if rest == ["world.yaml"]:
                    games.add(game)
                if game == name and rest[0] not in APART:
                    archive.extract(member, folder, filter="data")
            if name not in games:
                raise LibraryError(
                    f"there is no game {name!r}; there are: {', '.join(sorted(games))}"
                )
            (found,) = Path(folder).glob(f"*/{name}")
            shutil.rmtree(kept, ignore_errors=True)
            found.rename(kept)
    except (OSError, URLError, tarfile.TarError) as exc:
        raise LibraryError(f"{name!r} could not be fetched: {exc}") from exc
