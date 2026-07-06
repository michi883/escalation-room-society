"""Phone Verification Agent — the society's real-world action: one outbound
verification call over the phone network.

Mock-first and safe by design:

- By default (and whenever ENABLE_TWILIO != 1 or the TWILIO_* config is
  incomplete) the call is SIMULATED — same states, same evidence artifact,
  zero network.
- With ENABLE_TWILIO=1 and full TWILIO_* config, ONE real call is placed via
  the Twilio REST API — always to TWILIO_TO_NUMBER, a number the demo operator
  controls and answers on camera as the receptionist. The agent NEVER dials a
  provider's real office; the destination comes only from env, never from
  provider data.

The scripted call verifies the one thing passive sources cannot know — whether
there is an opening *today* — asking two questions (is the provider accepting
new teen patients right now; does the practice take Medicaid) with pauses so
the receptionist can answer aloud on camera. No phone numbers are ever spoken,
so the recording stays publishable. Answers are not machine-transcribed (that
would need a public webhook); the recorded outcome is the scripted demo result
— teen availability confirmed, Medicaid uncertain — seeded like the History
Agent. The real-world action on camera is the call itself.
"""

from __future__ import annotations

import asyncio
import os
from typing import AsyncIterator, Optional
from xml.sax.saxutils import escape

import httpx

from ..events import (
    CALL_COMPLETE,
    CALL_CONNECTED,
    CALL_DIALING,
    CALL_FAILED,
    M_EVIDENCE,
)
from ..models import Evidence
from .base import Agent, AgentContext

TWILIO_API = "https://api.twilio.com/2010-04-01"

# Viewer-facing one-liners for each call state (the detail panel prints these).
STATE_LABELS = {
    CALL_DIALING: "📞 Verification Agent is calling the provider's office…",
    CALL_CONNECTED: "Connected — verifying teen availability and Medicaid",
    CALL_COMPLETE: "Verification call complete — answers recorded",
    CALL_FAILED: "Call could not be completed — continuing with simulated verification",
}

_TERMINAL_FAILURES = {"busy", "failed", "no-answer", "canceled"}


def _twilio_config() -> Optional[dict[str, str]]:
    """The full Twilio config, or None if any piece is missing. All four values
    are required; the destination number only ever comes from env."""
    cfg = {
        "sid": os.getenv("TWILIO_ACCOUNT_SID", ""),
        "token": os.getenv("TWILIO_AUTH_TOKEN", ""),
        "from": os.getenv("TWILIO_FROM_NUMBER", ""),
        "to": os.getenv("TWILIO_TO_NUMBER", ""),
    }
    return cfg if all(cfg.values()) else None


def twilio_enabled() -> bool:
    return os.getenv("ENABLE_TWILIO") == "1" and _twilio_config() is not None


class PhoneVerificationAgent(Agent):
    name = "Phone Verification Agent"

    def _twiml(self, ctx: AgentContext) -> str:
        """The scripted questions, with pauses for the receptionist to answer.
        Deliberately speaks no phone numbers so the demo audio is publishable."""
        name = escape(ctx.page.name)
        greeting = (
            "Hello, this is the OpenPanels verification service with two quick "
            f"questions about the practice of {name}."
        )
        questions = [
            "First: is the provider currently accepting new teen patients?",
            "Second: does the practice currently accept Medicaid?",
        ]
        goodbye = "Thank you. That completes the verification. Goodbye."
        return (
            '<?xml version="1.0" encoding="UTF-8"?><Response>'
            f'<Pause length="1"/><Say>{greeting}</Say><Pause length="2"/>'
            + "".join(f'<Say>{q}</Say><Pause length="6"/>' for q in questions)
            + f"<Say>{goodbye}</Say><Hangup/></Response>"
        )

    async def call_states(self, ctx: AgentContext) -> AsyncIterator[dict]:
        """Yield {'state', 'label'} transitions for the verification call —
        a real Twilio call when armed (and live fetches allowed), simulated
        otherwise."""
        if twilio_enabled() and ctx.live_fetch:
            async for st in self._real_call(ctx):
                yield st
        else:
            for state in (CALL_DIALING, CALL_CONNECTED, CALL_COMPLETE):
                yield {"state": state, "label": STATE_LABELS[state]}

    async def _real_call(self, ctx: AgentContext) -> AsyncIterator[dict]:
        cfg = _twilio_config()
        yield {"state": CALL_DIALING, "label": STATE_LABELS[CALL_DIALING]}
        async with httpx.AsyncClient(auth=(cfg["sid"], cfg["token"]), timeout=15.0) as client:
            try:
                resp = await client.post(
                    f"{TWILIO_API}/Accounts/{cfg['sid']}/Calls.json",
                    data={"To": cfg["to"], "From": cfg["from"], "Twiml": self._twiml(ctx)},
                )
                resp.raise_for_status()
                call_sid = resp.json()["sid"]
            except Exception:
                yield {"state": CALL_FAILED, "label": STATE_LABELS[CALL_FAILED]}
                return

            connected = False
            for _ in range(90):  # poll for up to ~3 minutes
                await asyncio.sleep(2.0)
                try:
                    resp = await client.get(
                        f"{TWILIO_API}/Accounts/{cfg['sid']}/Calls/{call_sid}.json"
                    )
                    status = resp.json().get("status", "")
                except Exception:
                    continue  # transient poll error; keep waiting
                if status == "in-progress" and not connected:
                    connected = True
                    yield {"state": CALL_CONNECTED, "label": STATE_LABELS[CALL_CONNECTED]}
                elif status == "completed":
                    if not connected:  # answered and ended between polls
                        yield {"state": CALL_CONNECTED, "label": STATE_LABELS[CALL_CONNECTED]}
                    yield {"state": CALL_COMPLETE, "label": STATE_LABELS[CALL_COMPLETE]}
                    return
                elif status in _TERMINAL_FAILURES:
                    yield {"state": CALL_FAILED, "label": STATE_LABELS[CALL_FAILED]}
                    return
        yield {"state": CALL_FAILED, "label": STATE_LABELS[CALL_FAILED]}

    async def run(self, ctx: AgentContext) -> list[Evidence]:
        """The evidence artifact for the scripted demo outcome: teen availability
        confirmed, Medicaid uncertain."""
        return [
            Evidence(
                source="Direct phone verification",
                summary="Office confirmed openings for new teen patients",
                agent=self.name,
                field="accepting_new_patients",
                supports_value="Yes",
                weight=0.12,
                detail=(
                    "Outbound verification call to the practice: the receptionist "
                    "confirmed the provider is accepting new teen patients right now — "
                    "the real-time availability no directory listing can prove. "
                    "Medicaid participation could not be confidently confirmed on the "
                    "call, so that field stays with human review in Escalation Room Live."
                ),
                milestone=M_EVIDENCE,
            )
        ]
