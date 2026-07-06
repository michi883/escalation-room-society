"""Communication Agent — performs the active step. It drafts verification tasks
and human-review handoffs, but NEVER autonomously contacts a real office; it emits
a task for a human to execute via Escalation Room Live. This is what makes the
society feel like it accomplishes work rather than only gathering it.
"""

from __future__ import annotations

from ..models import LIVE, FieldState, ProviderPage, Task
from .base import Agent, AgentContext


class CommunicationAgent(Agent):
    name = "Communication Agent"

    def human_review_task(self, page: ProviderPage, field: FieldState, reason: str) -> Task:
        return Task(
            type="human_review",
            title=f"Human review: {field.label} for {page.name}",
            detail=(
                f"{reason} Current value on file: '{field.current_value}'. "
                f"Please verify with the provider's office before changing."
            ),
            field=field.name,
            routed_to=LIVE,
            created_by=self.name,
        )

    def verification_task(self, page: ProviderPage, field: FieldState, new_value: str) -> Task:
        return Task(
            type="verification_call",
            title=f"Confirm corrected {field.label.lower()} for {page.name}",
            detail=(
                f"Draft: call/email the office to confirm the corrected "
                f"{field.label.lower()} '{new_value}'. Auto-published from corroborated "
                "evidence; this task closes the loop with a human touchpoint."
            ),
            field=field.name,
            routed_to=LIVE,
            created_by=self.name,
        )

    async def run(self, ctx: AgentContext):  # pragma: no cover - used via helpers
        return []
