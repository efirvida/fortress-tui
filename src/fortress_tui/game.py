"""A game in play: the only module that builds and drives the engine.

It uses the public API of fortress-engine and nothing else.  Knows nothing
about the terminal: a turn goes in as text and comes out as a :class:`Turn`.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from fortress_engine.engine.session import GameSession, build_session
from fortress_engine.entities.loader import EntityLoader
from fortress_engine.events.event_types import (
    EPISODE_STARTED,
    GAME_COMPLETED,
    GAME_OVER,
    SAVES_LISTED,
    EngineEvent,
)
from fortress_engine.persistence.repository import RepositoryError
from fortress_engine.persistence.sqlite_repository import (
    SQLiteWorldStateRepository,
)
from fortress_engine.plugins.factory import PluginNotFoundError


class GameError(Exception):
    """The world cannot be played; the message says why."""


#: Where the engine saves when no slot is named.
SLOT = "1"


@dataclass(frozen=True)
class Line:
    """A text for the player and the type of the event it comes from."""

    kind: str
    text: str


@dataclass(frozen=True)
class Turn:
    """What a command brought about."""

    lines: tuple[Line, ...]
    events: tuple[EngineEvent, ...] = ()


@dataclass(frozen=True)
class Saved:
    """A game that was kept: where, and how far it had gone."""

    slot: str
    episode: str
    turn: int
    when: datetime
    loadable: bool


class Game:
    """A world being played, from its beginning."""

    def __init__(
        self,
        world: str | Path,
        *,
        saves: Path | None = None,
        seed: int | None = None,
        cache: Path | None = None,
    ) -> None:
        """Start the world in the folder *world*.

        *cache* is a folder of one's own where the engine keeps each episode
        as read, so that a large world starts in a moment the next time.
        """
        self._lines: list[Line] = []
        self._events: list[EngineEvent] = []
        self._untold: list[str] = []
        self._ending: EngineEvent | None = None
        try:
            if saves is not None:
                saves.parent.mkdir(parents=True, exist_ok=True)
            self.session: GameSession = build_session(
                world,
                output=self._untold.append,
                repository=SQLiteWorldStateRepository(saves) if saves else None,
                seed=secrets.randbits(32) if seed is None else seed,
                cache=cache,
            )
            self.vocabulary = EntityLoader(str(world)).load_vocabulary()
        except (OSError, ValueError, TypeError, PluginNotFoundError, RepositoryError) as exc:
            raise GameError(str(exc)) from exc
        # Nobody can subscribe until the session exists, and by then the first
        # episode has already been announced: its texts are the opening ones.
        self.opening = Turn(
            tuple(Line(EPISODE_STARTED, text) for text in self._untold)
        )
        self._untold.clear()
        self.session.event_bus.subscribe("*", self._hear)

    @property
    def name(self) -> str:
        """The name of the world."""
        return str(self.session.world_config["name"])

    @property
    def language(self) -> str:
        """The language the world is written in."""
        return str(self.session.world_config["language"])

    @property
    def world_id(self) -> str:
        """The id of the world."""
        return str(self.session.world_config["world_id"])

    @property
    def credits(self) -> str:
        """Whose the game is, if the world says it."""
        return str(self.session.world_config.get("credits", "")).strip()

    @property
    def question(self) -> str:
        """What the world asks for each command with, without its mark."""
        return str(self.session.world_config["prompt"]).strip(" \n>")

    @property
    def episode_id(self) -> str:
        """The episode in play."""
        return self.session.state.current_episode_id

    @property
    def is_over(self) -> bool:
        """Whether there is nothing left to play."""
        return self._ending is not None

    def play(self, command: str) -> Turn:
        """Give *command* to the engine and return what came of it."""
        if self.is_over or not command.strip():
            return Turn(())
        orchestrator = self.session.orchestrator
        orchestrator.execute_turn(command)
        # A death can be undone; leaving and winning end the game.
        if (
            self._ending is not None
            and self._ending.payload.get("reason") == "player_death"
            and orchestrator.can_undo
        ):
            self._ending = None
            orchestrator.offer_undo()
        return self._told()

    def save(self) -> Turn:
        """Keep the game where the world does when no slot is named."""
        if not self.is_over:
            self.session.orchestrator.save_game(SLOT)
        return self._told()

    @property
    def saved(self) -> list[Saved]:
        """The games kept of this world, the last one first."""
        self.session.orchestrator.list_saves()
        kept = [
            Saved(
                str(save["slot"]), str(save["episode_name"]), int(save["turn_number"]),
                datetime.fromisoformat(save["saved_at"]).astimezone(), bool(save["loadable"]),
            )
            for event in self._told().events if event.type == SAVES_LISTED
            for save in event.payload["saves"]
        ]
        return sorted(kept, key=lambda save: (save.when, save.turn), reverse=True)

    def load(self, slot: str = SLOT) -> Turn:
        """Go on with a game kept, even once this one is over."""
        if self.session.orchestrator.load_game(slot):
            self._ending = None
        return self._told()

    def _told(self) -> Turn:
        """Return what has come of the engine since the last time."""
        turn = Turn(tuple(self._lines), tuple(self._events))
        self._lines.clear()
        self._events.clear()
        return turn

    def _hear(self, event: EngineEvent) -> None:
        """Keep *event* and the text the narrator has just made of it."""
        self._lines.extend(Line(event.type, text) for text in self._untold)
        self._untold.clear()
        self._events.append(event)
        if event.type in (GAME_OVER, GAME_COMPLETED):
            self._ending = event
