"""Profile Agent — fetches the provider's Psychology Today profile and extracts
contact / insurance signals. This is a REAL fetch (best-effort, with a cached
snapshot fallback if Psychology Today's bot protection blocks the request).
"""

from __future__ import annotations

import re
from pathlib import Path

from ..events import M_EVIDENCE
from ..models import Evidence
from ..net import get_text
from ..qwen_client import qwen
from .base import Agent, AgentContext

_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / "data" / "snapshots"

_EXTRACT_SYSTEM = (
    "You extract structured facts from a therapist's Psychology Today profile. "
    "Return JSON with keys: phone (string or null, formatted like (929) 333-3619), "
    "accepting_new_patients ('Yes'/'No'/null), medicaid_mentioned (boolean), "
    "address (string or null), notes (short string)."
)


def _html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class ProfileAgent(Agent):
    name = "Profile Agent"

    def _profile_text(self, ctx: AgentContext) -> str:
        page = ctx.page
        if ctx.live_fetch and page.profile_url:
            html = get_text(page.profile_url)
            if html:
                return _html_to_text(html)[:6000]
        # Fallback: cached snapshot (keeps the demo reliable when PT blocks us).
        snap = _SNAPSHOT_DIR / f"pt_{page.id}.txt"
        if snap.exists():
            return snap.read_text(encoding="utf-8")
        return ""

    async def run(self, ctx: AgentContext) -> list[Evidence]:
        page = ctx.page
        text = self._profile_text(ctx)
        if not text:
            return []

        extracted = qwen.chat_json(
            _EXTRACT_SYSTEM,
            f"Profile for {page.name}:\n\n{text}",
            mock_key="profile_extract",
        )

        evidence: list[Evidence] = []
        phone = extracted.get("phone")
        current_phone = page.fields["phone"].current_value
        if phone and phone != current_phone:
            evidence.append(
                Evidence(
                    source="Psychology Today",
                    summary="Phone number updated",
                    agent=self.name,
                    field="phone",
                    supports_value=phone,
                    weight=0.72,
                    detail=(
                        f"The live profile lists {phone}. The number on file "
                        f"({current_phone}) appears to be stale/disconnected."
                    ),
                    url=page.profile_url,
                    milestone=M_EVIDENCE,
                )
            )

        if extracted.get("accepting_new_patients"):
            evidence.append(
                Evidence(
                    source="Psychology Today",
                    summary="Accepting new patients confirmed",
                    agent=self.name,
                    field="accepting_new_patients",
                    supports_value=str(extracted["accepting_new_patients"]),
                    weight=0.85,
                    detail="The profile states the provider is accepting new clients.",
                    url=page.profile_url,
                    milestone=M_EVIDENCE,
                )
            )

        if extracted.get("medicaid_mentioned"):
            evidence.append(
                Evidence(
                    source="Psychology Today",
                    summary="Medicaid listed among accepted insurances",
                    agent=self.name,
                    field="medicaid",
                    supports_value="Yes",
                    weight=0.72,
                    detail="The profile lists Medicaid among accepted insurances.",
                    url=page.profile_url,
                    milestone=M_EVIDENCE,
                )
            )
        return evidence
