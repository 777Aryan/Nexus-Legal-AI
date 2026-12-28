FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1 \
    NEXUS_STATIC_EXPORT=1 \
    NEXT_PUBLIC_API_BASE_URL=""
RUN npm run build -- --webpack

FROM python:3.14-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=2 \
    OPENBLAS_NUM_THREADS=1 \
    NEXUS_STATIC_DIR=/app/web \
    PORT=8080
WORKDIR /app
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl libgomp1 libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system nexus \
    && useradd --system --gid nexus --create-home nexus
COPY requirements-local.lock ./
RUN pip install --no-cache-dir -r requirements-local.lock
COPY src/ ./src/
COPY --from=frontend /build/out/ ./web/
COPY --chown=nexus:nexus data/public_judgments/ ./data/public_judgments/
COPY --chown=nexus:nexus data/chroma_public_judgments/ ./data/chroma_public_judgments/
COPY data/models/t5-small/ ./data/models/t5-small/
COPY data/models/all-MiniLM-L6-v2/ ./data/models/all-MiniLM-L6-v2/
COPY data/models/ATTRIBUTION.md data/models/SHA256SUMS ./data/models/
RUN if [ ! -f data/models/t5-small/decoder.onnx ]; then \
      curl --fail --silent --show-error --location --retry 2 --max-time 180 \
        https://huggingface.co/google-t5/t5-small/resolve/df1b051/onnx/decoder_model_quantized.onnx \
        --output data/models/t5-small/decoder.onnx; \
    fi && sha256sum --check data/models/SHA256SUMS
COPY LICENSE ./
USER nexus
CMD ["sh", "-c", "exec python -m uvicorn src.api.main:app --host 0.0.0.0 --port \"$PORT\""]
