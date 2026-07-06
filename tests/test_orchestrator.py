"""End-to-end investigation (mock mode) — the demo's correctness guarantees."""

import asyncio

from backend.knowledge.seed import DEMO_COMPLAINT, DEMO_PROVIDER_ID
from backend.knowledge.store import store
from backend.models import (
    FIELD_PUBLISHED,
    FIELD_ROUTED_TO_LIVE,
    STATUS_VERIFIED,
)
from backend.orchestrator import resolve


def _run():
    store.reset_all()
    return asyncio.run(resolve(DEMO_PROVIDER_ID, DEMO_COMPLAINT, live_fetch=False))


def test_all_six_milestones_emitted():
    out = _run()
    milestones = {e["milestone"] for e in out["events"]}
    assert milestones == {1, 2, 3, 4, 5, 6}


def test_confidence_climbs_as_spec():
    out = _run()
    steps = [e["confidence"] for e in out["events"] if e["type"] == "confidence_changed"]
    assert steps[:3] == [0.63, 0.78, 0.91]


def test_phone_corrected_and_published():
    page = _run()["page"]
    phone = page["fields"]["phone"]
    assert phone["status"] == FIELD_PUBLISHED
    assert phone["old_value"] == "(646) 555-0198"      # stale/disconnected
    assert phone["current_value"] == "(929) 333-3619"  # corrected


def test_medicaid_routes_to_live_not_published():
    # The false-update guard: a high-impact field never auto-publishes.
    page = _run()["page"]
    assert page["fields"]["medicaid"]["status"] == FIELD_ROUTED_TO_LIVE
    assert any(t["field"] == "medicaid" and t["type"] == "human_review" for t in page["tasks"])


def test_page_becomes_verified_and_persists():
    _run()
    page = store.get_page(DEMO_PROVIDER_ID)  # reload from persisted state
    assert page.status == STATUS_VERIFIED
    assert page.verified_date is not None
    assert page.npi == "1740171057"
