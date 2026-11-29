import io
import os
import subprocess
import threading
from contextlib import asynccontextmanager

import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

ENGINE = None
ENGINE_LOCK = threading.Lock()
SAMPLE_RATE = 24000

VOICES = {
    "satvik": "male", "anirban": "male", "nakul": "male",
    "vasant": "male", "siddhant": "male",
    "charvi": "female", "ahana": "female", "vaidehi": "female",
    "malini": "female", "jahnavi": "female",
}
LANGUAGES = {"hi", "en", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ENGINE
    import torch

    torch.set_num_threads(max(1, int(os.getenv("TORCH_NUM_THREADS", "2"))))
    model_dir = os.getenv("MITHI_MODEL_DIR", "/opt/mithi-v2-flash")
    import sys
    sys.path.insert(0, model_dir)
    from run import Mithi

    ENGINE = Mithi(device="cpu")
    yield
    ENGINE = None


app = FastAPI(title="Indian Voice Studio - Mithi v2 Flash", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    lang: str = "hi"
    voice: str = "satvik"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)


def synthesize(req: GenerateRequest) -> bytes:
    if ENGINE is None:
        raise RuntimeError("Mithi model is still loading.")
    with ENGINE_LOCK:
        audio = ENGINE.synthesize(req.text, lang=req.lang, voice=req.voice)

    wav_buffer = io.BytesIO()
    sf.write(wav_buffer, audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")
    wav_bytes = wav_buffer.getvalue()

    if abs(req.speed - 1.0) < 0.001:
        return wav_bytes

    # ffmpeg atempo adjusts playback speed while preserving pitch.
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
            "-filter:a", f"atempo={req.speed:.3f}",
            "-f", "wav", "pipe:1",
        ],
        input=wav_bytes,
        capture_output=True,
        timeout=180,
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(result.stderr.decode("utf-8", "ignore")[-800:] or "Audio speed adjustment failed.")
    return result.stdout


@app.get("/health")
def health():
    return {
        "status": "ok" if ENGINE is not None else "loading",
        "engine": "Mithi v2 Flash CPU",
        "languages": sorted(LANGUAGES),
        "voices": list(VOICES),
    }


@app.post("/api/generate")
async def generate(req: GenerateRequest):
    if req.lang not in LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language.")
    if req.voice not in VOICES:
        raise HTTPException(status_code=400, detail="Unsupported Mithi voice.")
    if ENGINE is None:
        raise HTTPException(status_code=503, detail="Voice model is loading. Please retry shortly.")
    try:
        audio = await run_in_threadpool(synthesize, req)
        return Response(
            content=audio,
            media_type="audio/wav",
            headers={"Content-Disposition": 'attachment; filename="indian-voice-studio.wav"'},
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Audio processing timed out. Try a shorter text.")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Voice generation failed: {exc}")
