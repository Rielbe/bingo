import hashlib
import wave
from concurrent.futures import ThreadPoolExecutor

import aiohttp
import pytest
from fastapi.testclient import TestClient

from bingo import engines, voices
from bingo.app import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        yield client


def new_game(client, **body):
    response = client.post("/api/games", json={"mode": "paper", **body})
    assert response.status_code == 201
    return response.json()["game"]


def test_paper_game_end_to_end(client):
    game = new_game(client)
    url = f"/api/games/{game['id']}"
    turn = client.post(f"{url}/draw").json()
    assert len(turn["game"]["drawn"]) == 1 and len(turn["say"]) == 1
    turn = client.post(f"{url}/claim", json={"kind": "bingo", "names": [" Ana "]}).json()
    assert turn["game"]["bingo"] == ["Ana"] and turn["game"]["end"]
    assert client.post(f"{url}/draw").status_code == 409
    assert client.get("/api/games").json() == [turn["game"]]
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.get("/api/games").json() == []


def test_only_one_game_is_open(client):
    first, second = new_game(client), new_game(client)
    games = client.get("/api/games").json()
    assert [g["id"] for g in games] == [second["id"], first["id"]]
    assert games[0]["end"] is None and games[1]["end"]
    assert client.post(f"/api/games/{first['id']}/undo").status_code == 409
    assert client.get("/api/games").json() == games


def test_simultaneous_draws_never_lose_a_ball(client):
    url = f"/api/games/{new_game(client)['id']}/draw"
    with ThreadPoolExecutor(8) as pool:
        codes = [r.status_code for r in pool.map(lambda _: client.post(url), range(40))]
    assert codes == [200] * 40
    assert len(set(client.get("/api/games").json()[0]["drawn"])) == 40


def test_games_survive_a_restart(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        game = new_game(client, mode="app", cards=3)
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/api/games").json() == [game]


@pytest.mark.parametrize("cards", [0, 61])
def test_card_count_limits(client, cards):
    response = client.post("/api/games", json={"mode": "app", "cards": cards})
    assert response.status_code == 409


class FakePiper:
    """Writes a minimal WAV so tests need no model downloads."""

    class config:
        length_scale = 1.0

    calls: list[str] = []

    @classmethod
    def load(cls, path):
        return cls()

    def synthesize_wav(self, text, wav: wave.Wave_write, syn_config=None):
        self.calls.append(text)
        wav.setparams((1, 2, 22050, 0, "NONE", ""))
        wav.writeframes(b"\0\0" * 10)


def test_speech_needs_the_voice_and_is_cached(client, monkeypatch):
    def fake_download(model, folder):
        (folder / f"{model}.onnx").touch()
        (folder / f"{model}.onnx.json").touch()

    monkeypatch.setattr(engines, "PiperVoice", FakePiper)
    monkeypatch.setattr(engines, "download_voice", fake_download)
    monkeypatch.setattr(voices, "BALLS", 0)
    monkeypatch.setattr(FakePiper, "calls", [])
    params = {"voice": "davefx", "text": "¡Línea de Ana!"}

    assert client.get("/api/speech", params=params).status_code == 409
    assert client.post("/api/voices/davefx/prepare").status_code == 204
    assert {v["id"]: v["ready"] for v in client.get("/api/voices").json()}["davefx"]
    for _ in range(2):
        response = client.get("/api/speech", params=params)
        assert response.status_code == 200 and response.content.startswith(b"RIFF")
    assert FakePiper.calls == ["¡Línea de Ana!"]


def test_download_failure_is_reported(client, monkeypatch):
    def offline(model, folder):
        raise OSError("no network")

    monkeypatch.setattr(engines, "download_voice", offline)
    assert client.post("/api/voices/davefx/prepare").status_code == 502


def test_unknown_voice(client):
    assert client.get("/api/speech", params={"voice": "../x", "text": "1"}).status_code == 404


def test_fetch_rejects_corrupt_files(tmp_path):
    source = tmp_path / "source"
    source.write_bytes(b"model")
    target = tmp_path / "models" / "x.onnx"
    target.parent.mkdir()
    with pytest.raises(OSError):
        engines.fetch(source.as_uri(), target, "0" * 64)
    assert list(target.parent.iterdir()) == []
    engines.fetch(source.as_uri(), target, hashlib.sha256(b"model").hexdigest())
    assert target.read_bytes() == b"model"


def test_online_voice_falls_back_to_the_offline_one(client, monkeypatch, tmp_path):
    class Offline:
        def __init__(self, *args, **kwargs):
            pass

        def stream_sync(self):
            raise aiohttp.ClientConnectionError("no network")
            yield

    monkeypatch.setattr(engines.edge_tts, "Communicate", Offline)
    monkeypatch.setattr(engines, "PiperVoice", FakePiper)
    params = {"voice": "alvaro", "text": "45. 4, 5."}
    assert client.get("/api/speech", params=params).status_code == 409  # nothing to fall back to
    for ext in (".onnx", ".onnx.json"):
        (tmp_path / "voices" / f"es_ES-davefx-medium{ext}").touch()
    response = client.get("/api/speech", params=params)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert list((tmp_path / "audio").glob("*.mp3")) == []
