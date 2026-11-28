import os
import sys
import tempfile
from pathlib import Path
from starlette.background import BackgroundTask

import librosa
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

MODEL_DIR = Path(os.getenv("MODEL_DIR", "/app/model"))
sys.path.insert(0, str(MODEL_DIR))
torch.set_num_threads(int(os.getenv("TORCH_THREADS", "2")))

app = FastAPI(title="Indian Voice Studio API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
tts = None

class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    lang: str = "hi"
    voice: str = "satvik"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)

@app.on_event("startup")
def load_model():
    global tts
    if not (MODEL_DIR / "mithi_tts").exists():
        raise RuntimeError("Mithi model package is missing from MODEL_DIR.")
    from mithi_tts import Mithi
    tts = Mithi(str(MODEL_DIR), device="cpu")

@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": tts is not None}

@app.post("/api/generate")
def generate(req: GenerateRequest):
    if tts is None:
        raise HTTPException(status_code=503, detail="Voice model is still loading.")
    supported = {"hi", "en", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te"}
    if req.lang not in supported:
        raise HTTPException(status_code=400, detail="Unsupported language.")
    if req.voice not in {"satvik", "charvi"}:
        raise HTTPException(status_code=400, detail="Unsupported voice.")
    output_path = None
    try:
        audio = tts.synthesize(req.text, lang=req.lang, voice=req.voice)
        samples = np.asarray(audio, dtype=np.float32).squeeze()
        if samples.ndim != 1 or samples.size == 0:
            raise ValueError("The model returned empty or invalid audio.")
        if req.speed != 1.0:
            samples = librosa.effects.time_stretch(samples, rate=req.speed)
        fd, output_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        sf.write(output_path, samples, 24000, subtype="PCM_16")
        return FileResponse(
            output_path,
            media_type="audio/wav",
            filename="indian-voice-studio.wav",
            background=BackgroundTask(os.unlink, output_path),
        )
    except Exception as exc:
        if output_path and os.path.exists(output_path):
            os.unlink(output_path)
        raise HTTPException(status_code=500, detail=f"Audio generation failed: {exc}")
