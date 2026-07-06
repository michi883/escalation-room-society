"""Evidence Agent — reconciles corroborating / conflicting evidence into findings
plus a per-field confidence.

Per-field confidence is deterministic (sum of the weights of the evidence
supporting that field, capped) so the demo and the eval are stable and honest.
Qwen produces the human-readable reconciliation narrative (and would resolve
genuine conflicts in live mode).
"""

from __future__ import annotations

from ..models import ProviderPage
from ..qwen_client import qwen
from .base import Agent, AgentContext

_RECONCILE_SYSTEM = (
    "You are a healthcare-directory evidence reconciler. Given evidence items for "
    "a provider, summarize per-field findings and note any conflicts. Return JSON "
    "with keys 'findings' (object mapping field -> short finding) and 'conflicts' "
    "(array of short strings)."
)

CONFIDENCE_CAP = 0.97


class EvidenceAgent(Agent):
    name = "Evidence Agent"

    @staticmethod
    def field_confidence(page: ProviderPage, field_name: str) -> float:
        total = sum(ev.weight for ev in page.evidence if ev.field == field_name)
        return round(min(CONFIDENCE_CAP, total), 2)

    @staticmethod
    def _describe(page: ProviderPage) -> str:
        lines = [f"Provider: {page.name} ({page.credentials or 'credential unconfirmed'})"]
        for ev in page.evidence:
            lines.append(
                f"- [{ev.source}] {ev.summary} (field={ev.field}, "
                f"value={ev.supports_value}): {ev.detail}"
            )
        return "\n".join(lines)

    async def run(self, ctx: AgentContext) -> dict:
        page = ctx.page

        # Deterministic per-field confidence from accumulated evidence.
        for fname, fs in page.fields.items():
            fs.confidence = self.field_confidence(page, fname)

        # Propose corrected values where evidence disagrees with what's on file.
        for ev in page.evidence:
            if not ev.field or ev.supports_value is None:
                continue
            fs = page.fields.get(ev.field)
            if fs and ev.field == "phone" and ev.supports_value != fs.current_value:
                fs.proposed_value = ev.supports_value

        # Narrative reconciliation (Qwen in live mode; canned in mock mode).
        findings = qwen.chat_json(
            _RECONCILE_SYSTEM, self._describe(page), mock_key="evidence_reconcile"
        )
        return findings
