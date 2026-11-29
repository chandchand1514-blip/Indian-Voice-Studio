FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2 \
    TORCH_NUM_THREADS=2 \
    HF_HOME=/opt/huggingface

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install the CPU-only PyTorch wheel to avoid downloading CUDA libraries.
RUN pip install --no-cache-dir "torch==2.6.0+cpu" --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m spacy download en_core_web_sm

# Keep the model in the image so Cloud Run does not download weights on each cold start.
RUN pip install --no-cache-dir -U huggingface_hub \
    && hf download Oomni/mithi-v2-flash --local-dir /opt/mithi-v2-flash

COPY app.py .
ENV MITHI_MODEL_DIR=/opt/mithi-v2-flash
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}"]
