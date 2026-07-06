"""Core data model for Escalation Room Society.

The shared artifact is the **provider page**: a dataset row plus evolving
verification state (status, confidence, evidence[], history[], tasks[]). Agents
write to it; the frontend renders and animates its transitions.

Plain dataclasses (not pydantic) keep this dependency-light and trivially
JSON-serializable via `to_dict()` for both the API and state persistence.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass
from dataclasses import field as dc_field
from typing import Any, Optional


# --- status / risk vocab (kept as plain strings for JSON friendliness) -------

RISK_LOW = "low"
RISK_HIGH = "high"

# Provider-page level status
STATUS_UNVERIFIED = "unverified"
STATUS_IN_PROGRESS = "in_progress"          # "Verification in progress"
STATUS_VERIFIED = "verified"                # "Verified today"

# Per-field status
FIELD_UNVERIFIED = "unverified"
FIELD_IN_PROGRESS = "in_progress"
FIELD_PUBLISHED = "published"               # auto-published to OpenPanels
FIELD_ROUTED_TO_LIVE = "routed_to_live"     # handed to Escalation Room Live

LIVE = "Escalation Room Live"


def _now() -> float:
    return time.time()


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class Evidence:
    """One piece of evidence produced by an agent.

    `source` + `summary` are public (shown on the page). `agent` is hidden until
    the "Why do I trust this?" expander is opened — the only place agents surface.
    """

    source: str                        # public label, e.g. "Psychology Today"
    summary: str                       # public one-liner, e.g. "Phone number updated"
    agent: str                         # hidden: which agent produced it
    field: Optional[str] = None        # provider field it supports, e.g. "phone"
    detail: str = ""                   # longer human explanation
    supports_value: Optional[str] = None
    url: Optional[str] = None
    weight: float = 0.0                # contribution to field confidence
    milestone: int = 2
    id: str = dc_field(default_factory=lambda: _uid("ev"))
    timestamp: float = dc_field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FieldState:
    """A single verifiable field on the provider page and its verification state."""

    name: str                          # machine name, e.g. "phone"
    label: str                         # display label, e.g. "Phone"
    current_value: Optional[str] = None
    proposed_value: Optional[str] = None
    old_value: Optional[str] = None    # set when a value is corrected (strike-through)
    confidence: float = 0.0
    risk: str = RISK_LOW
    status: str = FIELD_UNVERIFIED
    evidence_ids: list[str] = dc_field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HistoryEntry:
    """A timestamped verification-history line on the page."""

    text: str
    date: str                          # human-readable, e.g. "Jul 1, 2026"
    source: str = "society"            # "society" | "prior"
    timestamp: float = dc_field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Task:
    """Work emitted by the Communication Agent / a field routed to Live.

    Never sends anything itself — it is a task for a human to execute via
    Escalation Room Live.
    """

    type: str                          # "verification_call" | "human_review"
    title: str
    detail: str
    field: Optional[str] = None
    routed_to: str = LIVE
    status: str = "open"
    created_by: str = "Communication Agent"
    id: str = dc_field(default_factory=lambda: _uid("task"))
    timestamp: float = dc_field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderPage:
    """The product: one dataset row + evolving verification state."""

    id: str
    name: str
    credentials: str = ""
    profile_url: str = ""
    location: str = ""
    npi: Optional[str] = None

    # Verifiable fields, keyed by field name (phone, medicaid, ...).
    fields: dict[str, FieldState] = dc_field(default_factory=dict)

    # Rich display context (from the dataset row).
    specialties: str = ""
    approaches: str = ""
    works_with_teens: str = ""
    summary: str = ""                  # emotional tone / short blurb

    # Evolving verification state.
    overall_confidence: float = 0.41
    status: str = STATUS_UNVERIFIED
    verified_date: Optional[str] = None
    evidence: list[Evidence] = dc_field(default_factory=list)
    history: list[HistoryEntry] = dc_field(default_factory=list)
    tasks: list[Task] = dc_field(default_factory=list)

    def get_field(self, name: str) -> Optional[FieldState]:
        return self.fields.get(name)

    def add_evidence(self, ev: Evidence) -> None:
        self.evidence.append(ev)
        if ev.field and ev.field in self.fields:
            self.fields[ev.field].evidence_ids.append(ev.id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "credentials": self.credentials,
            "profile_url": self.profile_url,
            "location": self.location,
            "npi": self.npi,
            "fields": {k: v.to_dict() for k, v in self.fields.items()},
            "specialties": self.specialties,
            "approaches": self.approaches,
            "works_with_teens": self.works_with_teens,
            "summary": self.summary,
            "overall_confidence": round(self.overall_confidence, 2),
            "status": self.status,
            "verified_date": self.verified_date,
            "evidence": [e.to_dict() for e in self.evidence],
            "history": [h.to_dict() for h in self.history],
            "tasks": [t.to_dict() for t in self.tasks],
        }


@dataclass
class Escalation:
    """A synthetic family escalation about a provider (the investigation input)."""

    provider_id: str
    complaint: str
    id: str = dc_field(default_factory=lambda: _uid("esc"))
    timestamp: float = dc_field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
