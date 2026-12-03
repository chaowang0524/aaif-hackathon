"""Self-hosted Whisper for voice remarks: the server side of GAIK's `whisper_local` transcriber.

GAIK's client (gaik/software_components/transcriber/whisper_local.py) calls
    GET  /health
    POST /transcribe   multipart `file` + form fields (language, initial_prompt, ...), header `key`
and reads `text` and `segments` from the JSON answer. This file implements exactly that, nothing more
(no diarization). Audio is transcribed in memory/temp and not stored.

Run on a GPU host (see README.md here):
    WHISPER_KEY=<secret> uvicorn server:app --host 0.0.0.0 --port 8000
Env: WHISPER_KEY (required), WHISPER_MODEL (default large-v3), WHISPER_DEVICE (cuda), WHISPER_COMPUTE (float16)
"""

import hmac
import os
import tempfile

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from faster_whisper import WhisperModel

KEY = os.environ["WHISPER_KEY"]
MODEL_NAME = os.getenv("WHISPER_MODEL", "large-v3")
model = WhisperModel(MODEL_NAME, device=os.getenv("WHISPER_DEVICE", "cuda"),
                     compute_type=os.getenv("WHISPER_COMPUTE", "float16"))
app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_NAME}


@app.post("/transcribe")
def transcribe(file: UploadFile = File(...), language: str = Form("auto"),
               initial_prompt: str | None = Form(None), key: str = Header("")):
    if not hmac.compare_digest(key, KEY):
        raise HTTPException(401, "bad key")
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(file.filename or "")[1]) as tmp:
        tmp.write(file.file.read())
        tmp.flush()
        segs, info = model.transcribe(tmp.name, language=None if language in ("auto", "") else language,
                                      initial_prompt=initial_prompt or None, vad_filter=True)
        segments = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segs]
    return {"text": " ".join(s["text"] for s in segments), "segments": segments,
            "language": info.language}
