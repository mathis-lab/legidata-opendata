# Image legidata-mcp : serveur MCP (streamable HTTP sans état) au-dessus de l'API legidata.
# Contexte = racine du repo (workspace uv, un seul uv.lock) :
#   docker build -f kube/systems/mcp/app/Dockerfile -t legidata-mcp .

# 1) venv de l'app, versions de uv.lock
FROM python:3.13.17-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY kube/systems/pipeline/app/pyproject.toml kube/systems/pipeline/app/
COPY kube/systems/api/app/pyproject.toml kube/systems/api/app/
COPY kube/systems/mcp/app/pyproject.toml kube/systems/mcp/app/
RUN uv sync --frozen --no-dev --package legidata-mcp --no-install-workspace
COPY kube/systems/mcp/app/ kube/systems/mcp/app/
RUN uv sync --frozen --no-dev --package legidata-mcp --no-editable

# 2) Runtime : même base Python, utilisateur non root (PSA restricted)
FROM python:3.13.17-slim
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# Le venv doit être construit au même chemin (/app) : ses scripts ont un shebang absolu.
RUN python -c "import legidata_mcp.server"
USER 10001:10001
EXPOSE 8000
CMD ["legidata-mcp"]
