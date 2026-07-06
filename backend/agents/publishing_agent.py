"""Publishing Agent (formerly Decision Agent) — applies the gate to each field.

Its role is deliberately visible: it either PUBLISHES a safe update to OpenPanels
(with an audit trail) or ROUTES a risky field to Escalation Room Live. The gate
decision itself is the pure function in gate.py; Qwen supplies the audit-trail
rationale for each field.
"""

from __future__ import annotations

from ..gate import Decision, decide
from ..models import ProviderPage
from ..qwen_client import qwen
from .base import Agent, AgentContext

_RATIONALE_SYSTEM = (
    "You write short audit-trail rationales for a healthcare directory. For each "
    "field decision (publish or route-to-human-review), give a one-sentence "
    "justification. Return JSON mapping field name -> rationale string."
)


class PublishingAgent(Agent):
    name = "Publishing Agent"

    @staticmethod
    def decisions(page: ProviderPage) -> list[Decision]:
        """Gate every field that has supporting evidence."""
        return [decide(fs) for fs in page.fields.values() if fs.evidence_ids]

    def rationales(self, page: ProviderPage) -> dict:
        return qwen.chat_json(
            _RATIONALE_SYSTEM,
            "\n".join(
                f"- {fs.label} ({fs.name}): confidence {fs.confidence:.2f}, risk {fs.risk}"
                for fs in page.fields.values()
                if fs.evidence_ids
            ),
            mock_key="publish_rationale",
            decision=True,  # use the stronger model for the decision step
        )

    async def run(self, ctx: AgentContext) -> list[Decision]:
        return self.decisions(ctx.page)
