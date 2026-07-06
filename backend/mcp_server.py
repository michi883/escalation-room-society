"""MCP server (official `mcp` SDK / FastMCP).

Society exposes these tools; Escalation Room Live connects as an MCP client. When
the gate routes a field to Live, that handoff travels back through
`investigate_escalation`'s `routed_to_live` payload — the Society/Live boundary
made concrete over MCP.

Run (stdio):  python -m backend.mcp_server
Run (HTTP):   python -m backend.mcp_server --http
              # streamable HTTP for Live at http://localhost:8765/mcp
              # (port via SOCIETY_MCP_PORT; 8000 belongs to the web app)
"""

from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import reviews
from .knowledge.store import store
from .models import FIELD_PUBLISHED, FIELD_ROUTED_TO_LIVE
from .orchestrator import resolve

MCP_PORT = int(os.getenv("SOCIETY_MCP_PORT", "8765"))

mcp = FastMCP("escalation-room-society", host="127.0.0.1", port=MCP_PORT)


@mcp.tool()
async def investigate_escalation(provider_id: str, complaint: str) -> dict[str, Any]:
    """Investigate a family escalation about a provider.

    Runs the agent society against real evidence sources, reconciles the
    evidence, applies the confidence x risk gate, and improves the provider's
    OpenPanels page. Returns the resolved page plus the fields auto-published and
    the fields routed to Escalation Room Live for human review.
    """
    result = await resolve(provider_id, complaint, live_fetch=True)
    page = result["page"]
    if page is None:
        return {"error": f"Unknown provider '{provider_id}'."}

    fields = page["fields"]
    published = [
        {"field": n, "value": f["current_value"], "confidence": f["confidence"]}
        for n, f in fields.items()
        if f["status"] == FIELD_PUBLISHED
    ]
    routed = [t for t in page["tasks"] if t["type"] == "human_review"]

    return {
        "provider": page["name"],
        "status": page["status"],
        "confidence": page["overall_confidence"],
        "published_to_openpanels": published,
        "routed_to_live": routed,   # the Society -> Live handoff
        "page": page,
    }


@mcp.tool()
def get_provider_page(provider_id: str) -> dict[str, Any]:
    """Return the current OpenPanels provider page (seed or resolved state)."""
    page = store.get_page(provider_id)
    return page.to_dict() if page else {"error": f"Unknown provider '{provider_id}'."}


@mcp.tool()
def recall_history(query: str = "") -> list[dict[str, Any]]:
    """Recall prior verification records and society-written history matching a query."""
    return store.recall_history(query)


@mcp.tool()
def list_pending_reviews() -> list[dict[str, Any]]:
    """List the review tasks awaiting a human in Escalation Room Live.

    Each review carries the provider, the field and proposed change, the
    confidence and risk, the reason it was routed, and its evidence packet.
    """
    return reviews.list_pending()


@mcp.tool()
def get_review(task_id: str) -> dict[str, Any]:
    """One review task with its evidence packet and provider-page snapshot."""
    return reviews.get(task_id)


@mcp.tool()
def resolve_review(
    task_id: str, decision: str, note: str = "", actor: str = "a reviewer"
) -> dict[str, Any]:
    """Apply a human decision from Escalation Room Live and update the page.

    decision: 'approve' (publish the field), 'reject' (keep the current value),
    or 'needs_evidence' (keep the task open, record the request). Society writes
    verification history ("confirmed by human via Live") and persists the page.
    """
    return reviews.resolve(task_id, decision, note=note, actor=actor)


@mcp.tool()
def add_review_evidence(
    task_id: str,
    source: str,
    summary: str,
    detail: str = "",
    supports_value: str | None = None,
    weight: float = 0.0,
) -> dict[str, Any]:
    """Attach evidence Escalation Room Live gathered to an open review task.

    Used when Live acts in the real world at a reviewer's request (e.g. the
    scripted verification call) and brings the outcome back: the evidence joins
    the task's packet and the provider page's verification history.
    """
    return reviews.add_evidence(
        task_id, source, summary, detail=detail,
        supports_value=supports_value, weight=weight,
    )


if __name__ == "__main__":
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
