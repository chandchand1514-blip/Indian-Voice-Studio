import io
import os
import resource
import subprocess
import sys
import threading
from contextlib import nullcontext

import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

ENGINE = None
MEMORY_STAGES = {}
QUANTIZATION_STATUS = "disabled"
ENGINE_LOAD_LOCK = threading.Lock()
ENGINE_LOCK = threading.Lock()
SAMPLE_RATE = 24000

VOICES = {
    "satvik": "male", "anirban": "male", "nakul": "male",
    "vasant": "male", "siddhant": "male",
    "charvi": "female", "ahana": "female", "vaidehi": "female",
    "malini": "female", "jahnavi": "female",
}
LANGUAGES = {"hi", "en", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te"}


def current_rss_mib():
    # Read the process's current resident set size without adding a dependency.
    try:
        with open("/proc/self/status", encoding="utf-8") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    return None


def record_memory(stage):
    MEMORY_STAGES[stage] = current_rss_mib()


def memory_stats():
    # ru_maxrss is peak RSS; current RSS is reported separately.
    peak_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "current_rss_mib": current_rss_mib(),
        "peak_rss_mib": round(peak_kib / 1024, 1),
        "memory_stages_mib": dict(MEMORY_STAGES),
    }


def get_engine():
    """Load Mithi only when the first synthesis request arrives."""
    global ENGINE, QUANTIZATION_STATUS
    if ENGINE is not None:
        return ENGINE

    with ENGINE_LOAD_LOCK:
        if ENGINE is not None:
            return ENGINE

        import torch

        threads = max(1, int(os.getenv("TORCH_NUM_THREADS", "1")))
        torch.set_num_threads(threads)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            # PyTorch only permits setting inter-op threads before parallel work.
            pass

        record_memory("after_torch_import")
        model_dir = os.getenv("MITHI_MODEL_DIR", "/opt/mithi-v2-flash")
        sys.path.insert(0, model_dir)
        from run import Mithi

        ENGINE = Mithi(device="cpu")
        record_memory("after_model_load")

        # Optional experiment: dynamically quantize Linear layers to INT8.
        # Disabled by default; only enable in the isolated smoke-test container.
        if os.getenv("MITHI_DYNAMIC_INT8", "0") == "1":
            originals = {name: getattr(ENGINE, name) for name in ("kokoro", "writer", "text_enc")}
            try:
                quantized = {
                    name: torch.ao.quantization.quantize_dynamic(
                        module, {torch.nn.Linear}, dtype=torch.qint8
                    )
                    for name, module in originals.items()
                }
                for name, module in quantized.items():
                    setattr(ENGINE, name, module)
                QUANTIZATION_STATUS = "int8_linear_enabled"
                record_memory("after_int8_quantization")
            except Exception as exc:
                for name, module in originals.items():
                    setattr(ENGINE, name, module)
                QUANTIZATION_STATUS = f"unsupported: {type(exc).__name__}"
        return ENGINE


app = FastAPI(title="Indian Voice Studio - Mithi v2 Flash (lazy CPU test)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: str = "hi"
    voice: str = "satvik"
    speed: float = Field(default=1.0, ge=0.7, le=1.3)


def synthesize(req: GenerateRequest) -> bytes:
    engine = get_engine()
    with ENGINE_LOCK:
        # Inference-only mode avoids retaining autograd graphs.
        import torch
        with torch.inference_mode():
            audio = engine.synthesize(req.text, lang=req.lang, voice=req.voice)
        record_memory("after_synthesis")

    wav_buffer = io.BytesIO()
    sf.write(wav_buffer, audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")
    wav_bytes = wav_buffer.getvalue()

    if abs(req.speed - 1.0) < 0.001:
        return wav_bytes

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
        "status": "ready" if ENGINE is not None else "not_loaded",
        "engine": "Mithi v2 Flash CPU",
        "languages": sorted(LANGUAGES),
        "voices": list(VOICES),
        "threads": int(os.getenv("TORCH_NUM_THREADS", "1")),
        "quantization": QUANTIZATION_STATUS,
        **memory_stats(),
    }


@app.post("/api/generate")
async def generate(req: GenerateRequest):
    if req.lang not in LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language.")
    if req.voice not in VOICES:
        raise HTTPException(status_code=400, detail="Unsupported Mithi voice.")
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
