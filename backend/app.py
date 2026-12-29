import asyncio
import os
import tempfile
import subprocess
import threading
from pathlib import Path

import edge_tts
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

app = FastAPI(title="Indian Voice Studio API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Piper runs locally on the Render instance for Hindi. A single inference at a
# time keeps peak RAM predictable on the Free instance.
PIPER_DIR = Path(os.getenv("PIPER_VOICE_DIR", "/opt/piper-voices"))
PIPER_MODELS = {
    "satvik": PIPER_DIR / "hi" / "hi_IN" / "pratham" / "medium" / "hi_IN-pratham-medium.onnx",
    "charvi": PIPER_DIR / "hi" / "hi_IN" / "priyamvada" / "medium" / "hi_IN-priyamvada-medium.onnx",
}
piper_lock = threading.Lock()

# Existing online voices are retained for the other Indian languages.
VOICES = {
    "en": {"satvik": "en-IN-PrabhatNeural", "charvi": "en-IN-NeerjaNeural"},
    "bn": {"satvik": "bn-IN-BashkarNeural", "charvi": "bn-IN-TanishaaNeural"},
    "gu": {"satvik": "gu-IN-NiranjanNeural", "charvi": "gu-IN-DhwaniNeural"},
    "kn": {"satvik": "kn-IN-GaganNeural", "charvi": "kn-IN-SapnaNeural"},
    "ml": {"satvik": "ml-IN-MidhunNeural", "charvi": "ml-IN-SobhanaNeural"},
    "mr": {"satvik": "mr-IN-ManoharNeural", "charvi": "mr-IN-AarohiNeural"},
    "or": {"satvik": "or-IN-SukantNeural", "charvi": "or-IN-SupriyaNeural"},
    "pa": {"satvik": "pa-IN-OjasNeural", "charvi": "pa-IN-VaaniNeural"},
    "ta": {"satvik": "ta-IN-ValluvarNeural", "charvi": "ta-IN-PallaviNeural"},
    "te": {"satvik": "te-IN-MohanNeural", "charvi": "te-IN-ShrutiNeural"},
}


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    lang: str = "hi"
    voice: str = "satvik"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)


@app.get("/health")
def health():
    hindi_ready = all(path.is_file() for path in PIPER_MODELS.values())
    return {
        "status": "ok",
        "engine": "Piper local Hindi + Edge Neural TTS for other languages",
        "hindiLocalReady": hindi_ready,
        "languages": ["hi", *VOICES.keys()],
    }


def run_piper(text: str, voice: str, speed: float, output_path: str):
    model_path = PIPER_MODELS[voice]
    if not model_path.is_file():
        raise RuntimeError(f"Hindi voice model is missing: {model_path.name}")
    # Piper's length scale is inverse to speaking speed.
    length_scale = 1.0 / speed
    with piper_lock:
        result = subprocess.run(
            [
                "python", "-m", "piper",
                "--model", str(model_path),
                "--output_file", output_path,
                "--length-scale", str(length_scale),
            ],
            input=text,
            capture_output=True,
            text=True,
            timeout=180,
            env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
        )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-1200:] or "Piper voice generation failed.")


@app.post("/api/generate")
async def generate(req: GenerateRequest):
    if req.lang == "hi":
        if req.voice not in PIPER_MODELS:
            raise HTTPException(status_code=400, detail="Unsupported Hindi voice.")
        engine = "piper"
        voice_name = None
    else:
        language_voices = VOICES.get(req.lang)
        if not language_voices:
            raise HTTPException(status_code=400, detail="Unsupported language.")
        voice_name = language_voices.get(req.voice)
        if not voice_name:
            raise HTTPException(status_code=400, detail="Unsupported voice.")
        engine = "edge"

    mp3_path = None
    wav_path = None
    piper_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = f.name

        if engine == "piper":
            piper_path = wav_path
            await asyncio.to_thread(run_piper, req.text, req.voice, req.speed, piper_path)
        else:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                mp3_path = f.name
            rate_percent = round((req.speed - 1.0) * 100)
            communicate = edge_tts.Communicate(
                req.text, voice_name, rate=f"{rate_percent:+d}%"
            )
            await communicate.save(mp3_path)
            result = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path,
                 "-acodec", "pcm_s16le", "-ar", "24000", wav_path],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                raise RuntimeError(result.stderr[-1000:] or "Audio conversion failed.")
            os.unlink(mp3_path)
            mp3_path = None

        if not Path(wav_path).exists() or Path(wav_path).stat().st_size == 0:
            raise RuntimeError("Generated audio file is empty.")

        # Piper already writes WAV. Resample its 22.05 kHz output to the
        # existing API's 24 kHz format so the frontend contract stays intact.
        if engine == "piper":
            converted_path = wav_path + ".converted.wav"
            result = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
                 "-acodec", "pcm_s16le", "-ar", "24000", converted_path],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0 or not Path(converted_path).exists():
                raise RuntimeError(result.stderr[-1000:] or "Audio conversion failed.")
            os.replace(converted_path, wav_path)

        return FileResponse(
            wav_path,
            media_type="audio/wav",
            filename="indian-voice-studio.wav",
            background=BackgroundTask(os.unlink, wav_path),
        )
    except HTTPException:
        raise
    except Exception as exc:
        for path in (mp3_path, wav_path, (wav_path + ".converted.wav") if wav_path else None):
            if path and os.path.exists(path):
                os.unlink(path)
        raise HTTPException(status_code=502, detail=f"Voice generation failed: {exc}")
