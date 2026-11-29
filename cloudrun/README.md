# Indian Voice Studio — Mithi v2 Flash on Cloud Run

This is a separate CPU-based deployment target. It does not replace the existing lightweight Edge-TTS backend on Render.

## Runtime design
- Mithi v2 Flash, CPU-only PyTorch.
- 2 vCPU, 4 GiB RAM starting configuration.
- One instance maximum and request concurrency 1, because one model instance serializes synthesis.
- Minimum instances 0, so the service can scale to zero.
- Model weights are downloaded into the container image at build time.
- The API keeps the existing `POST /api/generate` contract and returns 24 kHz WAV.

## Deploy

From the repository root, after installing and authenticating the Google Cloud CLI and selecting a billing-enabled project:

```bash
gcloud run deploy indian-voice-studio-mithi \
  --source ./cloudrun \
  --region asia-south1 \
  --cpu 2 \
  --memory 4Gi \
  --concurrency 1 \
  --max-instances 1 \
  --min 0 \
  --timeout 300 \
  --allow-unauthenticated
```

If deploying from source, Cloud Build uses the Dockerfile in this directory. The first build is large because it installs CPU PyTorch and embeds the Mithi weights. Startup also takes longer while the model is loaded into RAM.

After deployment, test `/health`. Only after the API returns `status: ok` should the frontend's `VITE_API_BASE_URL` be changed to the new Cloud Run URL.

## Important
- This configuration is a starting point, not a guarantee that every request will fit in 4 GiB. Measure memory and latency before opening it to users.
- Cloud Run CPU/RAM are billed by usage; the free tier is limited and aggregated across projects. Do not enable a minimum instance.
- The Mithi model is Apache-2.0, but the Python packages have their own licenses.
- Do not deploy this folder to the existing 512 MiB Render service. The previous Mithi attempt exceeded that service's memory.
