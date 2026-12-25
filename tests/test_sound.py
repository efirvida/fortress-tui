"""Sounds: which, how they sound and who plays them."""

import io
import random
import sys
import threading
import wave

import pytest
from fortress_engine.events.event_types import EngineEvent

from fortress_tui import sound
from fortress_tui.skin import Skin
from fortress_tui.sound import RATE, Speaker, cues_for, find_player, notes, render


def event(kind, **payload):
    return EngineEvent.create(kind, 1, payload)


def test_cues_look_inside_what_an_event_tells():
    skin = Skin(sounds={name: [{"hz": 5, "ms": 1}] for name in ("bump", "end")}, cues=[
        {"event": "error_output", "play": "bump",
         "where": {"data.crossing": True, "data.gate_code": "closed"}},
        {"event": "game_over", "where": {"reason": "player_death"}, "play": "end"},
    ])
    closed = {"crossing": True, "gate_code": "closed"}
    assert cues_for(skin, [
        event("error_output", error_code="blocked", data=closed),
        event("error_output", error_code="blocked", data={**closed, "crossing": False}),
        event("error_output", error_code="empty"),
        event("game_over", reason="player_quit"),
        event("game_over", reason="player_death"),
    ]) == ["bump", "end"]


def test_the_notes_of_each_kind_of_step():
    skin = Skin(sounds={
        "same": [{"hz": 5, "times": 2, "ms": 3, "gap": 1}],
        "glide": [{"glide": [30, 10, -10], "ms": 2}],
        "noise": [{"noise": [7, 7], "times": 2, "ms": 1}],
        "wave": [{"wave": [100, 1, 0], "times": 1, "ms": 1}],
        "all": [{"sound": "glide", "times": 2}],
        "jitter": [{"hz": 100, "ms": 1, "jitter": 0.5}],
        "below": [{"noise": [-9, -9], "ms": 1}],
    })

    def of(name):
        return list(notes(skin, name, random.Random(1)))

    assert of("same") == [(5, 3), (0, 1)] * 2
    assert of("glide") == [(30, 2), (20, 2), (10, 2)]
    assert of("noise") == [(7, 1)] * 2
    assert of("wave") == [(pytest.approx(84.147, abs=0.001), 1)]
    assert of("all") == of("glide") * 2
    assert 100 < of("jitter")[0][0] < 150
    assert of("below") == [(0, 1)]


def test_a_sound_is_a_square_wave_of_its_length():
    skin = Skin(sounds={"a": [{"hz": RATE / 4, "ms": 100, "gap": 100}]})
    data = render(skin, "a")
    with wave.open(io.BytesIO(data)) as file:
        assert (file.getframerate(), file.getnframes()) == (RATE, RATE // 5)
        samples = file.readframes(RATE)
    assert samples[:8] == bytes([152, 104, 104, 152, 152, 104, 104, 152])
    assert set(samples[-RATE // 10:]) == {128}
    assert render(skin, "a") == data


def test_the_player_is_whatever_the_system_has(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sound.shutil, "which", lambda name: name == "aplay" or None)
    assert find_player() == ["aplay", "-q"]
    monkeypatch.setattr(sound.shutil, "which", lambda name: None)
    assert find_player() is None
    monkeypatch.setattr(sys, "platform", "win32")
    assert find_player()[:2] == [sys.executable, "-c"]


SKIN = Skin(sounds={"a": [{"hz": 9, "ms": 1}], "b": [{"hz": 5, "ms": 9}]})


class FakePlayer:
    """Stands for subprocess.Popen: notes what is played until told to end."""

    def __init__(self):
        self.played = []
        self.stopped = 0
        self.started = threading.Semaphore(0)
        self.may_end = threading.Semaphore(0)

    def __call__(self, command, **_):
        with open(command[-1], "rb") as file:
            self.played.append((command[:-1], file.read()))
        self.started.release()
        return self

    def wait(self):
        assert self.may_end.acquire(timeout=5)

    def terminate(self):
        self.stopped += 1
        self.may_end.release()


@pytest.fixture
def fake(monkeypatch):
    player = FakePlayer()
    monkeypatch.setattr(sound.subprocess, "Popen", player)
    return player


def test_sounds_are_played_one_after_another(fake):
    speaker = Speaker(SKIN, ["play"])
    speaker.play(["a", "b", "a"])
    for number in (1, 2, 3):
        assert fake.started.acquire(timeout=5)
        assert len(fake.played) == number
        fake.may_end.release()
    speaker.close()
    a, b = render(SKIN, "a"), render(SKIN, "b")
    assert fake.played == [(["play"], a), (["play"], b), (["play"], a)]


def test_hushing_stops_this_one_and_forgets_the_rest(fake):
    speaker = Speaker(SKIN, ["play"])
    speaker.play(["a"])
    assert fake.started.acquire(timeout=5)
    speaker.play(["b", "b"])
    speaker.close()
    assert (len(fake.played), fake.stopped) == (1, 1)


def test_muted_nothing_sounds(fake):
    speaker = Speaker(SKIN, ["play"])
    speaker.muted = True
    speaker.play(["a"])
    speaker.close()
    assert fake.played == []


def test_without_a_player_the_game_is_silent():
    speaker = Speaker(SKIN, None)
    assert (speaker.can_play, speaker.muted) == (False, True)
    speaker.play(["a"])
    speaker.close()


def test_a_player_that_cannot_run_mutes(tmp_path):
    speaker = Speaker(SKIN, [str(tmp_path / "nothing")])
    speaker.play(["a"])
    speaker._queue.put(None)
    speaker._thread.join(timeout=5)
    assert speaker.muted
