"""Investigation events — the single stream consumed by both the SSE API and MCP.

Every event carries a `milestone` (1-6) so the frontend can group the granular
events under the 6 human-readable milestone cards (see the plan / README). The
detail enriches the story; the milestones carry it.
"""

from __future__ import annotations

import json
from typing import Any

# Milestones (the demo's spine)
M_COMPLAINT = 1        # Complaint received
M_EVIDENCE = 2         # Evidence found
M_CONFIDENCE = 3       # Confidence updated
M_PAGE = 4             # Provider page updated
M_REVIEW = 5           # Needs human review
M_COMPLETE = 6         # Complete

MILESTONE_TITLES = {
    M_COMPLAINT: "Complaint received",
    M_EVIDENCE: "Evidence found",
    M_CONFIDENCE: "Confidence updated",
    M_PAGE: "Provider page updated",
    M_REVIEW: "Needs human review",
    M_COMPLETE: "Complete",
}

# Event types
INVESTIGATION_STARTED = "investigation_started"
MILESTONE_STARTED = "milestone_started"
MILESTONE_COMPLETE = "milestone_complete"
PAGE_SNAPSHOT = "page_snapshot"
AGENT_STARTED = "agent_started"
EVIDENCE_ADDED = "evidence_added"
CONFIDENCE_CHANGED = "confidence_changed"
FIELD_PROPOSED = "field_proposed"
FIELD_PUBLISHED = "field_published"
HISTORY_ADDED = "history_added"
STATUS_CHANGED = "status_changed"
FIELD_ROUTED_TO_LIVE = "field_routed_to_live"
TASK_CREATED = "task_created"
INVESTIGATION_COMPLETE = "investigation_complete"
CALL_STATE_CHANGED = "call_state_changed"

# Verification-call states (the `state` payload of CALL_STATE_CHANGED)
CALL_DIALING = "dialing"
CALL_CONNECTED = "connected"
CALL_COMPLETE = "complete"
CALL_FAILED = "failed"


def event(type: str, milestone: int, **payload: Any) -> dict[str, Any]:
    return {"type": type, "milestone": milestone, **payload}


def to_sse(evt: dict[str, Any]) -> str:
    """Encode an event as a Server-Sent Event frame."""
    return f"event: {evt['type']}\ndata: {json.dumps(evt)}\n\n"
