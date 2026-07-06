"""The Live-facing review workflow: list -> get -> resolve (the write-back)."""

import asyncio

from backend import reviews
from backend.knowledge.seed import DEMO_COMPLAINT, DEMO_PROVIDER_ID
from backend.knowledge.store import store
from backend.models import FIELD_PUBLISHED, FIELD_ROUTED_TO_LIVE, FIELD_UNVERIFIED
from backend.orchestrator import resolve


def _investigate():
    store.reset_all()
    asyncio.run(resolve(DEMO_PROVIDER_ID, DEMO_COMPLAINT, live_fetch=False))


def _medicaid_review():
    pending = reviews.list_pending()
    return next(r for r in pending if r["field"] == "medicaid")


def test_investigation_creates_pending_reviews():
    _investigate()
    pending = reviews.list_pending()
    assert pending, "the routed Medicaid field must appear in the Live queue"
    r = _medicaid_review()
    assert r["type"] == "human_review"
    assert r["provider_id"] == DEMO_PROVIDER_ID
    assert r["risk"] == "high"
    assert r["reason"]


def test_get_review_carries_evidence_and_page():
    _investigate()
    r = reviews.get(_medicaid_review()["task_id"])
    assert r["field_label"] == "Accepts Medicaid"
    assert isinstance(r["evidence"], list)
    assert r["page"]["id"] == DEMO_PROVIDER_ID


def test_approve_publishes_field_and_writes_history():
    _investigate()
    task_id = _medicaid_review()["task_id"]
    out = reviews.resolve(task_id, reviews.APPROVE, note="Office confirmed.", actor="Michi")
    assert out["ok"]

    page = store.get_page(DEMO_PROVIDER_ID)
    assert page.fields["medicaid"].status == FIELD_PUBLISHED
    last = page.history[-1]
    assert "confirmed by Michi via Escalation Room Live" in last.text
    assert last.source == "live"
    # The task left the queue and cannot be resolved twice.
    assert all(r["task_id"] != task_id for r in reviews.list_pending())
    assert "error" in reviews.resolve(task_id, reviews.APPROVE)


def test_reject_keeps_current_value():
    _investigate()
    r = _medicaid_review()
    before = r["current_value"]
    out = reviews.resolve(r["task_id"], reviews.REJECT, actor="Michi")
    assert out["ok"]

    page = store.get_page(DEMO_PROVIDER_ID)
    fs = page.fields["medicaid"]
    assert fs.status == FIELD_UNVERIFIED
    assert fs.current_value == before
    assert "rejected by Michi" in page.history[-1].text


def test_needs_evidence_keeps_task_open():
    _investigate()
    task_id = _medicaid_review()["task_id"]
    out = reviews.resolve(task_id, reviews.NEEDS_EVIDENCE, actor="Michi")
    assert out["ok"]
    assert any(r["task_id"] == task_id for r in reviews.list_pending())


def test_unknown_task_and_decision_error():
    _investigate()
    assert "error" in reviews.resolve("task_nope", reviews.APPROVE)
    assert "error" in reviews.resolve(_medicaid_review()["task_id"], "maybe")
    assert "error" in reviews.get("task_nope")


def test_add_evidence_joins_packet_and_history():
    _investigate()
    task_id = _medicaid_review()["task_id"]
    out = reviews.add_evidence(
        task_id,
        "Direct phone verification",
        "Office confirmed Medicaid acceptance over the phone",
        detail="Outbound verification call placed at the reviewer's request.",
        supports_value="Yes",
        weight=0.15,
    )
    assert out["ok"]

    # The evidence joined the task's packet under the task's field...
    r = reviews.get(task_id)
    ev = next(e for e in r["evidence"] if e["source"] == "Direct phone verification")
    assert ev["field"] == "medicaid"
    assert ev["agent"] == "Escalation Room Live"
    assert ev["supports_value"] == "Yes"

    # ...and the page recorded it: history line plus the field's evidence link.
    page = store.get_page(DEMO_PROVIDER_ID)
    assert "Direct phone verification" in page.history[-1].text
    assert page.history[-1].source == "live"
    assert ev["id"] in page.fields["medicaid"].evidence_ids


def test_add_evidence_rejects_closed_and_unknown_tasks():
    _investigate()
    task_id = _medicaid_review()["task_id"]
    reviews.resolve(task_id, reviews.APPROVE)
    assert "error" in reviews.add_evidence(task_id, "X", "Y")
    assert "error" in reviews.add_evidence("task_nope", "X", "Y")
