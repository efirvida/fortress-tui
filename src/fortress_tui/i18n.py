"""What the interface itself says, in the language of the world.

The game speaks through the engine's narrator; here are only panel titles and
messages of the terminal.  A skin may replace any of them.
"""

from __future__ import annotations

DEFAULT_LANGUAGE = "en"

CATALOG: dict[str, dict[str, str]] = {
    "en": {
        "place": "Place",
        "things": "Around",
        "carried": "Carrying",
        "exits": "Exits",
        "map": "Map",
        "nothing": "nothing",
        "unknown": "?",
        "dark": "darkness",
        "turn": "Turn",
        "question": "What now?",
        "over": "The game is over: Ctrl+L loads the saved one, Ctrl+N starts another, Ctrl+Q leaves.",
        "any_key": "Press any key",
        "help": "Words understood here:\n{words}.",
        "introduction": "Introduction",
        "credits": "Credits",
        "closing": "Any key: go back",
        "moving": "← ↑ ↓ →  ·  Esc: play",
        "reading": "Any key: go on  ·  Esc: play",
        "key_help": "Help",
        "key_panels": "Panels",
        "key_theme": "Theme",
        "key_sound": "Sound",
        "key_debug": "Debug",
        "key_new": "New",
        "key_save": "Save",
        "key_load": "Load",
        "key_mode": "Original",
        "mode_original": "Original mode  ·  F7: enriched",
        "mode_rich": "Enriched mode  ·  F7: original",
        "key_quit": "Quit",
        "sound_on": "Sound on",
        "sound_off": "Sound off",
        "sound_none": "No program to play sounds was found",
    },
    "es": {
        "place": "Lugar",
        "things": "Alrededor",
        "carried": "Lleva",
        "exits": "Salidas",
        "map": "Mapa",
        "nothing": "nada",
        "unknown": "?",
        "dark": "oscuridad",
        "turn": "Turno",
        "question": "¿Qué hace?",
        "over": "La partida ha terminado: Ctrl+L carga la guardada, Ctrl+N empieza otra, Ctrl+Q sale.",
        "any_key": "Pulse una tecla",
        "help": "Palabras que se entienden aquí:\n{words}.",
        "introduction": "Introducción",
        "credits": "Créditos",
        "closing": "Cualquier tecla: volver",
        "moving": "← ↑ ↓ →  ·  Esc: jugar",
        "reading": "Cualquier tecla: seguir  ·  Esc: jugar",
        "key_help": "Ayuda",
        "key_panels": "Paneles",
        "key_theme": "Tema",
        "key_sound": "Sonido",
        "key_debug": "Depurar",
        "key_new": "Nueva",
        "key_save": "Guardar",
        "key_load": "Cargar",
        "key_mode": "Original",
        "mode_original": "Modo original  ·  F7: enriquecido",
        "mode_rich": "Modo enriquecido  ·  F7: original",
        "key_quit": "Salir",
        "sound_on": "Con sonido",
        "sound_off": "Sin sonido",
        "sound_none": "No hay ningún programa que reproduzca sonidos",
    },
}

LABELS = frozenset(CATALOG[DEFAULT_LANGUAGE])


def labels(language: str, own: dict[str, str] | None = None) -> dict[str, str]:
    """Return every label in *language*, with *own* ones on top."""
    known = CATALOG.get(language.split("-")[0].lower(), {})
    return {**CATALOG[DEFAULT_LANGUAGE], **known, **(own or {})}
