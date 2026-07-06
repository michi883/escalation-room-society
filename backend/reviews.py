"""The Live-facing review workflow.

When the gate routes a field to Escalation Room Live, the handoff becomes an
open task on the persisted provider page. This module is the queue Live works
against over MCP: list the pending reviews, fetch one with its evidence packet,
and apply the human decision back to the page.

Decisions:
- ``approve``  — publish the field (apply the proposed value if one exists),
  write "confirmed by human via Live" history, close the task.
- ``reject``   — keep the current value, mark the field unverified, write
  history, close the task.
- ``needs_evidence`` — keep the task open and record that a reviewer asked for
  more evidence.

Live can also *contribute* evidence to an open task (``add_evidence``) — e.g.
the outcome of a human-requested verification call — so what the agent learned
in the real world joins the task's packet and the page's history.

`verification_call` tasks carry no field change; resolving one just closes it
with a history entry (the human executed the drafted verification step).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from .knowledge.store import KnowledgeStore, store as default_store
from .models import (
    FIELD_PUBLISHED,
    FIELD_UNVERIFIED,
    LIVE,
    Evidence,
    HistoryEntry,
    ProviderPage,
    Task,
)

APPROVE = "approve"
REJECT = "reject"
NEEDS_EVIDENCE = "needs_evidence"
DECISIONS = (APPROVE, REJECT, NEEDS_EVIDENCE)

TASK_OPEN = "open"
TASK_APPROVED = "approved"
TASK_REJECTED = "rejected"


def _today() -> str:
    return date.today().strftime("%b %d, %Y").replace(" 0", " ")


def _review_dict(page: ProviderPage, task: Task) -> dict[str, Any]:
    """One review task with its evidence packet — the unit Live renders."""
    fs = page.get_field(task.field) if task.field else None
    evidence = [
        e.to_dict() for e in page.evidence if task.field and e.field == task.field
    ]
    return {
        "task_id": task.id,
        "type": task.type,
        "title": task.title,
        "reason": task.detail,
        "status": task.status,
        "created_by": task.created_by,
        "timestamp": task.timestamp,
        "provider_id": page.id,
        "provider": page.name,
        "field": task.field,
        "field_label": fs.label if fs else None,
        "current_value": fs.current_value if fs else None,
        "proposed_value": fs.proposed_value if fs else None,
        "confidence": fs.confidence if fs else None,
        "risk": fs.risk if fs else None,
        "evidence": evidence,
    }


def _find_task(page: ProviderPage, task_id: str) -> Optional[Task]:
    return next((t for t in page.tasks if t.id == task_id), None)


def _pages_with_tasks(kstore: KnowledgeStore) -> list[ProviderPage]:
    """Persisted pages only — tasks exist once an investigation resolved."""
    pages = []
    for pid in kstore._read_state():
        page = kstore.get_page(pid)
        if page and page.tasks:
            pages.append(page)
    return pages


def list_pending(kstore: KnowledgeStore = default_store) -> list[dict[str, Any]]:
    """All open tasks awaiting a human, oldest first."""
    reviews = [
        _review_dict(page, task)
        for page in _pages_with_tasks(kstore)
        for task in page.tasks
        if task.status == TASK_OPEN
    ]
    return sorted(reviews, key=lambda r: r["timestamp"])


def get(task_id: str, kstore: KnowledgeStore = default_store) -> dict[str, Any]:
    """One review with its evidence packet and the provider-page snapshot."""
    for page in _pages_with_tasks(kstore):
        task = _find_task(page, task_id)
        if task:
            return {**_review_dict(page, task), "page": page.to_dict()}
    return {"error": f"Unknown review task '{task_id}'."}


def resolve(
    task_id: str,
    decision: str,
    note: str = "",
    actor: str = "a reviewer",
    kstore: KnowledgeStore = default_store,
) -> dict[str, Any]:
    """Apply a human decision to the page and persist it — the Live write-back."""
    if decision not in DECISIONS:
        return {"error": f"Unknown decision '{decision}'. Use one of {DECISIONS}."}

    for page in _pages_with_tasks(kstore):
        task = _find_task(page, task_id)
        if task is None:
            continue
        if task.status != TASK_OPEN:
            return {"error": f"Review task '{task_id}' is already {task.status}."}

        fs = page.get_field(task.field) if task.field else None
        suffix = f" Note: {note}" if note else ""

        if decision == NEEDS_EVIDENCE:
            page.history.append(HistoryEntry(
                text=f"{actor} requested more evidence via Escalation Room Live.{suffix}",
                date=_today(),
                source="live",
            ))
        elif decision == APPROVE:
            task.status = TASK_APPROVED
            if task.type == "human_review" and fs:
                if fs.proposed_value and fs.proposed_value != fs.current_value:
                    fs.old_value = fs.current_value
                    fs.current_value = fs.proposed_value
                    fs.proposed_value = None
                fs.status = FIELD_PUBLISHED
                text = (
                    f"{fs.label}: '{fs.current_value}' confirmed by {actor} "
                    f"via Escalation Room Live.{suffix}"
                )
            else:
                text = f"{task.title} — completed by {actor} via Escalation Room Live.{suffix}"
            page.history.append(HistoryEntry(text=text, date=_today(), source="live"))
        else:  # REJECT
            task.status = TASK_REJECTED
            if task.type == "human_review" and fs:
                fs.proposed_value = None
                fs.status = FIELD_UNVERIFIED
                text = (
                    f"{fs.label}: change rejected by {actor} via Escalation Room "
                    f"Live; value stays '{fs.current_value}'.{suffix}"
                )
            else:
                text = f"{task.title} — declined by {actor} via Escalation Room Live.{suffix}"
            page.history.append(HistoryEntry(text=text, date=_today(), source="live"))

        kstore.save_page(page)
        return {
            "ok": True,
            "decision": decision,
            "review": _review_dict(page, task),
            "page": page.to_dict(),
        }

    return {"error": f"Unknown review task '{task_id}'."}


def add_evidence(
    task_id: str,
    source: str,
    summary: str,
    detail: str = "",
    supports_value: Optional[str] = None,
    weight: float = 0.0,
    agent: str = LIVE,
    kstore: KnowledgeStore = default_store,
) -> dict[str, Any]:
    """Attach evidence Live gathered (e.g. a human-requested verification call)
    to an open task, and persist it on the provider page."""
    for page in _pages_with_tasks(kstore):
        task = _find_task(page, task_id)
        if task is None:
            continue
        if task.status != TASK_OPEN:
            return {"error": f"Review task '{task_id}' is already {task.status}."}

        ev = Evidence(
            source=source,
            summary=summary,
            agent=agent,
            field=task.field,
            detail=detail,
            supports_value=supports_value,
            weight=weight,
        )
        page.evidence.append(ev)
        if task.field:
            fs = page.get_field(task.field)
            if fs:
                fs.evidence_ids.append(ev.id)
        page.history.append(HistoryEntry(
            text=f"{source}: {summary} — recorded via {LIVE}.",
            date=_today(),
            source="live",
        ))
        kstore.save_page(page)
        return {"ok": True, "review": _review_dict(page, task), "page": page.to_dict()}

    return {"error": f"Unknown review task '{task_id}'."}
