FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv==0.13.9
COPY pyproject.toml uv.lock ./
COPY sojarag ./sojarag
RUN uv sync --locked --no-dev --no-group dev
COPY alembic.ini feeds.yaml sources.yaml ./
COPY migrations ./migrations
RUN useradd --create-home research && mkdir -p /app/data && chown -R research:research /app
USER research
CMD [".venv/bin/sojarag", "doctor"]
