# fortress-tui — Agent Instructions

## Project identity

**Python 3.11+** terminal UI for the `fortress-engine` interactive fiction engine. `src/` layout (PEP 517), package name `fortress-tui`. Built on Textual.

This is a **reference implementation** of one possible presentation layer for the engine: it shows how a UI subscribes to the engine's event bus and renders the game. It is not the only interface the engine supports — it is a working example and a developer reference.

## Quick commands

```bash
pip install -e ".[dev]"          # dev install with pytest + textual-dev
pytest                           # run all tests (tests/ mirroring src/)
pytest -k "test_render"         # single test pattern
```

## Testing hard gate (MANDATORY — whole project)

This gate applies to **every slice, phase, or continuation**, before asking the user to continue, before committing, and before opening a PR:

1. Run branch coverage: `pytest --cov=src/fortress_tui --cov-branch --cov-report=term-missing -q`
2. **TOTAL coverage must be > 99%** (statements AND branches). Below that, STOP: write the missing tests first, re-run, then continue.
3. The only allowed uncovered item is provably unreachable dead code (e.g. a defensive `else` after an exhaustive dispatch), documented with a comment and justification. Anything else uncovered is a defect.
4. Tests must be **strict, not lax**: assert exact messages/values (no substring filters that pass when the validator is broken), cover failure branches (wrong skins, missing payload keys, unsupported languages, no sound player), and assert exact dispatch outcomes (e.g. the exact list of texts and sounds of a turn).
5. **Integration is part of coverage**: the glue between game → scene and sound → widgets must be tested together, not only each module in isolation.
6. Tests belong in the same commit as the code they verify. Never commit code without green tests + coverage above the gate.

### Testability rule (CRITICAL for a TUI)

**All logic that can be pure MUST be pure** and live outside the widgets: `game.py`, `scene.py`, `skin.py`, `sound.py`, `words.py`, `reading.py`, `atlas.py`, `notes.py`, `library.py` and `i18n.py` never import `textual.app` or widgets. `app.py` and `launcher.py` (choosing a game) only paint what they compute; they are tested with Textual's pilot, typing as a person would.

## Architecture constants

These are hard design constraints. Do NOT violate them:

1. **The UI listens to the engine, not the other way around.** The engine only plays the game and emits events. Sounds, colours and titles belong here, never in the engine or in a world.
2. **What belongs to one game goes in its skin** (`tui/skin.yaml` in the folder of its world; games live in the `fortress-games` repository). No code may ask which world is being played. If a skin cannot express something, extend `skin.py` with an optional field explained without naming any game.
3. **Only the public API of the engine**: no names starting with `_`, nothing from `fortress_engine.cli`.
4. **The engine is authoritative.** Panels and map are computed from `WorldState` after each turn and remember nothing of the game; `Told` only knows which names the player has read, so that no panel gets ahead of the story. Only `execute_turn` changes the game.
5. **The interface adds no words.** Everything typed goes to the engine; what is ours has a key.
6. **UI strings live in `i18n.py`**, in every language of the catalog.
7. **Synchronous engine calls.** The only thread is the one that plays sounds.
8. **Faithful to published games**: a skin gives a sound to a classic only where the original had one, and says where it was taken from.

9. **What a classic did not have is for the enriched mode only.** Anything new must disappear in the original one (`PLAIN` in `skin.py`).

## Code conventions

- **Code identifiers (classes, methods, variables) in English.** UI copy is internationalized (see i18n); never hardcode UI strings.
- **Thin widgets, pure logic.** See the Testability rule above.
- Keep the module layout of the README.

## Dependencies

Core: `textual>=1.0`, `rich`, `pydantic`, `pyyaml`, `fortress-engine` (from GitHub). Dev extras: `pytest`, `pytest-cov`, `textual-dev`.

In a skin avoid keys that YAML 1.1 reads as booleans (`on`, `off`, `yes`, `no`).
