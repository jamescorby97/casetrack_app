# The API's container image: what runs locally in compose.local.yml and, later,
# in Azure Container Apps. Build from apps/api:  docker build -t casetrack-api .
#
# Two stages: "build" installs the dependencies with uv; the final image copies
# only the result, so uv and its cache never ship.

# uv, pinned to the same version CI uses.
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

FROM python:3.12-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
# Compile .py files now (faster start); copy rather than link files out of the
# cache; use this image's Python, never download another.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, on their own layer: they only reinstall when the lock
# file changes, not on every code change. --locked fails if uv.lock is out of
# date; --no-dev leaves out pytest, ruff and mypy.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

FROM python:3.12-slim
# A plain user with no home and no login shell: if the app were ever broken
# into, the attacker isn't root inside the container.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin casetrack
WORKDIR /app
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" \
    # Logs straight out, not held in a buffer (so `docker logs` is live).
    PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
# No --reload, one process. Settings come from environment variables only (no
# .env file exists in the image). Migrations are NOT run here: they're a
# separate step before the app starts (the `migrate` service locally).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
