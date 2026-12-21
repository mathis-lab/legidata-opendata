# Image legidata-api : front Vite + API FastAPI (lecture seule sur le schéma marts).
# Contexte = racine du repo (workspace uv, un seul uv.lock) :
#   docker build -f kube/systems/api/app/Dockerfile -t legidata-api .

# 1) Front (Preact) → web/dist
FROM node:24.22.1-alpine AS web
WORKDIR /src/web
COPY kube/systems/api/app/web/package.json kube/systems/api/app/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY kube/systems/api/app/web/ ./
RUN npm run build

# 2) venv de l'app, versions de uv.lock
FROM python:3.13.17-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY kube/systems/pipeline/app/pyproject.toml kube/systems/pipeline/app/
COPY kube/systems/api/app/pyproject.toml kube/systems/api/app/
COPY kube/systems/mcp/app/pyproject.toml kube/systems/mcp/app/
RUN uv sync --frozen --no-dev --package legidata-api --no-install-workspace
COPY kube/systems/api/app/ kube/systems/api/app/
RUN uv sync --frozen --no-dev --package legidata-api --no-editable
COPY --from=web /src/web/dist /app/.venv/lib/python3.13/site-packages/legidata_api/static

# 3) Runtime : même base Python, utilisateur non root (PSA restricted)
FROM python:3.13.17-slim
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# Le venv doit être construit au même chemin (/app) : ses scripts ont un shebang absolu.
RUN uvicorn --version && python -c "import legidata_api.app"
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "legidata_api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
