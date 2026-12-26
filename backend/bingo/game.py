"""Rules of Spanish 90-ball bingo. No network, disk or voice."""

import re
import secrets
import time
from typing import Literal

from pydantic import BaseModel, Field

BALLS = 90
MAX_CARDS = 60

Mode = Literal["paper", "app"]
Card = list[int]
"""27 cells (3 rows x 9 columns); 0 is an empty cell."""

_rng = secrets.SystemRandom()


class GameError(Exception):
    """The action is not possible in the current state of the game."""


def _now_ms() -> int:
    return int(time.time() * 1000)


class Game(BaseModel):
    id: str = Field(default_factory=lambda: secrets.token_hex(8))
    start: int = Field(default_factory=_now_ms)
    end: int | None = None
    mode: Mode
    cards: list[Card] = []
    drawn: list[int] = []
    # Winners: None = nobody has called it; [] = called without saying who.
    line: list[str] | None = None
    line_at: int = 0
    bingo: list[str] | None = None


def make_card() -> Card:
    """5 numbers per row and 1 to 3 per column, sorted downwards."""
    counts = [1] * 9
    while sum(counts) < 15:
        col = _rng.randrange(9)
        if counts[col] < 3:
            counts[col] += 1

    room = [5, 5, 5]
    card = [0] * 27
    # Fullest columns first, always into the rows with the most room.
    for col in sorted(_shuffled(range(9)), key=lambda c: -counts[c]):
        rows = sorted(_shuffled(range(3)), key=lambda r: -room[r])[: counts[col]]
        low = col * 10 or 1
        high = BALLS if col == 8 else col * 10 + 9
        numbers = sorted(_rng.sample(range(low, high + 1), counts[col]))
        for row, number in zip(sorted(rows), numbers, strict=True):
            card[row * 9 + col] = number
            room[row] -= 1
    return card


def _shuffled(items) -> list[int]:
    items = list(items)
    _rng.shuffle(items)
    return items


def has_line(card: Card, drawn: set[int]) -> bool:
    rows = (card[i : i + 9] for i in (0, 9, 18))
    return any(all(n == 0 or n in drawn for n in row) for row in rows)


def is_full(card: Card, drawn: set[int]) -> bool:
    return all(n == 0 or n in drawn for n in card)


def new_game(mode: Mode, card_count: int = 0) -> Game:
    cards: list[Card] = []
    if mode == "app":
        if not 1 <= card_count <= MAX_CARDS:
            raise GameError(f"Elige entre 1 y {MAX_CARDS} cartones.")
        while len(cards) < card_count:
            card = make_card()
            if card not in cards:
                cards.append(card)
    return Game(mode=mode, cards=cards)


def _require_open(game: Game) -> None:
    if game.end is not None:
        raise GameError("La partida ya ha terminado.")


def draw(game: Game) -> list[str]:
    """Draw a ball and return the phrases to say out loud."""
    _require_open(game)
    left = [n for n in range(1, BALLS + 1) if n not in game.drawn]
    if not left:
        raise GameError("Ya han salido todas las bolas.")
    ball = _rng.choice(left)
    game.drawn.append(ball)
    phrases = [ball_phrase(ball)]

    drawn = set(game.drawn)
    if game.line is None:
        winners = [_card_name(i) for i, c in enumerate(game.cards) if has_line(c, drawn)]
        if winners:
            game.line = winners
            game.line_at = len(game.drawn)
            phrases.append(claim_phrase("Línea", winners, game.mode))
    winners = [_card_name(i) for i, c in enumerate(game.cards) if is_full(c, drawn)]
    if winners:
        game.bingo = winners
        game.end = _now_ms()
        phrases.append(claim_phrase("Bingo", winners, game.mode))
    return phrases


def claim(game: Game, kind: Literal["line", "bingo"], names: list[str]) -> list[str]:
    """Someone with a paper card calls line or bingo."""
    _require_open(game)
    if game.mode != "paper":
        raise GameError("Con cartones en pantalla los premios se cantan solos.")
    if not game.drawn:
        raise GameError("Todavía no ha salido ninguna bola.")
    if kind == "line":
        if game.line is None:
            game.line_at = len(game.drawn)
        game.line = names
        return [claim_phrase("Línea", names, game.mode)]
    game.bingo = names
    game.end = _now_ms()
    return [claim_phrase("Bingo", names, game.mode)]


def finish(game: Game) -> None:
    _require_open(game)
    game.end = _now_ms()


def undo(game: Game) -> None:
    """Undo the last step: the ending, a manually called line, or the ball."""
    if game.end is not None:
        drawn_bingo = game.mode == "app" and game.bingo is not None
        game.end = None
        game.bingo = None
        if not drawn_bingo:
            return
    elif not game.drawn:
        raise GameError("No hay nada que deshacer.")
    elif game.mode == "paper" and game.line is not None and game.line_at == len(game.drawn):
        game.line = None
        game.line_at = 0
        return

    game.drawn.pop()
    if game.line_at > len(game.drawn):
        game.line = None
        game.line_at = 0


def _card_name(index: int) -> str:
    return f"cartón {index + 1}"


def join_names(names: list[str]) -> str:
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " y " + names[-1]


def ball_phrase(ball: int) -> str:
    """45 -> "45. 4, 5.": as in a bingo hall, the number and then its digits."""
    if ball < 10:
        # A lone digit is so short that several voices mispronounce it.
        return f"Número {ball}."
    return f"{ball}. {', '.join(str(ball))}."


def claim_phrase(kind: str, names: list[str], mode: Mode) -> str:
    if not names:
        return f"¡{kind}!"
    if mode == "app":
        return f"¡{kind}! {join_names(names).capitalize()}."
    return f"¡{kind} de {join_names(names)}!"


_CLAIM = re.compile(r"¡(Línea|Bingo)(?:!| de (?P<names>.+)!|! (?P<cards>.+))")


def split_phrase(phrase: str) -> tuple[str | None, str | None]:
    """The clip a recorded voice needs for the phrase, and the text left to generate.

    "45. 4, 5." -> ("45", None); "¡Línea de Ana!" -> ("line", "De Ana.")
    """
    number = re.fullmatch(r"(?:Número )?(\d+)\..*", phrase)
    if number and int(number[1]) in range(1, BALLS + 1) and phrase == ball_phrase(int(number[1])):
        return number[1], None
    claim = _CLAIM.fullmatch(phrase)
    if not claim:
        return None, phrase
    rest = f"De {claim['names']}." if claim["names"] else claim["cards"]
    return ("line" if claim[1] == "Línea" else "bingo"), rest
