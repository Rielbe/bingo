import io
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from bingo.app import create_app
from bingo.recordings import SAMPLE_RATE, read_wav, to_wav


def tone(seconds=0.5, level=0.2):
    """A tone with half a second of silence on each side."""
    t = np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    pad = np.zeros(SAMPLE_RATE // 2)
    return to_wav(np.concatenate([pad, level * np.sin(2 * np.pi * 220 * t), pad]))


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        yield client


@pytest.fixture
def voice(client):
    response = client.post("/api/recordings", json={"name": " Abuela "})
    assert response.status_code == 201
    return response.json()["id"]


def put(client, voice, clip, data):
    url = f"/api/recordings/{voice}/clips/{clip}"
    return client.put(url, content=data, headers={"Content-Type": "audio/wav"})


def test_record_play_and_delete(client, voice):
    assert put(client, voice, "45", tone()).status_code == 204
    assert client.get("/api/recordings").json() == [
        {"id": voice, "name": "Abuela", "clips": ["45"]}
    ]
    listed = client.get("/api/voices").json()[-1]
    assert (listed["id"], listed["label"], listed["recorded"]) == (voice, "Abuela · grabada", True)

    audio = client.get("/api/speech", params={"voice": voice, "text": "45. 4, 5."})
    assert audio.status_code == 200 and audio.headers["cache-control"] == "no-cache"
    samples = read_wav(audio.content)
    assert 0.5 < len(samples) / SAMPLE_RATE < 0.9  # silence trimmed
    assert np.abs(samples).max() > 0.85  # loudness evened out
    assert client.get(f"/api/recordings/{voice}/clips/45").content == audio.content

    assert client.delete(f"/api/recordings/{voice}").status_code == 204
    assert client.get("/api/recordings").json() == []
    assert client.delete(f"/api/recordings/{voice}").status_code == 404


def test_names_and_missing_clips_use_the_default_voice(client, voice, monkeypatch, tmp_path):
    said = []

    def speech(info, text, speed):
        said.append((info.id, text))
        path = tmp_path / "generated.wav"
        path.write_bytes(tone(1))
        return path

    monkeypatch.setattr(client.app.state.voices, "speech", speech)
    put(client, voice, "line", tone())

    def ask(text):
        response = client.get("/api/speech", params={"voice": voice, "text": text})
        assert response.status_code == 200
        with wave.open(io.BytesIO(response.content)) as wav:
            return wav.getnframes() / wav.getframerate()

    assert ask("¡Línea!") < 1
    assert ask("¡Línea de Ana!") > 2.5
    ask("7. 7.")
    ask("¡Bingo de Ana!")
    assert said == [
        ("davefx", "De Ana."),
        ("davefx", "7. 7."),
        ("davefx", "¡Bingo de Ana!"),
    ]


def test_bad_uploads_keep_the_previous_take(client, voice):
    put(client, voice, "1", tone())
    good = client.get(f"/api/recordings/{voice}/clips/1").content
    for bad in (b"nope", tone(level=0), tone(seconds=20)):
        assert put(client, voice, "1", bad).status_code == 422
    assert client.get(f"/api/recordings/{voice}/clips/1").content == good
    assert put(client, voice, "91", tone()).status_code == 404


@pytest.mark.parametrize("voice_id", ["rec-00000000", "rec-..", "..", "%2e%2e", "voices"])
def test_ids_cannot_leave_the_folder(client, voice_id):
    assert client.delete(f"/api/recordings/{voice_id}").status_code in (404, 405)
    assert client.get("/api/speech", params={"voice": voice_id, "text": "1"}).status_code == 404
