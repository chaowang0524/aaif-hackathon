# Whisper server (voice remarks)

Server side of GAIK's `whisper_local` transcriber. Runs on a rented GPU instance (Verda); the app
calls it through GAIK `Transcriber(transcription_model="whisper_local")`.

```bash
# on the GPU instance (CUDA 12 + cuDNN 9 image)
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
WHISPER_KEY=$(openssl rand -hex 16) .venv/bin/uvicorn server:app --host 0.0.0.0 --port 8000
```
Check: `curl http://<host>:8000/health`. On the laptop set `LOCAL_TRANSCRIBER_API_BASE=http://<host>:8000`
and `LOCAL_TRANSCRIBER_KEY=<the key>` in `.env`.

Privacy: audio is written to a temp file only for the duration of the request and is not logged or kept.
Plain HTTP + shared key is a demo setup; production needs TLS and the host inside the organisation's network.
