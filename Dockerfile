# [ADR-6.6] Three-stage Docker build — backend deps, frontend build, slim final image
FROM python:3.11-slim AS backend

WORKDIR /app
COPY pyproject.toml ./
COPY backend/ ./backend/
COPY data/ ./data/
# Optional provider extras, e.g. --build-arg EXTRAS="[sayari]"
ARG EXTRAS=""
RUN pip install --no-cache-dir ".${EXTRAS}"

FROM node:20-slim AS frontend-build

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim

WORKDIR /app
COPY --from=backend /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=backend /usr/local/bin/uvicorn /usr/local/bin/uvicorn
COPY backend/ ./backend/
COPY data/ ./data/
COPY examples/ ./examples/
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

EXPOSE 8000

ENV PYTHONUNBUFFERED=1

CMD ["uvicorn", "backend.api:app", "--host", "0.0.0.0", "--port", "8000"]
