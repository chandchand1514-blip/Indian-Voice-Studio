import os
import tempfile
import subprocess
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

# Microsoft Edge's online neural voices: no large model is loaded into Render RAM.
VOICES = {
    "hi": {"satvik": "hi-IN-MadhurNeural", "charvi": "hi-IN-SwaraNeural"},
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
    return {"status": "ok", "engine": "Edge Neural TTS", "languages": list(VOICES)}

@app.post("/api/generate")
async def generate(req: GenerateRequest):
    language_voices = VOICES.get(req.lang)
    if not language_voices:
        raise HTTPException(status_code=400, detail="Unsupported language.")
    voice_name = language_voices.get(req.voice)
    if not voice_name:
        raise HTTPException(status_code=400, detail="Unsupported voice.")

    mp3_path = None
    wav_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            mp3_path = f.name
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = f.name

        rate_percent = round((req.speed - 1.0) * 100)
        rate = f"{rate_percent:+d}%"
        communicate = edge_tts.Communicate(req.text, voice_name, rate=rate)
        await communicate.save(mp3_path)

        result = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path,
             "-acodec", "pcm_s16le", "-ar", "24000", wav_path],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode != 0 or not Path(wav_path).exists() or Path(wav_path).stat().st_size == 0:
            raise RuntimeError(result.stderr[-1000:] or "Audio conversion failed.")

        os.unlink(mp3_path)
        mp3_path = None
        return FileResponse(
            wav_path,
            media_type="audio/wav",
            filename="indian-voice-studio.wav",
            background=BackgroundTask(os.unlink, wav_path),
        )
    except HTTPException:
        raise
    except Exception as exc:
        for path in (mp3_path, wav_path):
            if path and os.path.exists(path):
                os.unlink(path)
        raise HTTPException(status_code=502, detail=f"Voice generation failed: {exc}")
