"""The confidence x risk gate — the honest core of the design.

Each proposed change carries a confidence (from corroborating evidence) and a
risk (impact if wrong). A field auto-publishes only when confidence is high AND
risk is low; otherwise it routes to Escalation Room Live. This gate *is* the
Society/Live boundary made concrete: wrongly removing Medicaid acceptance denies
a family a real option, so it never auto-publishes.

Pure and dependency-light so it is trivially unit-testable and drives the eval.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import RISK_HIGH, FieldState

# Confidence required to auto-publish a low-risk field.
THRESHOLD = 0.80

PUBLISH = "publish"
ROUTE_TO_LIVE = "route_to_live"


@dataclass
class Decision:
    field: str
    action: str          # PUBLISH | ROUTE_TO_LIVE
    reason: str
    confidence: float
    risk: str

    @property
    def publishes(self) -> bool:
        return self.action == PUBLISH


def decide(field: FieldState, threshold: float = THRESHOLD) -> Decision:
    """Apply the gate to a single field."""
    high_risk = field.risk == RISK_HIGH
    confident = field.confidence >= threshold

    if not high_risk and confident:
        return Decision(
            field=field.name,
            action=PUBLISH,
            reason=(
                f"Low-risk field at confidence {field.confidence:.2f} "
                f"(>= {threshold:.2f}) — safe to auto-publish to OpenPanels."
            ),
            confidence=field.confidence,
            risk=field.risk,
        )

    if high_risk:
        reason = (
            "High-impact field — a wrong change could deny a family a real option, "
            "so it routes to human review in Escalation Room Live instead of "
            "auto-publishing."
        )
    else:
        reason = (
            f"Confidence {field.confidence:.2f} is below the {threshold:.2f} "
            "threshold — routed to Escalation Room Live for human review."
        )
    return Decision(
        field=field.name,
        action=ROUTE_TO_LIVE,
        reason=reason,
        confidence=field.confidence,
        risk=field.risk,
    )
