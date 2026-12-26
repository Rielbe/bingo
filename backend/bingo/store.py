"""Game history in SQLite."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .game import Game, GameError


class NotFound(Exception):
    pass


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A single connection guarded by the lock, so two simultaneous taps on
        # the draw button are handled one after the other.
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS games"
                " (id TEXT PRIMARY KEY, start INTEGER NOT NULL, data TEXT NOT NULL)"
            )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def games(self) -> list[Game]:
        with self._lock:
            return self._all()

    def add(self, game: Game) -> None:
        """Save a new game and close any game still in progress."""
        with self._lock, self._db:
            for other in self._all():
                if other.end is None:
                    other.end = game.start
                    self._save(other)
            self._save(game)

    @contextmanager
    def edit(self, game_id: str) -> Iterator[Game]:
        """Yield the game to be modified; if anything fails, nothing is saved."""
        with self._lock, self._db:
            row = self._db.execute("SELECT data FROM games WHERE id = ?", (game_id,)).fetchone()
            if row is None:
                raise NotFound(game_id)
            game = Game.model_validate_json(row[0])
            was_over = game.end is not None
            yield game
            if was_over and game.end is None:
                if any(o.end is None and o.id != game.id for o in self._all()):
                    raise GameError("Hay otra partida en juego.")
            self._save(game)

    def delete(self, game_id: str) -> None:
        with self._lock, self._db:
            if not self._db.execute("DELETE FROM games WHERE id = ?", (game_id,)).rowcount:
                raise NotFound(game_id)

    def _all(self) -> list[Game]:
        rows = self._db.execute("SELECT data FROM games ORDER BY start DESC, rowid DESC")
        return [Game.model_validate_json(data) for (data,) in rows]

    def _save(self, game: Game) -> None:
        self._db.execute(
            "INSERT INTO games (id, start, data) VALUES (?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET data = excluded.data",
            (game.id, game.start, game.model_dump_json()),
        )
