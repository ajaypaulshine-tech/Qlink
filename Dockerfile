# One image for Cloud Run: the React app, built here, served by the FastAPI backend.
# (backend/Dockerfile builds the API alone, for docker compose.)

# ── Frontend ────────────────────────────────────────────────────────────────
FROM node:22-slim AS web
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.ts tsconfig*.json tailwind.config.js postcss.config.js ./
COPY public ./public
COPY src ./src
# The API is on the same origin, so the browser uses a relative address.
ENV VITE_API_BASE_URL=/api/v1 \
    VITE_APP_NAME=AttendanceIQ \
    VITE_APP_VERSION=1.0.0
RUN npm run build

# ── Backend dependencies ────────────────────────────────────────────────────
FROM python:3.12-slim AS api
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv
COPY --from=ghcr.io/astral-sh/uv:0.9.7 /uv /usr/local/bin/
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY backend ./

# ── Runtime: slim image, non-root user ──────────────────────────────────────
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app
# A font with Arabic glyphs, for Arabic item names on printed documents.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 app
COPY --from=api --chown=app:app /app /app
COPY --from=web --chown=app:app /web/dist /app/static
RUN mkdir -p /app/logs /app/temp /app/uploads && chown app:app /app /app/logs /app/temp /app/uploads
USER app
EXPOSE 8080
# Cloud Run says which port to listen on in PORT.
CMD ["sh", "-c", "FASTAPI_PORT=${PORT:-8080} exec python main.py"]
