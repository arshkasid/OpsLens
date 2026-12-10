# syntax=docker/dockerfile:1
# Stage 1: build a virtualenv with opslens + the ml extra, and pre-download models.
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FASTEMBED_CACHE_PATH=/opt/models

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[ml]"

# Pre-download the embedding model and the cross-encoder so containers start offline-fast.
# Models match the defaults in src/opslens (BAAI/bge-small-en-v1.5 and
# Xenova/ms-marco-MiniLM-L-6-v2); update here if those defaults change.
RUN python - <<'PY'
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

list(TextEmbedding("BAAI/bge-small-en-v1.5").embed(["warmup"]))
list(TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2").rerank("q", ["d"]))
PY

# Stage 2: runtime image.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/opt/models \
    HF_HUB_OFFLINE=1 \
    OPSLENS_CORPUS=/data \
    OPSLENS_CACHE_DIR=/tmp/opslens_cache

RUN groupadd --system --gid 10001 opslens \
 && useradd --system --uid 10001 --gid opslens --no-create-home --shell /usr/sbin/nologin opslens \
 && mkdir /data \
 && chown opslens:opslens /data

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/models /opt/models
# Sample corpus as a fallback; mount your own at /data to override.
COPY --chown=opslens:opslens data /data

USER opslens
WORKDIR /data
EXPOSE 8000

# The MCP endpoint is POST-only, so a plain TCP connect is the portable liveness probe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import socket; socket.create_connection(('127.0.0.1', 8000), 3).close()"

ENTRYPOINT ["opslens"]
CMD ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]
