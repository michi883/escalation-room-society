"""Agent base class and shared investigation context.

Each agent produces an **artifact** (evidence, a reconciliation, a task, a
decision) rather than an opinion, and reads/writes the shared provider page.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import ProviderPage


@dataclass
class AgentContext:
    """Everything an agent needs for one investigation."""

    page: ProviderPage
    complaint: str
    live_fetch: bool = True   # attempt real network fetches (with graceful fallback)


class Agent:
    """Base agent. Subclasses set `name` and implement `run`."""

    name: str = "Agent"

    async def run(self, ctx: AgentContext):  # pragma: no cover - interface
        raise NotImplementedError
