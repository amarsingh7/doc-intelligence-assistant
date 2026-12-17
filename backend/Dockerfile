# The API in a container. From the repo root: docker compose up -d --build
FROM python:3.14-slim

# No .pyc files in the image; log lines appear at once instead of being buffered.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/huggingface

WORKDIR /app

# 1. Dependencies before code: Docker reuses this layer until requirements.txt
#    changes, so editing a .py file doesn't reinstall PyTorch.
#    PyTorch from its CPU-only index: the default Linux wheel also pulls in
#    CUDA libraries (several GB) that this image has no GPU to use.
COPY requirements.txt .
RUN pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

# 2. Download the embedding model now, so the container starts without internet
#    and without a 90 MB download. HF_HUB_OFFLINE stops it checking for updates.
#    (Changing EMBEDDING_MODEL at run time needs a rebuild after editing embeddings.py.)
COPY embeddings.py .
RUN python -c "import embeddings; embeddings.Embedder()"
ENV HF_HUB_OFFLINE=1

# 3. The code last, because it changes most often. .dockerignore keeps out
#    tests, eval, samples, local data and .env.
COPY . .

# Run as a normal user, not root. The uploads folder is a volume (docker-compose.yml);
# a new named volume copies this folder's owner, so the app can write to it.
RUN useradd --create-home app && mkdir -p /data/uploads && chown app /data/uploads
USER app
ENV UPLOAD_DIR=/data/uploads

EXPOSE 8000
# Docker marks the container "healthy" once /health answers (it checks the database).
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
# --no-access-log: the app logs each request itself, with its duration and request id.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
