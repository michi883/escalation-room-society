"""Per-field confidence reconciliation."""

from backend.agents.evidence_agent import CONFIDENCE_CAP, EvidenceAgent
from backend.models import Evidence, FieldState, ProviderPage


def _page():
    return ProviderPage(
        id="x",
        name="Test Provider",
        fields={
            "phone": FieldState(name="phone", label="Phone", current_value="(000) 000-0000"),
            "medicaid": FieldState(name="medicaid", label="Medicaid", current_value="Yes"),
        },
    )


def test_confidence_sums_supporting_weights():
    page = _page()
    page.add_evidence(Evidence(source="Psychology Today", summary="", agent="Profile Agent",
                               field="phone", supports_value="(929) 333-3619", weight=0.72))
    page.add_evidence(Evidence(source="Previous verification", summary="", agent="History Agent",
                               field="phone", weight=0.19))
    assert EvidenceAgent.field_confidence(page, "phone") == 0.91


def test_unsupported_field_has_zero_confidence():
    assert EvidenceAgent.field_confidence(_page(), "medicaid") == 0.0


def test_confidence_is_capped():
    page = _page()
    for _ in range(5):
        page.add_evidence(Evidence(source="s", summary="", agent="a", field="phone", weight=0.5))
    assert EvidenceAgent.field_confidence(page, "phone") == CONFIDENCE_CAP


def test_reconcile_proposes_corrected_phone():
    import asyncio
    from backend.agents.base import AgentContext

    page = _page()
    page.add_evidence(Evidence(source="Psychology Today", summary="Phone number updated",
                               agent="Profile Agent", field="phone",
                               supports_value="(929) 333-3619", weight=0.72))
    asyncio.run(EvidenceAgent().run(AgentContext(page=page, complaint="disconnected")))
    assert page.fields["phone"].proposed_value == "(929) 333-3619"
    assert page.fields["phone"].confidence == 0.72
