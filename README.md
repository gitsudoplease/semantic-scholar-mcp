# Semantic Scholar ChatGPT Plugin and MCP Server

This project converts the original Custom GPT configuration into a deployable
Semantic Scholar proxy. The proxy keeps `SEMANTIC_SCHOLAR_API_KEY` on the
server and exposes the paper, author, citation, reference, and recommendation
operations used by the original GPT.

The same service also exposes a remote MCP server at `/mcp` using the official
Python MCP SDK. It provides the same 14 Semantic Scholar capabilities as MCP
tools.

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export SEMANTIC_SCHOLAR_API_KEY="your-key"
export PLUGIN_API_KEY="a-long-random-client-key"
export MCP_AUTH_TOKEN="a-long-random-client-key"
export MCP_ALLOWED_HOSTS="localhost,127.0.0.1"
uvicorn app.main:app --reload
```

Set `PLUGIN_API_KEY` to an empty value for unauthenticated local testing only.
The production deployment should always use a long random value.

## MCP connection

ChatGPT's current custom MCP connection flow requires a supported Business or
Enterprise/Edu workspace and appropriate workspace permissions. The exact
menu can vary by account. Individual plans may not show the custom MCP option.

Use this endpoint in an MCP client:

```text
https://YOUR-DOMAIN.example.com/mcp
```

Configure the client with a bearer token matching `MCP_AUTH_TOKEN`. The
Semantic Scholar API key remains server-side.

Set `MCP_ALLOWED_HOSTS` to the deployed hostname, for example
`semantic-scholar-mcp.onrender.com`. This protects the MCP transport against
DNS-rebinding requests.

The MCP tools include paper search, title search, bulk search, paper details,
batch lookup, authors, citations, references, autocomplete, author search,
author details, author papers, author batch lookup, and recommendations.

## Plugin URLs

After deployment, these URLs must be publicly reachable over HTTPS:

- `https://YOUR-DOMAIN/.well-known/ai-plugin.json`
- `https://YOUR-DOMAIN/openapi.yaml`
- `https://YOUR-DOMAIN/health`

Replace `YOUR-DOMAIN.example.com` in `ai-plugin.json` and `openapi.yaml` with
the actual deployment domain. The bearer token used by ChatGPT must match
`PLUGIN_API_KEY`.

## Render deployment

The included `render.yaml` creates a Docker web service. Add these secret
environment variables in Render:

- `SEMANTIC_SCHOLAR_API_KEY`
- `PLUGIN_API_KEY`
- `MCP_AUTH_TOKEN`
- `MCP_ALLOWED_HOSTS`

Render's free web service is suitable for testing and light personal use. It
may sleep after inactivity, so the first request can be slow. It has no
monthly cost on the free plan, subject to Render's current free-tier limits.

The Dockerfile is also compatible with Railway, Fly.io, Cloud Run, and any
container host that provides a public HTTPS URL.

## Modern ChatGPT Actions

For a GPT Action, import `openapi.yaml` directly and configure bearer
authentication using `PLUGIN_API_KEY`. This is separate from the current MCP
connection flow. `ai-plugin.json` is retained for legacy plugin-compatible
tooling and is not required when adding the MCP server from ChatGPT Plugins.

An MCP client uses `/mcp`, not `/openapi.yaml`. Both protocols are served by
the same deployment but remain separate interfaces.
