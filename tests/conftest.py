"""Shared by every test: the bundled world, and a player that only listens."""

import io
import tarfile
from pathlib import Path

import pytest

from fortress_tui.game import Game

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "worlds" / "demo-5rooms"
WALK = (DEMO / "walkthrough.txt").read_text(encoding="utf-8").splitlines()


@pytest.fixture
def game() -> Game:
    return Game(DEMO, seed=1)


@pytest.fixture
def pack(tmp_path):
    """Write a repository of games and return its address."""
    def write(**files):
        path = tmp_path / "games.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name, text in {"README.md": "", **files}.items():
                member = tarfile.TarInfo(f"games-main/{name}")
                member.size = len(text.encode())
                archive.addfile(member, io.BytesIO(text.encode()))
        return path.as_uri()
    return write
