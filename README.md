---
title: Indian Voice Studio
emoji: 🗣️
colorFrom: purple
colorTo: pink
sdk: gradio
sdk_version: 5.49.1
app_file: hf_space_app.py
pinned: false
hf_oauth: true
---

# Indian Voice Studio

Hindi-first text-to-speech using Mithi v2 Flash.

## Hugging Face ZeroGPU deployment

This branch is prepared for a Hugging Face Gradio ZeroGPU Space. Import this repository/branch as a Space and keep the Space public so visitors can access the demo. The Space must be created under an eligible Hugging Face account (verified email and account-age requirements apply).

- The Space uses Hugging Face OAuth through Gradio's built-in LoginButton.
- Each signed-in visitor uses their own Hugging Face ZeroGPU allowance when invoking the Space.
- The app does not store HF passwords or ask visitors to paste API tokens.
- Hugging Face enforces each visitor's quota and queue rules. The free daily allowance is GPU runtime, not the duration of generated audio.
- Requests are limited to 2,000 characters; the ZeroGPU reservation estimate scales with input length.
- Model: [Oomni/mithi-v2-flash](https://huggingface.co/Oomni/mithi-v2-flash), Apache-2.0.

## Voices and languages

Hindi, English, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu. Five male and five female voices.

## Deployment note

The Gradio UI and OAuth login become active only after this branch is deployed as a Hugging Face Space. The existing Render service remains the lightweight Edge TTS fallback and is not the Mithi ZeroGPU runtime.