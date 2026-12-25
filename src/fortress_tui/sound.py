"""Sounds: from the notes of a skin to a wave, and from it to the speakers.

The waves are square, as the speaker of an old PC made them.  They are played
by whatever program the system has; without one, the game is silent.
"""

from __future__ import annotations

import io
import math
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from collections.abc import Iterable, Iterator
from pathlib import Path
from queue import SimpleQueue

from fortress_engine.events.event_types import EngineEvent

from fortress_tui.skin import Skin, Step

RATE = 22050
LOUDNESS = 24  # of 127: a square wave is loud
PLAYERS: tuple[tuple[str, ...], ...] = (
    ("pw-play",),
    ("paplay",),
    ("aplay", "-q"),
    ("afplay",),
    ("ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"),
)
Note = tuple[float, float]  # Hz, 0 for silence, and milliseconds


def cues_for(skin: Skin, events: Iterable[EngineEvent]) -> list[str]:
    """Return the sounds *events* ask for, in order."""
    return [
        cue.play
        for event in events
        for cue in skin.cues
        if cue.event == event.type
        and all(_told(event, k) == v for k, v in cue.where.items())
    ]


def _told(event: EngineEvent, key: str) -> object:
    """Return what *event* tells about *key*, or ``None``."""
    value: object = event.payload
    for part in key.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def notes(skin: Skin, name: str, chance: random.Random) -> Iterator[Note]:
    """Yield the notes of the sound *name*."""
    for step in skin.sounds[name]:
        if step.sound is not None:
            for _ in range(step.times):
                yield from notes(skin, step.sound, chance)
            continue
        for hz in _pitches(step, chance):
            yield max(hz + chance.random() * hz * step.jitter, 0), step.ms
            if step.gap:
                yield 0, step.gap


def _pitches(step: Step, chance: random.Random) -> Iterator[float]:
    if step.glide is not None:
        start, end, by = step.glide
        for i in range(int((end - start) / by) + 1):
            yield start + i * by
    elif step.noise is not None:
        for _ in range(step.times):
            yield chance.uniform(*step.noise)
    elif step.wave is not None:
        height, length, less = step.wave
        for i in range(1, step.times + 1):
            yield height * abs(math.sin(i / length)) - chance.random() * less
    else:
        assert step.hz is not None  # the skin was checked
        for _ in range(step.times):
            yield step.hz


def render(skin: Skin, name: str) -> bytes:
    """Return the sound *name* as a WAV file; always the same one."""
    samples = bytearray()
    phase = 0.0
    due = 0.0  # so that notes shorter than a sample still add up
    for hz, ms in notes(skin, name, random.Random(name)):
        due += ms * RATE / 1000
        for _ in range(int(due)):
            phase = (phase + hz / RATE) % 1
            up = LOUDNESS if phase < 0.5 else -LOUDNESS
            samples.append(128 + (up if hz else 0))
        due -= int(due)
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(1)
        out.setframerate(RATE)
        out.writeframes(bytes(samples))
    return file.getvalue()


def find_player() -> list[str] | None:
    """Return the command that plays a file here, or ``None``."""
    if sys.platform == "win32":
        return [
            sys.executable, "-c",
            "import sys, winsound;"
            "winsound.PlaySound(sys.argv[1], winsound.SND_FILENAME)",
        ]
    for command in PLAYERS:
        if shutil.which(command[0]):
            return list(command)
    return None


class Speaker:
    """Plays the sounds of a skin one after another, without making anyone wait."""

    def __init__(self, skin: Skin, player: list[str] | None) -> None:
        self._skin = skin
        self._player = player
        self.muted = player is None
        self._queue: SimpleQueue[str | None] = SimpleQueue()
        self._running: subprocess.Popen[bytes] | None = None
        self._thread: threading.Thread | None = None

    @property
    def can_play(self) -> bool:
        """Whether there is anything to play sounds with."""
        return self._player is not None

    def play(self, names: Iterable[str]) -> None:
        """Queue the sounds *names*, unless muted."""
        for name in () if self.muted else names:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
            self._queue.put(name)

    def hush(self) -> None:
        """Stop what is being played and forget what was to come."""
        while not self._queue.empty():
            self._queue.get()
        if self._running is not None:
            self._running.terminate()

    def close(self) -> None:
        """Hush, and let the thread end."""
        self.hush()
        if self._thread is not None:
            self._queue.put(None)
            self._thread.join(timeout=2)
            self._thread = None

    def _work(self) -> None:
        assert self._player is not None  # nothing is queued without a player
        with tempfile.TemporaryDirectory(prefix="fortress-tui-") as folder:
            files: dict[str, Path] = {}
            while (name := self._queue.get()) is not None:
                if name not in files:
                    files[name] = Path(folder) / f"{len(files)}.wav"
                    files[name].write_bytes(render(self._skin, name))
                try:
                    self._running = subprocess.Popen(
                        [*self._player, str(files[name])],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    self._running.wait()
                except OSError:
                    self.muted = True  # the program is there but cannot run
                self._running = None
