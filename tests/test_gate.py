"""The gate is the honest core — test it directly."""

from backend.gate import PUBLISH, ROUTE_TO_LIVE, THRESHOLD, decide
from backend.models import RISK_HIGH, RISK_LOW, FieldState


def _field(name="phone", confidence=0.9, risk=RISK_LOW):
    return FieldState(name=name, label=name, confidence=confidence, risk=risk)


def test_low_risk_high_confidence_publishes():
    d = decide(_field(confidence=0.91, risk=RISK_LOW))
    assert d.action == PUBLISH and d.publishes


def test_low_risk_below_threshold_routes():
    d = decide(_field(confidence=0.70, risk=RISK_LOW))
    assert d.action == ROUTE_TO_LIVE and not d.publishes


def test_high_risk_always_routes_even_when_confident():
    # Medicaid: even a fully corroborated high-impact field must not auto-publish.
    d = decide(_field(name="medicaid", confidence=0.99, risk=RISK_HIGH))
    assert d.action == ROUTE_TO_LIVE
    assert "family" in d.reason.lower()


def test_threshold_boundary_is_inclusive():
    assert decide(_field(confidence=THRESHOLD, risk=RISK_LOW)).publishes
    assert not decide(_field(confidence=THRESHOLD - 0.01, risk=RISK_LOW)).publishes
