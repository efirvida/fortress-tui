# fortress-tui

**Play any world of [fortress-engine](https://github.com/efirvida/fortress-engine) in the terminal, and give each one its own look with a single YAML file.**

The engine plays the game and says what happens; it never paints, colours or sounds. This project is an example of the other half: an interface that listens to those events and turns them into atmosphere. Use it as it is, write a skin for your world, or read it to build an interface of your own.

| La Fortaleza (1995) | Zork I, II and III |
|---|---|
| ![La Fortaleza](docs/fortaleza.svg) | ![Zork](docs/zork.svg) |

Same program, two skins.

## Play

**Download, unzip, double click.** Each [release](https://github.com/efirvida/fortress-tui/releases) has a zip for Windows, macOS and Linux with the program and the games inside: start `fortress` and choose one. Nothing to install, no command to type.

## Quickstart

With [uv](https://docs.astral.sh/uv/) nothing else is needed, not even Python:

```bash
uv tool install git+https://github.com/efirvida/fortress-tui
fortress-tui                # choose among the games there are
fortress-tui fortaleza      # or zork: straight to one
```

The first time, the game is fetched from [fortress-games](https://github.com/efirvida/fortress-games) to `~/.local/share/fortress-tui/games/`, with its skin and its licence. A folder is played where it is:

```bash
fortress-tui worlds/demo-5rooms
```

| Option | |
|---|---|
| `--update` | Fetch the game again |
| `--skin FILE` | Use this skin instead of that of the game |
| `--saves FILE` | Where games are saved (default: `~/.local/share/fortress-tui/`) |
| `--seed N` | Repeat the luck of a game |
| `--original` | Start in the original mode |
| `--pictures WAY` | How to draw the places: `sixel`, `tgp`, `blocks` or `none` (default: as well as the terminal can) |
| `--mute`, `--no-titles` | No sounds; no pages before the episodes |

| Key | |
|---|---|
| `↑` `↓`, `Tab` | Earlier commands; finish the word being typed |
| `PgUp` `PgDn` | Read back |
| `Esc` | The menu: everything below, and going back to choose another game |
| `F1` | Help: the words this world understands, and the keys |
| `F7` | From the enriched mode to the original one, and back |
| `F2` `F6` | Panels; the map of where you have been |
| `F8` | Pictures: still, moving, none (they do not move with sixels, which are too slow for it) |
| `F3` `F4` `F5` | What the engine says, theme, sound |
| `Ctrl+S` `Ctrl+L` | Save the game; load it, also after dying. With games saved, starting offers to go on with one |
| `Ctrl+N` `Ctrl+Q` | New game, quit |

What can be typed (saving, undoing, asking for a hint…) is up to each world and its vocabulary: the interface adds no words. The panels need 112 columns; in a narrower terminal they start hidden.

## Skins

A skin is a YAML file with everything that belongs to one game. **A game brings its own** in `tui/skin.yaml`, inside the folder of its world, with its pictures beside it. [`demo_5rooms.yaml`](src/fortress_tui/skins/demo_5rooms.yaml) is a small one to copy, bundled here and found by the `world_id` of its world. **Everything is optional**, and a mistake is reported with its reason before the game starts.

```yaml
colors: {primary: "#aa0000", accent: "#ffff55", background: "#0a0a0a", panel: "#1a0a0a", foreground: "#c8c8c8", dark: true}
styles:                     # any event of the engine, plus `command` and `heading`
  error_output: "bright_red"
labels: {carried: Belongings}
side: right                 # or left
panels: [place, things, carried, exits, map]   # which ones, in this order
map: false               # no map at all, in a panel or with F6: whoever plays draws it
reveal: told                # the place always; its things and ways, once the texts tell them; or `all`
item: "  - "                # goes before each name in the lists of the story
spaced: true                # blank lines around the place and the lists
exits: visited              # only the ways already walked, the others told being one more thing; `all` shows every one
hidden: [some_thing_id]     # never named in the panels
counters: {Score: score}    # flags of the world, in the top bar
compass: {fore: [0, -1]}    # where other passage names point to, for the map
pictures:                   # by episode and place; files in the folder of the skin
  episode-01:
    cellar: pictures/cellar.webp
    den:                    # the first that suits: one with the wolf, one without
      - {file: pictures/den.webp, seen: wolf}
      - {file: pictures/den_empty.webp}
introduction: true          # the opening text typed page by page, before playing
typed: true                 # the story letter by letter; Enter shows the rest at once
titles:                     # pages before each episode
  episode-01:
    - {text: "MY GAME", style: "bold red", play: thunder, seconds: 2}
sounds: {…}
cues: […]
```

**Two modes.** The *enriched* one is all of the above. The *original* one shows the game as it was when published: no panels, map, layout nor typing. What it still needs goes in `original`, with the same fields:

```yaml
original:
  colors: {foreground: "#000000", background: "#aaaaaa"}
  bar: false                # without the name and the counters
  paper: true               # on a sheet of torn paper
  columns: 80
  prompt: "►"
```

**Pictures** are WebP, PNG or GIF, moving if they have several frames, and go behind the text from the moment of entering, dimmer on its side so it reads well; letters too close to its colours are made lighter or darker. In another place, the new one sweeps over the old. The terminal is asked what it can do. Kitty, Ghostty, Konsole, WezTerm and Windows Terminal 1.22 or later show them sharp; any other with 256 colours, drawn with blocks and with a notice; with fewer colours there is only the notice.

If the world declares `credits`, they are the first thing shown, in both modes: whose the game is, and how a port differs from it.

The interface speaks the `language` of the world (English and Spanish so far; another falls back to English).

### Sounds

A **cue** ties an event to a sound. `where` compares what the event tells, and a dot looks inside a part of it:

```yaml
cues:
  - {event: episode_completed, play: victory}
  - {event: game_over, where: {reason: player_death}, play: defeat}
  - {event: error_output, where: {data.gate_code: text_closed}, play: bump}
  - {event: action_resolved, where: {hyper_edge_id: ring_the_bell}, play: bell}
```

The last one is how any action of a world gets its own sound. `F3` shows the events as they come, to find the one you want.

A **sound** is a list of steps, each lasting `ms` with a silence of `gap` after it:

```yaml
sounds:
  bump:
    - {glide: [500, 5, -5], ms: 1.5, gap: 0.5}   # from 500 Hz to 5, by -5
    - {hz: 20, ms: 200}
  thunder:
    - {noise: [100, 900], times: 80, ms: 4}      # 80 notes by chance
    - {sound: bump, times: 2}                    # another sound
```

There are also `wave: [height, length, noise]` and `jitter`. They are played as square waves, like the speaker of an old PC, by whatever the system has: `pw-play`, `paplay`, `aplay`, `afplay`, `ffplay`, or Windows itself. Without any, the game is silent.

### Two examples

They are in [fortress-games](https://github.com/efirvida/fortress-games), each in the `tui/` folder of its game:

- **La Fortaleza** sounds as the 1995 program did, and only when it did: walking into a closed door, winning a part, dying, and the thunder of its title pages. The notes come from its Pascal source.
- **Zork** is white on blue with the score and moves of its status line. The originals had no sound, so neither has this. Its panels do not list what is around nor the ways not walked yet, which would give puzzles away.

## How it works

```
 command ──▶ game.py ──▶ fortress-engine
                │
                ▼  Turn: texts and events
   ┌────────────┼──────────────┐
scene.py     app.py        sound.py
panels, map  the terminal  cues → notes → speakers
                ▲
             skin.py  (one YAML per game)
```

| Module | |
|---|---|
| `game.py` | The only one that builds and drives the engine, through its public API: `build_session` and `execute_turn` |
| `scene.py` | What the panels show, computed from the state after each turn (`perceive`, `get_visible_edges`). Nothing of the game is remembered, so undoing and loading just work; only which names the player has read |
| `skin.py` | Reads and checks skins |
| `sound.py` | Which sounds, their waves, and playing them |
| `pictures.py` | Pictures behind the text, as each terminal can |
| `library.py` | Fetches games by name, and tells which there are |
| `launcher.py` | Choosing a game; a terminal of its own when opened with a double click |
| `atlas.py` | The large map |
| `notes.py` | Keeps what was read next to each saved game |
| `reading.py` | Long texts cut into pages |
| `words.py`, `i18n.py` | Typing help; the interface's own texts |
| `app.py`, `app.tcss` | The Textual application: thin widgets over the rest |

Rules worth keeping in an interface of your own:

1. **The interface listens to the engine**; the engine never knows it exists, and worlds never mention an interface.
2. **Only `execute_turn` changes the game.** Everything else reads.
3. Give `build_session` its `output` from the start: by the time you can subscribe to events, the first episode has already been announced.

## Packing it

```bash
uv pip install ".[pack]"
python packaging/build.py ../fortress-games     # any folder with a game in each folder
```

leaves in `dist/fortress/` a folder to zip, with the program, the engine and those games. Pushing a tag `v*` does it for the three systems and attaches the zips to the release ([`release.yml`](.github/workflows/release.yml)); with the variable `ITCH_GAME` (`user/game`) and the secret `BUTLER_API_KEY` it also publishes them on itch.io.

## Speed

Typing never waits for the screen. A text that is typed letter by letter takes about a second however long it is, and only the rows that change are written to the terminal. The engine keeps each episode as read in a cache of your own folder, so a large world starts at once the second time.

## Development

```bash
uv sync --extra dev
uv run pytest --cov=src/fortress_tui --cov-branch --cov-report=term-missing -q
```

Coverage must stay above 99%, statements and branches; see [AGENTS.md](AGENTS.md).

## License

MIT (the engine it runs on is GPLv3). Each game has its own licence. The screenshots show texts of *La Fortaleza*, © 1992–2013 Miguel Cepero, GPLv3 or later, and of Zork, © Microsoft, published under the MIT licence.
