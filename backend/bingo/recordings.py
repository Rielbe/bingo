"""Voices recorded at home: one WAV per number, plus "línea" and "bingo"."""

import io
import json
import os
import re
import secrets
import shutil
import tempfile
import wave
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from .game import BALLS

SAMPLE_RATE = 22050
"""Same rate as the default voice, so both can be joined in one audio."""

MAX_SECONDS = 15
CLIPS = [*(str(n) for n in range(1, BALLS + 1)), "line", "bingo"]


class RecordingNotFound(Exception):
    pass


class BadClip(Exception):
    """The uploaded audio cannot be used."""


class Recording(BaseModel):
    id: str
    name: str
    clips: list[str]


class Recordings:
    def __init__(self, data_dir: Path) -> None:
        self._root = data_dir / "recordings"
        self._root.mkdir(parents=True, exist_ok=True)

    def all(self) -> list[Recording]:
        folders = sorted(self._root.glob("rec-*/voice.json"), key=lambda p: p.stat().st_mtime)
        return [self.get(p.parent.name) for p in folders]

    def get(self, voice_id: str) -> Recording:
        folder = self._folder(voice_id)
        name = json.loads((folder / "voice.json").read_text("utf-8"))["name"]
        clips = [c for c in CLIPS if (folder / f"{c}.wav").exists()]
        return Recording(id=voice_id, name=name, clips=clips)

    def create(self, name: str) -> Recording:
        voice_id = f"rec-{secrets.token_hex(4)}"
        folder = self._root / voice_id
        folder.mkdir()
        (folder / "voice.json").write_text(json.dumps({"name": name}), "utf-8")
        return self.get(voice_id)

    def delete(self, voice_id: str) -> None:
        shutil.rmtree(self._folder(voice_id))

    def clip(self, voice_id: str, clip: str) -> Path | None:
        """Path to the clip, or None if it has not been recorded yet."""
        path = self._folder(voice_id) / f"{clip}.wav"
        return path if clip in CLIPS and path.exists() else None

    def save_clip(self, voice_id: str, clip: str, data: bytes) -> None:
        folder = self._folder(voice_id)
        if clip not in CLIPS:
            raise RecordingNotFound(clip)
        audio = clean(read_wav(data))
        # Write to a temp file and rename, so a good take is never left broken.
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(to_wav(audio))
            os.replace(tmp, folder / f"{clip}.wav")
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _folder(self, voice_id: str) -> Path:
        # The id comes from the URL: it must never point outside the root.
        folder = self._root / voice_id
        if not re.fullmatch(r"rec-[0-9a-f]{8}", voice_id) or not folder.is_dir():
            raise RecordingNotFound(voice_id)
        return folder


def read_wav(data: bytes) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data)) as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, SAMPLE_RATE):
                raise BadClip("El audio no tiene el formato esperado.")
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError) as error:
        raise BadClip("El audio no se puede leer.") from error
    audio = np.frombuffer(frames, "<i2").astype(np.float32) / 32768
    if len(audio) > MAX_SECONDS * SAMPLE_RATE:
        raise BadClip(f"La grabación dura más de {MAX_SECONDS} segundos.")
    return audio


def to_wav(audio: np.ndarray) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return file.getvalue()


def clean(audio: np.ndarray) -> np.ndarray:
    """Trim the silence at both ends and even out the loudness."""
    step = SAMPLE_RATE // 50
    blocks = audio[: len(audio) // step * step].reshape(-1, step)
    loudness = np.sqrt((blocks**2).mean(axis=1))
    if not len(loudness) or loudness.max() < 0.005:
        raise BadClip("No se ha oído nada. Acércate al micrófono y repítelo.")
    voiced = np.flatnonzero(loudness > loudness.max() * 0.06)
    # Keep a little margin: soft consonants fall below the threshold.
    start = max(voiced[0] - 5, 0) * step
    end = (voiced[-1] + 9) * step
    audio = audio[start:end]
    # A percentile rather than the peak, so a stray click does not set the level.
    audio = np.clip(audio * (0.9 / np.percentile(np.abs(audio), 99.8)), -1, 1)
    fade = np.linspace(0, 1, SAMPLE_RATE // 200, dtype=np.float32)
    audio[: len(fade)] *= fade
    audio[-len(fade) :] *= fade[::-1]
    return audio


def join(first: Path, second: Path, gap: float = 0.15) -> bytes:
    """Two WAV files in a row, with a short pause in between."""
    silence = np.zeros(int(SAMPLE_RATE * gap), np.float32)
    parts = [read_wav(first.read_bytes()), silence, _read_any_length(second)]
    return to_wav(np.concatenate(parts))


def _read_any_length(path: Path) -> np.ndarray:
    with wave.open(str(path)) as wav:
        return np.frombuffer(wav.readframes(wav.getnframes()), "<i2").astype(np.float32) / 32768
