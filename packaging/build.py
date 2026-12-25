"""Pack fortress-tui, the engine and some games in a single program.

    python packaging/build.py GAMES [NAME]

GAMES is a copy of fortress-games, or any folder with a game in each folder.
The program is left in ``dist/NAME/``, a folder to be zipped as it is: it starts
at once, which a single file that unpacks itself each time does not.  With no
arguments it lets a game be chosen.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import PyInstaller.__main__

from fortress_tui.library import APART

HERE = Path(__file__).resolve().parent


def gather(source: Path, games: Path) -> list[str]:
    """Copy to *games* what is played of each game in *source*; return their names."""
    shutil.rmtree(games, ignore_errors=True)
    names = []
    for folder in sorted(source.iterdir()):
        if (folder / "world.yaml").is_file():
            shutil.copytree(folder, games / folder.name, ignore=shutil.ignore_patterns(*APART))
            names.append(folder.name)
    return names


def main(source: str, name: str = "fortress") -> None:
    games = HERE / "build" / "games"
    names = gather(Path(source), games)
    if not names:
        raise SystemExit(f"there are no games in {source}")
    print(f"games: {', '.join(names)}")
    PyInstaller.__main__.run([
        str(HERE / "fortress.py"),
        "--name", name,
        "--onedir",
        "--contents-directory", "files",
        "--noconfirm",
        "--clean",
        "--console",
        "--specpath", str(HERE / "build"),
        "--workpath", str(HERE / "build" / "work"),
        "--add-data", f"{games}:games",
        # Styles, skins and the worlds' shared library are data, not code.
        "--collect-data", "fortress_tui",
        "--collect-data", "fortress_engine",
        "--collect-data", "textual",
        "--collect-data", "textual_image",
        # Parsers and narrators are found by their entry points.
        "--copy-metadata", "fortress-engine",
        "--copy-metadata", "fortress-tui",
        "--collect-submodules", "fortress_engine",
        "--collect-submodules", "textual",
    ])
    shutil.copy(HERE / "README.txt", Path("dist") / name / "README.txt")


if __name__ == "__main__":
    main(*sys.argv[1:])
