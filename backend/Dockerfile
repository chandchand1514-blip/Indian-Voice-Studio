FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HF_HOME=/opt/hf-cache
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
# CPU-only PyTorch avoids CUDA packages and reduces the image footprint.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Bundle the Apache-2.0 Mithi Tiny model and its inference code into the image.
RUN hf download Oomni/mithi-tiny --local-dir /opt/mithi-tiny \
    && python -m spacy download en_core_web_sm
COPY app.py .
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}"]
