import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


GRAPH_API = "https://api.semanticscholar.org/graph/v1"
RECOMMENDATIONS_API = "https://api.semanticscholar.org/recommendations/v1"

mcp = FastMCP(
    "Semantic Scholar Research",
    instructions=(
        "Use these tools for paper search, literature reviews, citation analysis, "
        "reference tracing, author analysis, and related-paper discovery. "
        "Never invent bibliographic details; use retrieved Semantic Scholar data."
    ),
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            host.strip()
            for host in os.getenv(
                "MCP_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver,*.onrender.com"
            ).split(",")
            if host.strip()
        ]
    ),
)


async def semantic_request(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json: Any = None,
) -> Any:
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    if not api_key:
        raise RuntimeError("SEMANTIC_SCHOLAR_API_KEY is not configured")

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(
                method,
                url,
                headers={"x-api-key": api_key},
                params=params,
                json=json,
            )
    except httpx.RequestError as exc:
        raise RuntimeError("Semantic Scholar is unavailable") from exc

    if response.status_code >= 400:
        raise RuntimeError(
            f"Semantic Scholar returned HTTP {response.status_code}: {response.text[:1000]}"
        )
    return response.json()


@mcp.tool()
async def paper_relevance_search(
    query: str,
    limit: int = 10,
    offset: int = 0,
    fields: str = "title,authors,year,abstract,citationCount,url",
) -> Any:
    """Search papers by relevance. Include snippets in fields for matching text excerpts."""
    return await semantic_request(
        "GET",
        f"{GRAPH_API}/paper/search",
        params={"query": query, "limit": limit, "offset": offset, "fields": fields},
    )


@mcp.tool()
async def paper_bulk_search(query: str, fields: str | None = None) -> Any:
    """Search Semantic Scholar using the bulk paper-search endpoint."""
    return await semantic_request(
        "GET", f"{GRAPH_API}/paper/search/bulk", params={"query": query, "fields": fields}
    )


@mcp.tool()
async def paper_title_search(query: str) -> Any:
    """Find a paper by exact or near-exact title."""
    return await semantic_request("GET", f"{GRAPH_API}/paper/search/title", params={"query": query})


@mcp.tool()
async def paper_details(
    paper_id: str,
    fields: str = "title,authors,year,abstract,citationCount,referenceCount,url",
) -> Any:
    """Retrieve metadata for a paper ID, DOI, or other supported Semantic Scholar identifier."""
    return await semantic_request("GET", f"{GRAPH_API}/paper/{paper_id}", params={"fields": fields})


@mcp.tool()
async def paper_batch_details(ids: list[str]) -> Any:
    """Retrieve metadata for multiple paper identifiers."""
    return await semantic_request("POST", f"{GRAPH_API}/paper/batch", json={"ids": ids})


@mcp.tool()
async def paper_authors(paper_id: str) -> Any:
    """List the authors of a paper."""
    return await semantic_request("GET", f"{GRAPH_API}/paper/{paper_id}/authors")


@mcp.tool()
async def paper_citations(paper_id: str, limit: int = 10) -> Any:
    """List papers that cite a paper."""
    return await semantic_request(
        "GET", f"{GRAPH_API}/paper/{paper_id}/citations", params={"limit": limit}
    )


@mcp.tool()
async def paper_references(paper_id: str, limit: int = 10) -> Any:
    """List references cited by a paper."""
    return await semantic_request(
        "GET", f"{GRAPH_API}/paper/{paper_id}/references", params={"limit": limit}
    )


@mcp.tool()
async def paper_autocomplete(query: str) -> Any:
    """Return paper-title autocomplete suggestions."""
    return await semantic_request("GET", f"{GRAPH_API}/paper/autocomplete", params={"query": query})


@mcp.tool()
async def author_search(query: str, limit: int = 10) -> Any:
    """Search for Semantic Scholar authors."""
    return await semantic_request(
        "GET", f"{GRAPH_API}/author/search", params={"query": query, "limit": limit}
    )


@mcp.tool()
async def author_details(
    author_id: str,
    fields: str = "name,paperCount,citationCount,hIndex,homepage",
) -> Any:
    """Retrieve an author's profile and impact metadata."""
    return await semantic_request("GET", f"{GRAPH_API}/author/{author_id}", params={"fields": fields})


@mcp.tool()
async def author_papers(author_id: str) -> Any:
    """List papers associated with an author."""
    return await semantic_request("GET", f"{GRAPH_API}/author/{author_id}/papers")


@mcp.tool()
async def author_batch_details(ids: list[str]) -> Any:
    """Retrieve metadata for multiple author identifiers."""
    return await semantic_request("POST", f"{GRAPH_API}/author/batch", json={"ids": ids})


@mcp.tool()
async def paper_recommendations(
    positive_paper_id: str | None = None,
    positive_paper_ids: list[str] | None = None,
    negative_paper_ids: list[str] | None = None,
    negative_paper_id: str | None = None,
    limit: int = 10,
    fields: str | None = None,
) -> Any:
    """Recommend related papers from one or more positive seed papers."""
    payload = {
        key: value
        for key, value in {
            "positivePaperId": positive_paper_id,
            "positivePaperIds": positive_paper_ids,
            "negativePaperIds": negative_paper_ids,
            "negativePaperId": negative_paper_id,
            "limit": limit,
            "fields": fields,
        }.items()
        if value is not None
    }
    return await semantic_request("POST", f"{RECOMMENDATIONS_API}/papers", json=payload)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
