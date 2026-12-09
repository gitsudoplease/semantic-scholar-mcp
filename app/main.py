import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from app.mcp_server import mcp


GRAPH_API = "https://api.semanticscholar.org/graph/v1"
RECOMMENDATIONS_API = "https://api.semanticscholar.org/recommendations/v1"
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
PLUGIN_API_KEY = os.getenv("PLUGIN_API_KEY")
MCP_AUTH_TOKEN = os.getenv("MCP_AUTH_TOKEN") or PLUGIN_API_KEY
PROJECT_ROOT = Path(__file__).resolve().parent.parent
security = HTTPBearer(auto_error=False)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # The Streamable HTTP MCP transport needs its task group alive for the
    # entire web application's lifetime.
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Semantic Scholar Research Plugin",
    version="1.0.0",
    description="A secure proxy for Semantic Scholar paper and author research tools.",
    docs_url="/docs",
    lifespan=lifespan,
)


class MCPAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path == "/mcp" and MCP_AUTH_TOKEN:
            authorization = request.headers.get("authorization", "")
            if authorization != f"Bearer {MCP_AUTH_TOKEN}":
                return Response("Unauthorized", status_code=401)
        return await call_next(request)


app.add_middleware(MCPAuthMiddleware)


class IdsRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


class RecommendationsRequest(BaseModel):
    positivePaperId: str | None = None
    positivePaperIds: list[str] | None = Field(default=None, max_length=500)
    negativePaperIds: list[str] | None = Field(default=None, max_length=500)
    negativePaperId: str | None = None
    limit: int = Field(default=10, ge=1, le=100)
    fields: str | None = None


def require_plugin_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> None:
    """Protect the proxy when PLUGIN_API_KEY is configured."""
    if not PLUGIN_API_KEY:
        return
    if not credentials or credentials.credentials != PLUGIN_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing plugin API key",
        )


def semantic_headers() -> dict[str, str]:
    if not SEMANTIC_SCHOLAR_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SEMANTIC_SCHOLAR_API_KEY is not configured",
        )
    return {"x-api-key": SEMANTIC_SCHOLAR_API_KEY}


async def forward(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json: Any = None,
) -> Response:
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            upstream = await client.request(
                method,
                url,
                headers=semantic_headers(),
                params=params,
                json=json,
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Semantic Scholar is unavailable") from exc

    if upstream.status_code >= 400:
        detail = upstream.text[:2000] or "Semantic Scholar request failed"
        raise HTTPException(status_code=upstream.status_code, detail=detail)

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json"),
    )


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/.well-known/ai-plugin.json", include_in_schema=False)
async def plugin_manifest() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "ai-plugin.json", media_type="application/json")


@app.get("/openapi.yaml", include_in_schema=False)
async def plugin_openapi() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "openapi.yaml", media_type="text/yaml")


@app.get("/graph/v1/paper/search", operation_id="paperRelevanceSearch", dependencies=[Depends(require_plugin_key)])
async def paper_relevance_search(
    query: str,
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    fields: str = "title,authors,year,abstract,citationCount,url",
) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/search", params={"query": query, "limit": limit, "offset": offset, "fields": fields})


@app.get("/graph/v1/paper/search/bulk", operation_id="paperBulkSearch", dependencies=[Depends(require_plugin_key)])
async def paper_bulk_search(query: str, fields: str | None = None) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/search/bulk", params={"query": query, "fields": fields})


@app.get("/graph/v1/paper/search/title", operation_id="paperTitleSearch", dependencies=[Depends(require_plugin_key)])
async def paper_title_search(query: str) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/search/title", params={"query": query})


@app.get("/graph/v1/paper/{paperId}", operation_id="paperDetails", dependencies=[Depends(require_plugin_key)])
async def paper_details(paperId: str, fields: str = "title,authors,year,abstract,citationCount,referenceCount,url") -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/{paperId}", params={"fields": fields})


@app.post("/graph/v1/paper/batch", operation_id="paperBatchDetails", dependencies=[Depends(require_plugin_key)])
async def paper_batch_details(body: IdsRequest) -> Response:
    return await forward("POST", f"{GRAPH_API}/paper/batch", json=body.model_dump())


@app.get("/graph/v1/paper/{paperId}/authors", operation_id="paperAuthors", dependencies=[Depends(require_plugin_key)])
async def paper_authors(paperId: str) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/{paperId}/authors")


@app.get("/graph/v1/paper/{paperId}/citations", operation_id="paperCitations", dependencies=[Depends(require_plugin_key)])
async def paper_citations(paperId: str, limit: int = Query(default=10, ge=1, le=100)) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/{paperId}/citations", params={"limit": limit})


@app.get("/graph/v1/paper/{paperId}/references", operation_id="paperReferences", dependencies=[Depends(require_plugin_key)])
async def paper_references(paperId: str, limit: int = Query(default=10, ge=1, le=100)) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/{paperId}/references", params={"limit": limit})


@app.get("/graph/v1/paper/autocomplete", operation_id="paperAutocomplete", dependencies=[Depends(require_plugin_key)])
async def paper_autocomplete(query: str) -> Response:
    return await forward("GET", f"{GRAPH_API}/paper/autocomplete", params={"query": query})


@app.get("/graph/v1/author/search", operation_id="authorSearch", dependencies=[Depends(require_plugin_key)])
async def author_search(query: str, limit: int = Query(default=10, ge=1, le=100)) -> Response:
    return await forward("GET", f"{GRAPH_API}/author/search", params={"query": query, "limit": limit})


@app.get("/graph/v1/author/{authorId}", operation_id="authorDetails", dependencies=[Depends(require_plugin_key)])
async def author_details(authorId: str, fields: str = "name,paperCount,citationCount,hIndex,homepage") -> Response:
    return await forward("GET", f"{GRAPH_API}/author/{authorId}", params={"fields": fields})


@app.get("/graph/v1/author/{authorId}/papers", operation_id="authorPapers", dependencies=[Depends(require_plugin_key)])
async def author_papers(authorId: str) -> Response:
    return await forward("GET", f"{GRAPH_API}/author/{authorId}/papers")


@app.post("/graph/v1/author/batch", operation_id="authorBatchDetails", dependencies=[Depends(require_plugin_key)])
async def author_batch_details(body: IdsRequest) -> Response:
    return await forward("POST", f"{GRAPH_API}/author/batch", json=body.model_dump())


@app.post("/recommendations/v1/papers", operation_id="paperRecommendations", dependencies=[Depends(require_plugin_key)])
async def paper_recommendations(body: RecommendationsRequest) -> Response:
    payload = {key: value for key, value in body.model_dump().items() if value is not None}
    return await forward("POST", f"{RECOMMENDATIONS_API}/papers", json=payload)


# FastMCP's Streamable HTTP application exposes its endpoint at /mcp.
# Mounting it at the root preserves that public URL beside the plugin routes.
app.mount("/", mcp.streamable_http_app())
