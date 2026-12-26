"""Voices: catalogue, model downloads and on-disk audio cache."""

import hashlib
import logging
import os
import tempfile
import threading
from collections import defaultdict
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from .engines import (
    SENTENCE_SILENCE,
    EdgeEngine,
    Engine,
    KokoroEngine,
    PiperEngine,
    Speaker,
    SpeechFailed,
    Synth,
)
from .game import BALLS, ball_phrase

log = logging.getLogger(__name__)

PIPER = PiperEngine()
KOKORO = KokoroEngine()
EDGE = EdgeEngine()


@dataclass(frozen=True)
class VoiceInfo:
    id: str
    label: str
    model: str
    size_mb: int
    """Download size, to warn about it before choosing the voice."""
    speaker: Speaker = None
    engine: Engine = PIPER


VOICES = {
    v.id: v
    for v in (
        VoiceInfo("davefx", "Dave · España", "es_ES-davefx-medium", 63),
        VoiceInfo("sharvard-f", "Sharvard, mujer · España", "es_ES-sharvard-medium", 77, 1),
        VoiceInfo("sharvard-m", "Sharvard, hombre · España", "es_ES-sharvard-medium", 77, 0),
        VoiceInfo("carlfm", "Carl · España", "es_ES-carlfm-medium", 63),
        VoiceInfo("claude", "Claude · México", "es_MX-claude-high", 63),
        VoiceInfo("daniela", "Daniela · Argentina", "es_AR-daniela-high", 114),
        VoiceInfo("dora", "Dora, mujer · Kokoro", "kokoro-v1.0", 354, "ef_dora", KOKORO),
        VoiceInfo("alex", "Alex, hombre · Kokoro", "kokoro-v1.0", 354, "em_alex", KOKORO),
        VoiceInfo("santa", "Santa, hombre · Kokoro", "kokoro-v1.0", 354, "em_santa", KOKORO),
        VoiceInfo("alvaro", "Álvaro, hombre · España", "es-ES-AlvaroNeural", 0, engine=EDGE),
        VoiceInfo("elvira", "Elvira, mujer · España", "es-ES-ElviraNeural", 0, engine=EDGE),
        VoiceInfo("ximena", "Ximena, mujer · España", "es-ES-XimenaNeural", 0, engine=EDGE),
    )
}


DEFAULT_VOICE = VOICES["davefx"]
"""Also fills in for whatever a recorded voice is missing."""


class VoiceNotReady(Exception):
    """The voice model has not been downloaded yet."""


class Voices:
    def __init__(self, data_dir: Path) -> None:
        self._models = data_dir / "voices"
        self._audio = data_dir / "audio"
        self._models.mkdir(parents=True, exist_ok=True)
        self._audio.mkdir(parents=True, exist_ok=True)
        self._loaded: dict[str, Synth] = {}
        # One per model, so a long download does not block the other voices.
        self._load_locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._synth_lock = threading.Lock()
        self._warm_lock = threading.Lock()
        self._warm_target: tuple[str, float] | None = None
        self._warm_thread: threading.Thread | None = None
        self._stop = threading.Event()

    def is_ready(self, voice: VoiceInfo) -> bool:
        return voice.engine.is_installed(voice.model, self._models)

    def prepare(self, voice: VoiceInfo, speed: float) -> None:
        """Download the voice if missing and generate all 90 numbers in the background."""
        self._load(voice, download=True)
        with self._warm_lock:
            self._warm_target = (voice.id, speed)
            if self._warm_thread is None and not self._stop.is_set():
                self._warm_thread = threading.Thread(target=self._warm, name="voice-warmup")
                self._warm_thread.start()

    def speech(self, voice: VoiceInfo, text: str, speed: float) -> Path:
        """Path to the audio for the text, generating it if not cached."""
        key = f"{voice.model}|{voice.speaker}|{speed:.2f}|{SENTENCE_SILENCE}|{text}"
        path = self._audio / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}{voice.engine.suffix}"
        if path.exists():
            return path
        synth = self._load(voice, download=False)
        # Local engines take turns on the CPU; online ones only wait on the network.
        with nullcontext() if voice.engine.online else self._synth_lock:
            if not path.exists():
                self._write(synth, voice, text, speed, path)
        return path

    def close(self) -> None:
        self._stop.set()
        if thread := self._warm_thread:
            thread.join()

    def _load(self, voice: VoiceInfo, *, download: bool) -> Synth:
        with self._load_locks[voice.model]:
            if voice.model not in self._loaded:
                if not self.is_ready(voice):
                    if not download:
                        raise VoiceNotReady(voice.id)
                    log.info("Downloading voice %s", voice.model)
                    voice.engine.download(voice.model, self._models)
                self._loaded[voice.model] = voice.engine.load(voice.model, self._models)
            return self._loaded[voice.model]

    @staticmethod
    def _write(synth: Synth, voice: VoiceInfo, text: str, speed: float, path: Path) -> None:
        # Write to a temp file and rename, so partial audio is never served.
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                synth(text, voice.speaker, speed, file)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _warm(self) -> None:
        """If the voice changes midway, carry on with the latest choice."""
        while True:
            with self._warm_lock:
                target, self._warm_target = self._warm_target, None
                if target is None or self._stop.is_set():
                    self._warm_thread = None
                    return
            voice_id, speed = target
            try:
                for ball in range(1, BALLS + 1):
                    if self._stop.is_set() or self._warm_target is not None:
                        break
                    self.speech(VOICES[voice_id], ball_phrase(ball), speed)
                    # Leave a gap so a ball being called right now goes first.
                    self._stop.wait(0.02)
            except SpeechFailed as error:
                log.warning("Could not prepare the numbers for %s: %s", voice_id, error)
            except Exception:
                log.exception("Could not prepare the numbers for %s", voice_id)
