# Image legidata-pipeline : CLI d'ingestion + projet dbt (CronJobs du ns legidata).
# Contexte = racine du repo (workspace uv, un seul uv.lock) :
#   docker build -f kube/systems/pipeline/app/Dockerfile -t legidata-pipeline .
#   docker run --rm legidata-pipeline legidata sources

FROM python:3.13.17-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dépendances d'abord (cache), versions de uv.lock
COPY pyproject.toml uv.lock ./
COPY kube/systems/pipeline/app/pyproject.toml kube/systems/pipeline/app/
COPY kube/systems/api/app/pyproject.toml kube/systems/api/app/
COPY kube/systems/mcp/app/pyproject.toml kube/systems/mcp/app/
RUN uv sync --frozen --no-dev --package legidata --no-install-workspace
COPY kube/systems/pipeline/app/ kube/systems/pipeline/app/
RUN uv sync --frozen --no-dev --package legidata --no-editable

FROM python:3.13.17-slim
COPY --from=build /app/.venv /app/.venv
COPY kube/systems/pipeline/app/dbt/ /app/dbt/
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 \
    DBT_PROFILES_DIR=/app/dbt DBT_PROJECT_DIR=/app/dbt \
    LEGIDATA_ARCHIVE_DIR=/archive
WORKDIR /app
# Le venv doit être construit au même chemin (/app) : ses scripts ont un shebang absolu.
RUN legidata --help > /dev/null && dbt --version
USER 10001:10001
CMD ["legidata", "--help"]
