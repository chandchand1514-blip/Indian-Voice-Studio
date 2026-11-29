import os
import sys
import tempfile
import threading
import subprocess
from pathlib import Path

import gradio as gr
import numpy as np
import soundfile as sf
import spaces
import torch
from huggingface_hub import snapshot_download

MODEL_ID = os.getenv("MITHI_MODEL_ID", "Oomni/mithi-v2-flash")
SAMPLE_RATE = 24000
LANGUAGES = {
    "Hindi": "hi", "English": "en", "Bengali": "bn", "Gujarati": "gu",
    "Kannada": "kn", "Malayalam": "ml", "Marathi": "mr", "Odia": "or",
    "Punjabi": "pa", "Tamil": "ta", "Telugu": "te",
}
VOICES = {
    "Satvik — Male": "satvik", "Anirban — Male": "anirban",
    "Nakul — Male": "nakul", "Vasant — Male": "vasant",
    "Siddhant — Male": "siddhant", "Charvi — Female": "charvi",
    "Ahana — Female": "ahana", "Vaidehi — Female": "vaidehi",
    "Malini — Female": "malini", "Jahnavi — Female": "jahnavi",
}

MODEL_DIR = snapshot_download(repo_id=MODEL_ID)
sys.path.insert(0, MODEL_DIR)
ENGINE = None
ENGINE_LOCK = threading.Lock()


def requested_gpu_seconds(text, language, voice, speed, oauth_profile=None):
    # Reserve a model-size-aware upper bound; Hugging Face charges the
    # authenticated visitor for actual ZeroGPU execution time.
    chars = len(text or "")
    return min(120, max(20, int(12 + chars * 0.055)))


def load_engine():
    global ENGINE
    if ENGINE is None:
        from run import Mithi
        torch.set_num_threads(max(1, int(os.getenv("TORCH_NUM_THREADS", "2"))))
        ENGINE = Mithi(device="cuda")
    return ENGINE


def account_status(profile: gr.OAuthProfile):
    if profile is None:
        return "Sign in with your Hugging Face account to generate audio. Free accounts have a daily ZeroGPU quota."
    username = getattr(profile, "username", "Hugging Face user")
    return f"Signed in as @{username}. Your personal Hugging Face ZeroGPU quota applies to generation."


@spaces.GPU(duration=requested_gpu_seconds)
def generate_audio(text, language_name, voice_name, speed, oauth_profile: gr.OAuthProfile):
    if oauth_profile is None:
        raise gr.Error("Please sign in with Hugging Face before generating audio.")
    text = (text or "").strip()
    if not text:
        raise gr.Error("Please enter text first.")
    if len(text) > 2000:
        raise gr.Error("Please keep each request under 2,000 characters.")

    language = LANGUAGES.get(language_name)
    voice = VOICES.get(voice_name)
    if not language or not voice:
        raise gr.Error("Please select a supported language and voice.")

    try:
        with ENGINE_LOCK:
            engine = load_engine()
            audio = engine.synthesize(text, lang=language, voice=voice)

        if hasattr(audio, "detach"):
            audio = audio.detach().float().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).squeeze()
        if audio.size == 0:
            raise RuntimeError("The model returned empty audio.")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
            raw_path = handle.name
        sf.write(raw_path, audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")

        if abs(float(speed) - 1.0) > 0.001:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                adjusted_path = handle.name
            result = subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                 "-i", raw_path, "-filter:a", f"atempo={float(speed):.3f}",
                 "-f", "wav", adjusted_path],
                capture_output=True, timeout=60,
            )
            os.unlink(raw_path)
            if result.returncode != 0 or not Path(adjusted_path).exists() or Path(adjusted_path).stat().st_size == 0:
                if Path(adjusted_path).exists():
                    os.unlink(adjusted_path)
                raise RuntimeError("Audio speed adjustment failed.")
            output_path = adjusted_path
        else:
            output_path = raw_path

        duration = len(audio) / SAMPLE_RATE
        return output_path, f"Audio ready • {duration:.1f} seconds • {SAMPLE_RATE // 1000} kHz WAV"
    except gr.Error:
        raise
    except subprocess.TimeoutExpired:
        raise gr.Error("Audio processing timed out. Please try a shorter text.")
    except Exception as exc:
        raise gr.Error(f"Audio generation failed: {str(exc)[:300]}")


with gr.Blocks(title="Indian Voice Studio", theme=gr.themes.Soft(primary_hue="violet")) as demo:
    gr.Markdown("# Indian Voice Studio\n### Natural Indian-language text to speech")
    with gr.Row():
        login = gr.LoginButton()
    account = gr.Markdown("Sign in with Hugging Face to use your personal daily ZeroGPU quota.")
    demo.load(account_status, inputs=None, outputs=account)

    with gr.Column():
        text_input = gr.Textbox(
            label="Enter text",
            placeholder="यहाँ हिंदी या अपनी चुनी हुई भाषा में टेक्स्ट लिखें…",
            lines=7,
            max_lines=14,
            max_length=2000,
        )
        with gr.Row():
            language_input = gr.Dropdown(list(LANGUAGES), value="Hindi", label="Language")
            voice_input = gr.Dropdown(list(VOICES), value="Satvik — Male", label="Voice")
        speed_input = gr.Slider(0.7, 1.3, value=1.0, step=0.05, label="Speaking speed")
        generate_button = gr.Button("Generate Audio", variant="primary")
        status = gr.Markdown()
        audio_output = gr.Audio(label="Listen to your audio", type="filepath")
        download = gr.File(label="Download WAV")

    generate_button.click(
        generate_audio,
        inputs=[text_input, language_input, voice_input, speed_input],
        outputs=[audio_output, status],
        concurrency_limit=1,
    ).then(lambda path: path, inputs=audio_output, outputs=download)

    gr.Markdown(
        "Free Hugging Face accounts currently include 5 minutes of ZeroGPU time per day. "
        "This is GPU execution time, not the duration of the audio. Actual quota is enforced "
        "by Hugging Face for the signed-in account. Availability and queue times can vary."
    )

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1).launch()
