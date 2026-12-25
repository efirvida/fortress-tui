"""What the player has read, kept next to each saved game.

The engine saves the game; this is only so that the map and the panels go on
where they were.  Without it, looking around fills them again.
"""

from __future__ import annotations

import json
from pathlib import Path

from fortress_tui.scene import Told


def notes_of(saves: Path) -> Path:
    """Return where the notes of the games in *saves* are."""
    return saves.with_suffix(".notes.json")


def keep(path: Path, slot: str, told: Told) -> None:
    """Keep *told* with the game in *slot*."""
    try:
        path.write_text(
            json.dumps({**_read(path), slot: told.dump()}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass  # the game itself has been saved


def recall(path: Path, slot: str, told: Told) -> None:
    """Add to *told* what was kept with the game in *slot*."""
    try:
        told.add(_read(path).get(slot, []))
    except (TypeError, ValueError):
        pass  # not written by us


def _read(path: Path) -> dict[str, list[list[str]]]:
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}
