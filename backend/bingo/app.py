"""HTTP API. In production it also serves the built frontend."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from . import game as rules
from .engines import SpeechFailed
from .game import Game, GameError, Mode
from .recordings import BadClip, Recording, RecordingNotFound, Recordings, join
from .store import NotFound, Store
from .voices import DEFAULT_VOICE, VOICES, VoiceInfo, VoiceNotReady, Voices

log = logging.getLogger(__name__)

BACKEND = Path(__file__).resolve().parent.parent
DIST = BACKEND.parent / "frontend" / "dist"

api = APIRouter(prefix="/api")


class NewGame(BaseModel):
    mode: Mode
    cards: int = 0


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Claim(BaseModel):
    kind: Literal["line", "bingo"]
    names: list[Name] = Field(default=[], max_length=20)


class Turn(BaseModel):
    game: Game
    say: list[str] = []
    """Phrases to request, in order, from /api/speech."""


class VoiceOut(BaseModel):
    id: str
    label: str
    size_mb: int
    ready: bool
    recorded: bool = False
    online: bool = False


class NewRecording(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


def _store(request: Request) -> Store:
    return request.app.state.store


def _voices(request: Request) -> Voices:
    return request.app.state.voices


def _recordings(request: Request) -> Recordings:
    return request.app.state.recordings


RecordingsDep = Annotated[Recordings, Depends(_recordings)]


def _voice(voice: str, recordings: RecordingsDep) -> VoiceInfo | Recording:
    return VOICES.get(voice) or recordings.get(voice)


StoreDep = Annotated[Store, Depends(_store)]
VoicesDep = Annotated[Voices, Depends(_voices)]
VoiceDep = Annotated[VoiceInfo | Recording, Depends(_voice)]
# Rounded so the cache does not fill up with near-identical speeds.
Speed = Annotated[float, Query(ge=0.6, le=1.5), AfterValidator(lambda s: round(s, 2))]


@api.get("/games")
def list_games(store: StoreDep) -> list[Game]:
    return store.games()


@api.post("/games", status_code=201)
def create_game(body: NewGame, store: StoreDep) -> Turn:
    game = rules.new_game(body.mode, body.cards)
    store.add(game)
    return Turn(game=game)


@api.post("/games/{game_id}/draw")
def draw_ball(game_id: str, store: StoreDep) -> Turn:
    with store.edit(game_id) as game:
        say = rules.draw(game)
    return Turn(game=game, say=say)


@api.post("/games/{game_id}/claim")
def claim_prize(game_id: str, body: Claim, store: StoreDep) -> Turn:
    with store.edit(game_id) as game:
        say = rules.claim(game, body.kind, body.names)
    return Turn(game=game, say=say)


@api.post("/games/{game_id}/undo")
def undo(game_id: str, store: StoreDep) -> Turn:
    with store.edit(game_id) as game:
        rules.undo(game)
    return Turn(game=game)


@api.post("/games/{game_id}/finish")
def finish(game_id: str, store: StoreDep) -> Turn:
    with store.edit(game_id) as game:
        rules.finish(game)
    return Turn(game=game)


@api.delete("/games/{game_id}", status_code=204)
def delete_game(game_id: str, store: StoreDep) -> None:
    store.delete(game_id)


@api.get("/voices")
def list_voices(voices: VoicesDep, recordings: RecordingsDep) -> list[VoiceOut]:
    generated = [
        VoiceOut(
            id=v.id,
            label=v.label,
            size_mb=v.size_mb,
            ready=voices.is_ready(v),
            online=v.engine.online,
        )
        for v in VOICES.values()
    ]
    recorded = [
        VoiceOut(id=r.id, label=f"{r.name} · grabada", size_mb=0, ready=True, recorded=True)
        for r in recordings.all()
    ]
    return generated + recorded


@api.post("/voices/{voice}/prepare", status_code=204)
def prepare_voice(voice: VoiceDep, voices: VoicesDep, speed: Speed = 1.0) -> None:
    if isinstance(voice, Recording):
        voice = DEFAULT_VOICE
    try:
        voices.prepare(voice, speed)
    except OSError as error:
        log.warning("Could not download %s: %s", voice.model, error)
        raise HTTPException(502, "No se ha podido descargar la voz.") from error


@api.get("/speech")
def speech(
    voice: VoiceDep,
    voices: VoicesDep,
    recordings: RecordingsDep,
    # Comfortably fits a phrase with 20 names of 80 characters.
    text: Annotated[str, Query(min_length=1, max_length=2000)],
    speed: Speed = 1.0,
) -> Response:
    if isinstance(voice, Recording):
        # Clips can be recorded again, so the browser must always check.
        headers = {"Cache-Control": "no-cache"}
        name, rest = rules.split_phrase(text)
        clip = recordings.clip(voice.id, name) if name else None
        if clip and not rest:
            return FileResponse(clip, media_type="audio/wav", headers=headers)
        generated = voices.speech(DEFAULT_VOICE, rest if clip and rest else text, speed)
        if clip:
            return Response(join(clip, generated), media_type="audio/wav", headers=headers)
        return FileResponse(generated, media_type="audio/wav", headers=headers)
    try:
        path = voices.speech(voice, text, speed)
    except SpeechFailed as error:
        # The game must go on without internet, so use the offline voice this time.
        log.warning("%s failed, using %s: %s", voice.id, DEFAULT_VOICE.id, error)
        path = voices.speech(DEFAULT_VOICE, text, speed)
        return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    return FileResponse(
        path,
        media_type="audio/mpeg" if path.suffix == ".mp3" else "audio/wav",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@api.get("/recordings")
def list_recordings(recordings: RecordingsDep) -> list[Recording]:
    return recordings.all()


@api.post("/recordings", status_code=201)
def create_recording(body: NewRecording, recordings: RecordingsDep) -> Recording:
    return recordings.create(body.name)


@api.delete("/recordings/{voice_id}", status_code=204)
def delete_recording(voice_id: str, recordings: RecordingsDep) -> None:
    recordings.delete(voice_id)


@api.put("/recordings/{voice_id}/clips/{clip}", status_code=204)
def save_clip(
    voice_id: str,
    clip: str,
    data: Annotated[bytes, Body(media_type="audio/wav")],
    recordings: RecordingsDep,
) -> None:
    recordings.save_clip(voice_id, clip, data)


@api.get("/recordings/{voice_id}/clips/{clip}")
def get_clip(voice_id: str, clip: str, recordings: RecordingsDep) -> FileResponse:
    path = recordings.clip(voice_id, clip)
    if path is None:
        raise HTTPException(404, "Eso todavía no está grabado.")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-cache"})


def create_app(data_dir: Path | None = None) -> FastAPI:
    data = data_dir or Path(os.environ.get("BINGO_DATA", BACKEND / "data"))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.store = Store(data / "bingo.db")
        app.state.voices = Voices(data)
        app.state.recordings = Recordings(data)
        yield
        app.state.voices.close()
        app.state.store.close()

    app = FastAPI(title="Bingo en familia", lifespan=lifespan)

    @app.exception_handler(GameError)
    def game_error(_: Request, error: GameError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(NotFound)
    def not_found(_: Request, error: NotFound) -> JSONResponse:
        return JSONResponse({"detail": "Esa partida ya no existe."}, 404)

    @app.exception_handler(VoiceNotReady)
    def voice_not_ready(_: Request, error: VoiceNotReady) -> JSONResponse:
        return JSONResponse({"detail": "Esa voz todavía no está descargada."}, 409)

    @app.exception_handler(RecordingNotFound)
    def recording_not_found(_: Request, error: RecordingNotFound) -> JSONResponse:
        return JSONResponse({"detail": "Esa voz ya no existe."}, 404)

    @app.exception_handler(BadClip)
    def bad_clip(_: Request, error: BadClip) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 422)

    app.include_router(api)
    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app


app = create_app()
