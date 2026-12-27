# Bingo en familia

Spanish 90-ball bingo to play from a single screen: with paper cards (the app
draws and calls the balls) or with on-screen cards that mark themselves. The
interface and the voices are in Spanish.

- **`backend/`**: Python with FastAPI. Handles the rules, the history (SQLite)
  and the voices, generated locally with
  [Piper](https://github.com/OHF-voice/piper1-gpl) and
  [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), or online with
  [edge-tts](https://github.com/rany2/edge-tts).
- **`frontend/`**: Vue 3, TypeScript and Vite.
- **`legacy/`**: the original version, in plain HTML and JavaScript.

## Requirements

[uv](https://docs.astral.sh/uv/), Node 22 or later and npm.

## Play

```sh
cd frontend && npm install && npm run build
cd ../backend && uv run uvicorn bingo.app:app
```

Open <http://127.0.0.1:8000>. The first time a voice is chosen its model is
downloaded (60-115 MB with Piper, 354 MB for all the Kokoro ones); after that it works offline.

To connect from another device at home, add `--host 0.0.0.0`. There are no
users or passwords, so do not expose it to the internet.

The screen stays on during a game, even if paused. Browsers only allow this
on `localhost` or over HTTPS, so other devices follow their own screen timeout.

## Development

In VS Code, run **Bingo (all)** from the Run and Debug panel. Or use two
terminals:

```sh
cd backend && uv run uvicorn bingo.app:app --reload
cd frontend && npm run dev
```

Backend tests and linting: `uv run pytest` and `uv run ruff check .`

## Voices

The catalogue is `VOICES`, in `backend/bingo/voices.py`. To add another one,
use the name of any [Piper voice](https://huggingface.co/rhasspy/piper-voices).
The engines themselves are in `backend/bingo/engines.py`.

The Microsoft voices are free and need no account, but use an unofficial
service that may stop working, and send Microsoft the text they speak,
including winners' names. Without internet, the default voice takes over.

**Grabar una voz**, in the voice settings, records someone's own voice. Missing
clips and winners' names use the default generated voice. Browsers only allow
the microphone on `localhost` or over HTTPS, so record on the computer running
the app.

Games, recordings, models and generated audio are stored in `backend/data/`, or in the
folder set by the `BINGO_DATA` variable.

Piper is licensed under GPL-3.0, the Kokoro model under Apache 2.0, and each voice has its own licence; check them
before distributing the app.
