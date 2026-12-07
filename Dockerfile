# Challenge 9 agent (Desk) as an HTTP API.  Build context = repo root (needs Desk/ and seed/).
FROM python:3.13-slim

# Node 22 for the npm MCP servers (Debian's Node 20 is too old for server-filesystem 2.4.2);
# uv for mcp-server-fetch
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install -g @modelcontextprotocol/server-filesystem@2.4.2 \
                      @modelcontextprotocol/server-memory@2.2.3 \
                      @modelcontextprotocol/server-everything@2.4.1 \
    && npm cache clean --force \
    && pip install --no-cache-dir uv==0.13.13

RUN useradd --create-home --uid 1000 app
ENV PATH="/home/app/.local/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/app/.cache/fastembed

WORKDIR /app
COPY requirements-deploy.txt .
RUN pip install --no-cache-dir -r requirements-deploy.txt

COPY seed/ seed/
COPY Desk/ Desk/
RUN mkdir -p Desk/outbox Desk/output /app/.cache && chown -R app:app /app

USER app
# fetch MCP server in its own venv (its mcp version must not clash with ours)
RUN uv tool install mcp-server-fetch==2026.12.5
# Build the Challenge 5 vector index and pre-download the embedding + rerank models,
# so the first request does not wait for Hugging Face downloads.
WORKDIR /app/Desk
RUN python challenge_05.py ingest \
    && python -c "from fastembed.rerank.cross_encoder import TextCrossEncoder; import challenge_05 as r; TextCrossEncoder(r.RERANK_MODEL)"

EXPOSE 8000
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
