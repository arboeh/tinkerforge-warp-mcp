FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

RUN useradd --create-home --uid 10001 warp
USER warp

# MCP over stdio: run with `docker run -i --rm --env-file ... tinkerforge-warp-mcp`
ENTRYPOINT ["tinkerforge-warp-mcp"]
