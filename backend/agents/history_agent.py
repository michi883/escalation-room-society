"""History Agent — reads prior verification records from the knowledge base so
confidence can compound over time rather than restarting at zero. Seeded source.
"""

from __future__ import annotations

from ..events import M_EVIDENCE
from ..knowledge import seed
from ..models import Evidence
from .base import Agent, AgentContext


class HistoryAgent(Agent):
    name = "History Agent"

    async def run(self, ctx: AgentContext) -> list[Evidence]:
        priors = seed.prior_history(ctx.page.id)
        if not priors:
            return []
        latest = priors[-1]
        return [
            Evidence(
                source="Previous verification",
                summary=f"Last verified {latest.date}",
                agent=self.name,
                field="phone",  # corroborates the contact info that was verified before
                supports_value=None,
                weight=0.19,
                detail=latest.text,
                milestone=M_EVIDENCE,
            )
        ]
