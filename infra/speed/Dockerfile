# syntax=docker/dockerfile:1
# Single-host SATA-Speed demo image: one code revision for both Speed workers
# and the Serving reader; the runtime command differs per Compose service.
#
# Build with BuildKit so infra/speed/Dockerfile.dockerignore is honoured (that
# file replaces the repo-root .dockerignore for this build only).
FROM python:3.14-slim@sha256:38252129834048ebaf378a26f982717f92dc6328708291e8638eb3d9c5940e58

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp1 is required by the xgboost wheel used by the Serving model runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Runtime-only Python dependencies (pinned).
COPY requirements-speed-runtime.txt /app/requirements-speed-runtime.txt
RUN pip install -r /app/requirements-speed-runtime.txt

# Application code. Data, models and secrets are bind-mounted at runtime and
# never baked into the image.
COPY config /app/config
COPY modules /app/modules
COPY scripts /app/scripts
COPY infra/speed/provision_speed_nats.py /app/infra/speed/provision_speed_nats.py

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
# Default command is Serving; Speed workers override it in docker-compose.
CMD ["python", "-m", "uvicorn", "modules.eta.web_demo.app:app", \
     "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]