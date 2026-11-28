# Indian Voice Studio

A single mobile-friendly website with three pages: Speech to Text, Text to Speech, and Voice Settings.

## Frontend
- Vite static website, suitable for Vercel.
- Set `VITE_API_BASE_URL` to the deployed backend URL.
- Speech recognition uses the browser Web Speech API (`hi-IN`); support and microphone permissions depend on the browser.

## Voice backend
The backend uses [Mithi v1 Flash](https://huggingface.co/Oomni/mithi-v1-flash), an Apache-2.0 text-to-speech model with Satvik (male) and Charvi (female) voices. It supports Hindi and ten other Indian languages and produces 24 kHz WAV audio.

Build and run:
```bash
cd backend
docker build -t indian-voice-studio .
docker run -p 7860:7860 indian-voice-studio
```

The first backend start downloads the model and can take time. CPU inference is supported but speed depends on the host. Free hosting is not guaranteed to be always-on or unlimited.

## Deploy
1. Deploy the repository root as a Vite project on Vercel.
2. Deploy the `backend` folder as a Docker Space or compatible container service.
3. Add `VITE_API_BASE_URL` in Vercel and redeploy.

Audio speed adjustment uses time stretching to preserve pitch; extreme speed changes can still affect perceived audio quality.
