"""Orchestrator — runs the society and emits the investigation event stream.

This async generator is the single source of truth consumed by both the SSE API
and the MCP server. Events are emitted as artifacts land, with a small delay
between them so the frontend animation is watchable. Every event is tagged with
one of the 6 milestones (see events.py) and bracketed by milestone_started /
milestone_complete so the journey rail stays in sync.
"""

from __future__ import annotations

import asyncio
import os
from datetime import date
from typing import AsyncIterator

from .agents.base import AgentContext
from .agents.communication_agent import CommunicationAgent
from .agents.directory_agent import DirectoryAgent
from .agents.evidence_agent import EvidenceAgent
from .agents.history_agent import HistoryAgent
from .agents.phone_verification_agent import PhoneVerificationAgent
from .agents.profile_agent import ProfileAgent
from .agents.publishing_agent import PublishingAgent
from .events import (
    AGENT_STARTED,
    CALL_STATE_CHANGED,
    CONFIDENCE_CHANGED,
    EVIDENCE_ADDED,
    FIELD_PROPOSED,
    FIELD_PUBLISHED,
    FIELD_ROUTED_TO_LIVE,
    HISTORY_ADDED,
    INVESTIGATION_COMPLETE,
    INVESTIGATION_STARTED,
    M_COMPLAINT,
    M_COMPLETE,
    M_CONFIDENCE,
    M_EVIDENCE,
    M_PAGE,
    M_REVIEW,
    MILESTONE_COMPLETE,
    MILESTONE_STARTED,
    MILESTONE_TITLES,
    PAGE_SNAPSHOT,
    STATUS_CHANGED,
    TASK_CREATED,
    event,
)
from .knowledge.store import store
from .models import (
    FIELD_IN_PROGRESS,
    FIELD_PUBLISHED as FS_PUBLISHED,
    FIELD_ROUTED_TO_LIVE as FS_ROUTED,
    STATUS_IN_PROGRESS,
    STATUS_VERIFIED,
    HistoryEntry,
)

STEP_DELAY = float(os.getenv("STEP_DELAY", "0.9"))

# How much each corroborating source lifts overall confidence. For the demo
# provider this yields the climb 0.41 -> 0.63 -> 0.78 -> 0.91 -> 0.95 (the last
# step is the direct phone verification); it also generalizes to providers with
# fewer contributing sources.
AGENT_OVERALL_WEIGHT = {
    "Profile Agent": 0.22,
    "Directory Agent": 0.15,
    "History Agent": 0.13,
    "Phone Verification Agent": 0.04,
}


def _today() -> str:
    return date.today().strftime("%b %d, %Y").replace(" 0", " ")


def _ms(evt_type: str, milestone: int, **payload):
    payload.setdefault("title", MILESTONE_TITLES.get(milestone, ""))
    return event(evt_type, milestone, **payload)


