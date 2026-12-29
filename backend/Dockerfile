FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Download small CPU-only Hindi Piper voices at build time; inference stays local.
RUN mkdir -p /opt/piper-voices \
    && python -m piper.download_voices hi_IN-pratham-medium --data-dir /opt/piper-voices \
    && python -m piper.download_voices hi_IN-priyamvada-medium --data-dir /opt/piper-voices
COPY app.py .
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}"]
