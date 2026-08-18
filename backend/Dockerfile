# Build this from the REPO ROOT (the folder containing both backend/ and
# frontend/), e.g.:  docker build -f backend/Dockerfile .
# docker-compose.yml (at the repo root) already does this correctly.

FROM python:3.12-slim

# System deps needed for Playwright/Chromium (WebConnector) and psycopg2.
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget gnupg ca-certificates \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
    libgbm1 libasound2 libpangocairo-1.0-0 libpango-1.0-0 libcairo2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium

COPY backend/app ./app
COPY backend/scripts ./scripts

# main.py looks for the frontend at ../../frontend relative to app/main.py,
# i.e. one level above /app (this WORKDIR) — put it at /frontend.
COPY frontend /frontend

EXPOSE 8000

# Seed on every boot (idempotent — skips if data already exists) then serve.
CMD ["sh", "-c", "python -m scripts.seed; uvicorn app.main:app --host 0.0.0.0 --port 8000"]
