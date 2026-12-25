"""Shared by every test: the bundled world, and a player that only listens."""

from pathlib import Path

import pytest

from fortress_tui.game import Game

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "worlds" / "demo-5rooms"
WALK = (DEMO / "walkthrough.txt").read_text(encoding="utf-8").splitlines()


@pytest.fixture
def game() -> Game:
    return Game(DEMO, seed=1)
