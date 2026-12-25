"""What the interface itself says, in the language of the world.

The game speaks through the engine's narrator; here are only panel titles and
messages of the terminal.  A skin may replace any of them.
"""

from __future__ import annotations

import locale
import os

DEFAULT_LANGUAGE = "en"

CATALOG: dict[str, dict[str, str]] = {
    "en": {
        "place": "Place",
        "things": "Around",
        "carried": "Carrying",
        "exits": "Exits",
        "map": "Map",
        "nothing": "nothing",
        "unseen": "nothing seen yet",
        "unknown": "?",
        "dark": "darkness",
        "turn": "Turn",
        "question": "What now?",
        "over": "The game is over: Ctrl+L loads the saved one, Ctrl+N starts another, Esc opens the menu.",
        "any_key": "Press any key",
        "help": "Words understood here:\n{words}.",
        "introduction": "Introduction",
        "credits": "Credits",
        "closing": "Any key: go back",
        "moving": "← ↑ ↓ →  ·  Esc: play",
        "reading": "Any key: go on  ·  Esc: play",
        "saves": "Saved games",
        "saved": "{episode}  ·  turn {turn}  ·  {when}  ·  slot {slot}",
        "outdated": "{saved}  (of another version, it cannot go on)",
        "start": "Start from the beginning",
        "choosing": "↑ ↓ Enter: choose  ·  Esc: start",
        "key_help": "Help",
        "key_panels": "Panels",
        "key_theme": "Theme",
        "key_sound": "Sound",
        "key_debug": "Debug",
        "key_new": "New",
        "key_pictures": "Pictures",
        "pictures_moving": "Moving pictures",
        "pictures_still": "Still pictures",
        "pictures_off": "No pictures",
        "pictures_blocks": (
            "This terminal cannot show images, so they are drawn with blocks of"
            " colour. They are sharp in Kitty, Ghostty, Konsole, WezTerm or"
            " Windows Terminal 1.22 and later. F8 takes them away."
        ),
        "pictures_none": "This terminal has too few colours to show pictures.",
        "key_save": "Save",
        "key_load": "Load",
        "key_mode": "Original",
        "mode_original": "Original mode  ·  F7: enriched",
        "mode_rich": "Enriched mode  ·  F7: original",
        "menu_original": "Original mode",
        "menu_rich": "Enriched mode",
        "key_quit": "Quit",
        "sound_on": "Sound on",
        "sound_off": "Sound off",
        "sound_none": "No program to play sounds was found",
        "key_menu": "Menu",
        "menu_continue": "Go on playing",
        "menu_library": "Choose another game",
        "menu_hint": "↑ ↓ Enter: choose  ·  Esc: play",
        "library": "Games",
        "library_tagline": "Text adventures, played by typing",
        "library_hint": "↑ ↓ Enter: play  ·  U: fetch the games again  ·  Q: quit",
        "library_empty": "There are no games here yet. Press U to fetch them.",
        "library_fetching": "Fetching the games…",
        "library_fetched": "Games ready: {names}",
        "loading": "Opening {name}…",
    },
    "es": {
        "place": "Lugar",
        "things": "Alrededor",
        "carried": "Lleva",
        "exits": "Salidas",
        "map": "Mapa",
        "nothing": "nada",
        "unseen": "nada visto aún",
        "unknown": "?",
        "dark": "oscuridad",
        "turn": "Turno",
        "question": "¿Qué hace?",
        "over": "La partida ha terminado: Ctrl+L carga la guardada, Ctrl+N empieza otra, Esc abre el menú.",
        "any_key": "Pulse una tecla",
        "help": "Palabras que se entienden aquí:\n{words}.",
        "introduction": "Introducción",
        "credits": "Créditos",
        "closing": "Cualquier tecla: volver",
        "moving": "← ↑ ↓ →  ·  Esc: jugar",
        "reading": "Cualquier tecla: seguir  ·  Esc: jugar",
        "saves": "Partidas guardadas",
        "saved": "{episode}  ·  turno {turn}  ·  {when}  ·  ranura {slot}",
        "outdated": "{saved}  (de otra versión, no puede seguir)",
        "start": "Empezar desde el principio",
        "choosing": "↑ ↓ Intro: elegir  ·  Esc: empezar",
        "key_help": "Ayuda",
        "key_panels": "Paneles",
        "key_theme": "Tema",
        "key_sound": "Sonido",
        "key_debug": "Depurar",
        "key_new": "Nueva",
        "key_pictures": "Imágenes",
        "pictures_moving": "Imágenes con movimiento",
        "pictures_still": "Imágenes quietas",
        "pictures_off": "Sin imágenes",
        "pictures_blocks": (
            "Esta terminal no puede mostrar imágenes, así que se dibujan con"
            " bloques de color. Se ven nítidas en Kitty, Ghostty, Konsole,"
            " WezTerm o Windows Terminal 1.22 y posteriores. F8 las quita."
        ),
        "pictures_none": "Esta terminal tiene muy pocos colores para mostrar imágenes.",
        "key_save": "Guardar",
        "key_load": "Cargar",
        "key_mode": "Original",
        "mode_original": "Modo original  ·  F7: enriquecido",
        "mode_rich": "Modo enriquecido  ·  F7: original",
        "menu_original": "Modo original",
        "menu_rich": "Modo enriquecido",
        "key_quit": "Salir",
        "sound_on": "Con sonido",
        "sound_off": "Sin sonido",
        "sound_none": "No hay ningún programa que reproduzca sonidos",
        "key_menu": "Menú",
        "menu_continue": "Seguir jugando",
        "menu_library": "Elegir otro juego",
        "menu_hint": "↑ ↓ Intro: elegir  ·  Esc: jugar",
        "library": "Juegos",
        "library_tagline": "Aventuras conversacionales, para jugar escribiendo",
        "library_hint": "↑ ↓ Intro: jugar  ·  U: traer los juegos otra vez  ·  Q: salir",
        "library_empty": "Aún no hay juegos aquí. Pulse U para traerlos.",
        "library_fetching": "Trayendo los juegos…",
        "library_fetched": "Juegos listos: {names}",
        "loading": "Abriendo {name}…",
    },
}

LABELS = frozenset(CATALOG[DEFAULT_LANGUAGE])


def labels(language: str, own: dict[str, str] | None = None) -> dict[str, str]:
    """Return every label in *language*, with *own* ones on top."""
    known = CATALOG.get(language.split("-")[0].lower(), {})
    return {**CATALOG[DEFAULT_LANGUAGE], **known, **(own or {})}


def own_language() -> str:
    """Return the language of whoever runs the program, as the system tells it.

    It is what the interface speaks before any world has been chosen.
    """
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(name):
            return os.environ[name].split(".")[0].split("_")[0].lower()
    return (locale.getlocale()[0] or DEFAULT_LANGUAGE).split("_")[0].lower()
