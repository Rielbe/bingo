"""Text-to-speech engines. Each one knows how to download and run its models."""

import hashlib
import tempfile
import wave
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO, Protocol
from urllib.request import urlopen

import aiohttp
import edge_tts
import numpy as np
from kokoro_onnx import Kokoro
from piper_tts import PiperVoice, SynthesisConfig
from piper_tts.download_voices import download_voice

SENTENCE_SILENCE = 0.25
"""Seconds between the number and its digits."""

Speaker = int | str | None
Synth = Callable[[str, Speaker, float, BinaryIO], None]
"""Writes the audio for (text, speaker, speed) to the file."""


class SpeechFailed(Exception):
    """The engine could not produce the audio."""


class Engine(Protocol):
    suffix: str
    online: bool

    def is_installed(self, model: str, folder: Path) -> bool: ...
    def download(self, model: str, folder: Path) -> None: ...
    def load(self, model: str, folder: Path) -> Synth: ...


class PiperEngine:
    suffix = ".wav"
    online = False

    def is_installed(self, model: str, folder: Path) -> bool:
        return all((folder / f"{model}{ext}").exists() for ext in (".onnx", ".onnx.json"))

    def download(self, model: str, folder: Path) -> None:
        download_voice(model, folder)

    def load(self, model: str, folder: Path) -> Synth:
        voice = PiperVoice.load(folder / f"{model}.onnx")

        def synth(text: str, speaker: Speaker, speed: float, file: BinaryIO) -> None:
            config = SynthesisConfig(
                speaker_id=speaker,
                length_scale=voice.config.length_scale / speed,
                sentence_silence=SENTENCE_SILENCE,
            )
            with wave.open(file, "wb") as wav:
                voice.synthesize_wav(text, wav, syn_config=config)

        return synth


KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
KOKORO_VOICES = "voices-v1.0.bin"
KOKORO_SHA256 = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    KOKORO_VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


class KokoroEngine:
    """A single model shared by all of its speakers."""

    suffix = ".wav"
    online = False

    def is_installed(self, model: str, folder: Path) -> bool:
        return all((folder / name).exists() for name in (f"{model}.onnx", KOKORO_VOICES))

    def download(self, model: str, folder: Path) -> None:
        for name in (f"{model}.onnx", KOKORO_VOICES):
            if not (folder / name).exists():
                fetch(KOKORO_URL + name, folder / name, KOKORO_SHA256[name])

    def load(self, model: str, folder: Path) -> Synth:
        kokoro = Kokoro(str(folder / f"{model}.onnx"), str(folder / KOKORO_VOICES))

        def synth(text: str, speaker: Speaker, speed: float, file: BinaryIO) -> None:
            audio, rate = kokoro.create(
                text, voice=speaker, speed=speed, lang="es", sentence_pause=SENTENCE_SILENCE
            )
            # Same loudness as Piper, which also scales to the peak.
            audio = audio / max(float(np.abs(audio).max()), 1e-8)
            with wave.open(file, "wb") as wav:
                wav.setparams((1, 2, rate, 0, "NONE", ""))
                wav.writeframes((audio * 32767).astype("<i2").tobytes())

        return synth


class EdgeEngine:
    """Microsoft Edge's read-aloud voices: free, but every text is sent to Microsoft."""

    suffix = ".mp3"
    online = True

    def is_installed(self, model: str, folder: Path) -> bool:
        return True

    def download(self, model: str, folder: Path) -> None:
        pass

    def load(self, model: str, folder: Path) -> Synth:
        def synth(text: str, speaker: Speaker, speed: float, file: BinaryIO) -> None:
            rate = f"{round((speed - 1) * 100):+d}%"
            request = edge_tts.Communicate(
                text, model, rate=rate, connect_timeout=4, receive_timeout=8
            )
            try:
                for chunk in request.stream_sync():
                    if chunk["type"] == "audio":
                        file.write(chunk["data"])
            except (aiohttp.ClientError, edge_tts.exceptions.EdgeTTSException, OSError) as error:
                raise SpeechFailed(f"{type(error).__name__}: {error}") from error

        return synth


def fetch(url: str, path: Path, sha256: str) -> None:
    """Download a file, leaving it in place only if it is complete and genuine."""
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix=".download-", dir=path.parent) as folder:
        partial = Path(folder) / path.name
        with urlopen(url, timeout=30) as response, partial.open("wb") as file:
            while block := response.read(1 << 20):
                digest.update(block)
                file.write(block)
        if digest.hexdigest() != sha256:
            raise OSError(f"Checksum mismatch in {url}")
        partial.replace(path)