async def investigate(
    provider_id: str,
    complaint: str,
    *,
    live_fetch: bool = True,
    step_delay: float | None = None,
) -> AsyncIterator[dict]:
    delay = STEP_DELAY if step_delay is None else step_delay

    page = store.seed_page(provider_id)
    if page is None:
        yield event("error", M_COMPLAINT, message=f"Unknown provider '{provider_id}'.")
        return
    ctx = AgentContext(page=page, complaint=complaint, live_fetch=live_fetch)

    async def pause(mult: float = 1.0):
        if delay:
            await asyncio.sleep(delay * mult)

    # -- Milestone 1: Complaint received ---------------------------------
    yield _ms(MILESTONE_STARTED, M_COMPLAINT)
    yield event(
        INVESTIGATION_STARTED,
        M_COMPLAINT,
        provider_id=page.id,
        provider_name=page.name,
        complaint=complaint,
    )
    page.status = STATUS_IN_PROGRESS
    for fs in page.fields.values():
        fs.status = FIELD_IN_PROGRESS
    yield event(PAGE_SNAPSHOT, M_COMPLAINT, page=page.to_dict())
    yield event(
        STATUS_CHANGED,
        M_COMPLAINT,
        status=STATUS_IN_PROGRESS,
        label="Verification in progress",
    )
    yield _ms(MILESTONE_COMPLETE, M_COMPLAINT)
    await pause()

    # -- Milestone 2: Evidence found (one source at a time; confidence
    #    climbs synchronized with each arrival) ---------------------------
    yield _ms(MILESTONE_STARTED, M_EVIDENCE)
    running = page.overall_confidence
    for agent in [ProfileAgent(), DirectoryAgent(), HistoryAgent()]:
        yield event(AGENT_STARTED, M_EVIDENCE, agent=agent.name)
        await pause(0.4)
        evs = await agent.run(ctx)
        for ev in evs:
            page.add_evidence(ev)
            yield event(EVIDENCE_ADDED, M_EVIDENCE, evidence=ev.to_dict())
            await pause(0.6)
        if evs:  # this source corroborated something -> trust rises
            running = round(min(0.95, running + AGENT_OVERALL_WEIGHT.get(agent.name, 0.10)), 2)
            page.overall_confidence = running
            yield event(CONFIDENCE_CHANGED, M_EVIDENCE, confidence=running, from_source=agent.name)
            await pause()

    # Direct phone verification — the society's real-world action, the decisive
    # evidence step after the passive sources land. In live Twilio mode it dials
    # the operator-controlled TWILIO_TO_NUMBER (never a provider's real office);
    # otherwise the call is fully simulated. Either way the same evidence
    # artifact lands and the demo never breaks.
    pv = PhoneVerificationAgent()
    yield event(AGENT_STARTED, M_EVIDENCE, agent=pv.name)
    async for st in pv.call_states(ctx):
        yield event(CALL_STATE_CHANGED, M_EVIDENCE, state=st["state"], label=st["label"])
        await pause(0.8)
    for ev in await pv.run(ctx):
        page.add_evidence(ev)
        yield event(EVIDENCE_ADDED, M_EVIDENCE, evidence=ev.to_dict())
        await pause(0.6)
    running = round(min(0.95, running + AGENT_OVERALL_WEIGHT.get(pv.name, 0.04)), 2)
    page.overall_confidence = running
    yield event(CONFIDENCE_CHANGED, M_EVIDENCE, confidence=running, from_source=pv.name)
    await pause()
    yield _ms(MILESTONE_COMPLETE, M_EVIDENCE)
    await pause()

    # -- Milestone 3: Confidence updated (reconcile -> per-field) --------
    yield _ms(MILESTONE_STARTED, M_CONFIDENCE)
    yield event(AGENT_STARTED, M_CONFIDENCE, agent=EvidenceAgent.name)
    findings = await EvidenceAgent().run(ctx)  # per-field confidence + proposed
    await pause(0.4)
    yield event(
        CONFIDENCE_CHANGED,
        M_CONFIDENCE,
        confidence=page.overall_confidence,
        from_source=EvidenceAgent.name,
        findings=findings,
        fields={n: fs.confidence for n, fs in page.fields.items()},
    )
    yield _ms(MILESTONE_COMPLETE, M_CONFIDENCE)
    await pause()

    # -- Publishing Agent: gate every field with evidence ----------------
    pub = PublishingAgent()
    decisions = pub.decisions(page)
    rationales = pub.rationales(page)
    comm = CommunicationAgent()
    today = _today()

    published = [d for d in decisions if d.publishes]
    routed = [d for d in decisions if not d.publishes]

    # -- Milestone 4: Provider page updated ------------------------------
    yield _ms(MILESTONE_STARTED, M_PAGE)
    corrected_fields = []
    for d in published:
        fs = page.fields[d.field]
        if fs.proposed_value and fs.proposed_value != fs.current_value:
            fs.old_value = fs.current_value
            fs.current_value = fs.proposed_value
            fs.proposed_value = None
            corrected_fields.append(fs)
            yield event(
                FIELD_PROPOSED,
                M_PAGE,
                field=fs.name,
                label=fs.label,
                old=fs.old_value,
                new=fs.current_value,
            )
            await pause()
        fs.status = FS_PUBLISHED
        yield event(
            FIELD_PUBLISHED,
            M_PAGE,
            field=fs.name,
            label=fs.label,
            value=fs.current_value,
            confidence=fs.confidence,
            corrected=bool(fs.old_value),
            rationale=rationales.get(fs.name, d.reason),
        )
        await pause(0.7)

    # Verification history + active follow-up task.
    called = any(ev.agent == PhoneVerificationAgent.name for ev in page.evidence)
    if corrected_fields:
        fs = corrected_fields[0]
        entry = HistoryEntry(
            text=(
                f"{fs.label} corrected from {fs.old_value} to {fs.current_value} via "
                "Psychology Today and NPI Registry; corroborated by prior verification."
            ),
            date=today,
        )
    else:
        entry = HistoryEntry(
            text="Contact details reconfirmed against Psychology Today and the NPI Registry.",
            date=today,
        )
    page.history.append(entry)
    yield event(HISTORY_ADDED, M_PAGE, entry=entry.to_dict())
    await pause()

    if called:
        call_entry = HistoryEntry(
            text=(
                "Office confirmed by phone: accepting new teen patients. "
                "Medicaid participation pending human review."
            ),
            date=today,
        )
        page.history.append(call_entry)
        yield event(HISTORY_ADDED, M_PAGE, entry=call_entry.to_dict())
        await pause()

    # Follow-up confirmation task — unless the society already reached the office
    # directly on the verification call (that contact closes the loop).
    if corrected_fields and not called:
        task = comm.verification_task(page, corrected_fields[0], corrected_fields[0].current_value)
        page.tasks.append(task)
        yield event(TASK_CREATED, M_PAGE, task=task.to_dict())
        await pause(0.6)

    page.status = STATUS_VERIFIED
    page.verified_date = today
    yield event(
        STATUS_CHANGED,
        M_PAGE,
        status=STATUS_VERIFIED,
        label="Verified today",
        verified_date=today,
    )
    yield _ms(MILESTONE_COMPLETE, M_PAGE)
    await pause()

    # -- Milestone 5: Needs human review ---------------------------------
    yield _ms(MILESTONE_STARTED, M_REVIEW)
    for d in routed:
        fs = page.fields[d.field]
        fs.status = FS_ROUTED
        yield event(
            FIELD_ROUTED_TO_LIVE,
            M_REVIEW,
            field=fs.name,
            label=fs.label,
            reason=rationales.get(fs.name, d.reason),
            confidence=fs.confidence,
            risk=fs.risk,
        )
        await pause(0.6)
        task = comm.human_review_task(page, fs, d.reason)
        page.tasks.append(task)
        yield event(TASK_CREATED, M_REVIEW, task=task.to_dict())
        await pause()
    yield _ms(MILESTONE_COMPLETE, M_REVIEW)

    # -- Milestone 6: Complete -------------------------------------------
    yield _ms(MILESTONE_STARTED, M_COMPLETE)
    store.save_page(page)  # persist — the compounding artifact
    yield event(
        INVESTIGATION_COMPLETE,
        M_COMPLETE,
        message="This provider page is now more trustworthy for every future OpenPanels family.",
        headline=f"1 escalation resolved · {len(page.history)} update(s) published · permanently improved OpenPanels",
        page=page.to_dict(),
    )
    yield _ms(MILESTONE_COMPLETE, M_COMPLETE)


async def resolve(
    provider_id: str, complaint: str, *, live_fetch: bool = True
) -> dict:
    """Run an investigation to completion (no delay) and return the final page +
    a compact event log. Used by the MCP server and the eval harness.
    """
    events: list[dict] = []
    async for evt in investigate(
        provider_id, complaint, live_fetch=live_fetch, step_delay=0.0
    ):
        events.append(evt)
    page = store.get_page(provider_id)
    return {
        "page": page.to_dict() if page else None,
        "events": events,
    }
