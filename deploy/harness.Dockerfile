# The harness: MCP tool server + the web app's REST API (one process, one active case).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra docs --no-install-project
COPY harness harness
COPY domains domains
COPY agent agent
COPY skills skills
COPY config config
COPY cases cases
COPY runs/ocr_cache runs/ocr_cache
EXPOSE 8765
ENV PATH=/app/.venv/bin:$PATH
CMD ["python", "-m", "harness.mcp.server", "--host", "0.0.0.0", "--port", "8765"]
