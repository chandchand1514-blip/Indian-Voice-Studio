import os
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from huggingface_hub import snapshot_download
from pydantic import BaseModel, Field

MODEL_ID = "Oomni/mithi-v1-flash"
MODEL_DIR = Path(os.getenv("MODEL_DIR", "/app/model"))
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
    snapshot_download(repo_id=MODEL_ID, local_dir=str(MODEL_DIR))
    from mithi_tts import Mithi
    tts = Mithi(str(MODEL_DIR), device="cpu")

@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": tts is not None}

@app.post("/api/generate")
def generate(req: GenerateRequest):
    if tts is None:
        raise HTTPException(status_code=503, detail="Voice model is still loading.")
    if req.lang not in {"hi", "en", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te"}:
        raise HTTPException(status_code=400, detail="Unsupported language.")
    if req.voice not in {"satvik", "charvi"}:
        raise HTTPException(status_code=400, detail="Unsupported voice.")
    try:
        audio = tts.synthesize(req.text, lang=req.lang, voice=req.voice)
        samples = np.asarray(audio, dtype=np.float32).squeeze()
        if req.speed != 1.0:
            samples = librosa.effects.time_stretch(samples, rate=req.speed)
        fd, output_path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        sf.write(output_path, samples, 24000, subtype="PCM_16")
        return FileResponse(output_path, media_type="audio/wav", filename="indian-voice-studio.wav", background=None)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Audio generation failed: {exc}")
