"""Phone Verification Agent — the mock-first call step's guarantees."""

import asyncio
import re

from backend.agents.base import AgentContext
from backend.agents.phone_verification_agent import PhoneVerificationAgent, twilio_enabled
from backend.knowledge.seed import DEMO_COMPLAINT, DEMO_PROVIDER_ID
from backend.knowledge.store import store
from backend.models import FIELD_ROUTED_TO_LIVE
from backend.orchestrator import resolve


def _run():
    store.reset_all()
    return asyncio.run(resolve(DEMO_PROVIDER_ID, DEMO_COMPLAINT, live_fetch=False))


def test_call_states_stream_in_order():
    out = _run()
    states = [e["state"] for e in out["events"] if e["type"] == "call_state_changed"]
    assert states == ["dialing", "connected", "complete"]


def test_call_evidence_verifies_teen_availability():
    page = _run()["page"]
    evs = [e for e in page["evidence"] if e["agent"] == PhoneVerificationAgent.name]
    assert len(evs) == 1
    assert evs[0]["source"] == "Direct phone verification"
    assert evs[0]["field"] == "accepting_new_patients"
    assert evs[0]["supports_value"] == "Yes"


def test_no_phone_numbers_in_call_script_or_artifacts():
    # The recording must stay publishable: the spoken script and the call's
    # evidence artifact must never contain a phone number.
    store.reset_all()
    ctx = AgentContext(
        page=store.seed_page(DEMO_PROVIDER_ID), complaint=DEMO_COMPLAINT, live_fetch=False
    )
    agent = PhoneVerificationAgent()
    ev = asyncio.run(agent.run(ctx))[0]
    for text in (agent._twiml(ctx), ev.summary, ev.detail, str(ev.supports_value)):
        assert not re.search(r"\d{3,}", text)


def test_call_raises_confidence_and_writes_history():
    out = _run()
    steps = [e["confidence"] for e in out["events"] if e["type"] == "confidence_changed"]
    assert steps[:4] == [0.63, 0.78, 0.91, 0.95]  # the call is the decisive last step
    page = out["page"]
    assert page["fields"]["accepting_new_patients"]["confidence"] == 0.97  # 0.85 + call
    assert page["fields"]["phone"]["confidence"] == 0.91  # web-corroborated, unchanged
    assert any("Office confirmed by phone" in h["text"] for h in page["history"])


def test_call_closes_loop_no_redundant_followup_task():
    # The direct office contact replaces the "call to confirm" task; only the
    # Medicaid human-review handoff remains.
    page = _run()["page"]
    assert [(t["type"], t["field"]) for t in page["tasks"]] == [("human_review", "medicaid")]


def test_medicaid_still_routed_after_call():
    # The receptionist could not confidently confirm Medicaid — the high-impact
    # field stays with human review in Escalation Room Live.
    page = _run()["page"]
    assert page["fields"]["medicaid"]["status"] == FIELD_ROUTED_TO_LIVE


def test_twilio_stays_off_without_full_config(monkeypatch):
    # Safety: ENABLE_TWILIO alone must not arm real calls — all four TWILIO_*
    # values are required, and the destination only ever comes from env.
    monkeypatch.setenv("ENABLE_TWILIO", "1")
    for var in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER", "TWILIO_TO_NUMBER"):
        monkeypatch.delenv(var, raising=False)
    assert not twilio_enabled()
