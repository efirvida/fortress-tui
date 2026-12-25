"""Pages: a long text cut to fit the screen, and the paper it may be on."""

from __future__ import annotations

from random import Random
from textwrap import wrap


def pages(text: str, width: int, height: int) -> list[str]:
    """Cut *text* into pages, between paragraphs where one ends far enough down."""
    lines = [piece for line in text.splitlines() for piece in wrap(line, width) or [""]]
    found = []
    while lines:
        cut = len(lines)
        if cut > height:
            ends = [n for n in range(height // 2, height + 1) if n and not lines[n]]
            cut = ends[-1] if ends else height
        page = "\n".join(lines[:cut]).strip("\n")
        if page:
            found.append(page)
        lines = lines[cut:]
    return found


def torn(length: int, whole: str, bitten: str, seed: int) -> str:
    """Return a torn edge: characters of *whole*, here and there of *bitten*."""
    chance = Random(seed)
    return "".join(
        chance.choice(bitten if chance.random() < 0.4 else whole)
        for _ in range(length)
    )


def same_place(old: list[str], number: int, new: list[str]) -> int:
    """Which page of *new* holds the first word of page *number* of *old*."""
    before = sum(len(page.split()) for page in old[:number])
    place = 0
    for page in new[:-1]:
        before -= len(page.split())
        if before < 0:
            break
        place += 1
    return place
