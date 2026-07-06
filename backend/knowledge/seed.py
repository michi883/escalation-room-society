"""Seeded knowledge: prior verification records the History Agent reads, plus the
canonical demo escalation.

These records represent OpenPanels' existing verification memory — the "previous
verification: last verified Nov 2025" evidence that lets confidence compound over
time rather than starting from zero on every escalation.
"""

from __future__ import annotations

from ..models import HistoryEntry

# The validated demo provider (Crystal Bent-Taylor, PT id 1717288).
DEMO_PROVIDER_ID = "1717288"
DEMO_COMPLAINT = "I called this number and it was disconnected."

# Prior verification records keyed by provider id.
_PRIOR: dict[str, list[dict]] = {
    "1717288": [
        {
            "date": "Nov 12, 2025",
            "text": (
                "Phone and Medicaid acceptance last verified against the "
                "Psychology Today profile. Confidence 0.88."
            ),
            "source": "prior",
        },
    ],
}


def prior_history(provider_id: str) -> list[HistoryEntry]:
    """Prior verification-history entries for a provider (oldest first)."""
    return [HistoryEntry(**rec) for rec in _PRIOR.get(provider_id, [])]


def has_prior(provider_id: str) -> bool:
    return provider_id in _PRIOR


# --- "living directory" seed ------------------------------------------------
# OpenPanels is a large, continuously maintained directory. The full dataset has
# ~266 providers; we ship a small validated subset but present directory-level
# stats so the product feels alive. These base offsets + the subset's states
# produce e.g. "266 providers · 18 verified today · 4 under review", and the
# count ticks up when the demo provider is verified.
TOTAL_PROVIDERS = 266
BASE_VERIFIED_TODAY = 17
BASE_UNDER_REVIEW = 2

# Illustrative trust states across the sample providers, so not every card looks
# identical. The demo provider (1717288, Crystal) is deliberately absent → it
# starts "never verified" and becomes "verified today" on camera.
# verified_date "__TODAY__" is resolved to the current date at runtime.
DIRECTORY_SEED: dict[str, dict] = {
    "795362":  {"status": "verified",    "overall_confidence": 0.93, "verified_date": "__TODAY__"},   # verified today
    "1729818": {"status": "in_progress", "overall_confidence": 0.62, "verified_date": None},          # in progress
    "1664791": {"status": "review",      "overall_confidence": 0.74, "verified_date": None},           # human review
    "1659576": {"status": "verified",    "overall_confidence": 0.88, "verified_date": "Jun 28, 2026"}, # verified earlier
    "932555":  {"status": "unverified",  "overall_confidence": 0.41, "verified_date": None},           # never verified
}
