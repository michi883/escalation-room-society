"""Knowledge store: seeds provider pages from the validated TSV subset, persists
evolving verification state to JSON (so resolutions compound), and answers
history recall.

The store is the single source of truth. `get_page` returns a fresh page built
from the dataset row overlaid with any persisted verification state; the
orchestrator mutates a page during an investigation and calls `save_page` when
done. `reset_page` restores seed state so the demo can be re-recorded.
"""

from __future__ import annotations

import copy
import csv
import json
from datetime import date
from pathlib import Path
from typing import Any, Optional

from ..models import (
    FIELD_UNVERIFIED,
    RISK_HIGH,
    RISK_LOW,
    STATUS_UNVERIFIED,
    Evidence,
    FieldState,
    HistoryEntry,
    ProviderPage,
    Task,
)
from . import seed

# --- paths ------------------------------------------------------------------

_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = _ROOT / "data"
SUBSET_TSV = DATA_DIR / "providers_subset.tsv"
STATE_JSON = DATA_DIR / "state.json"

# --- demo staging -----------------------------------------------------------
# The demo provider's page is seeded with a STALE phone (reserved fictional
# 555-01xx range) so the "I called this number and it was disconnected"
# complaint drives a *visible* correction to the current number found on PT.
STALE_PHONE = "(646) 555-0198"
SEED_CONFIDENCE = 0.41

# Which fields we track as verifiable state, with display label and risk.
FIELD_SPECS: list[dict[str, str]] = [
    {"name": "phone", "label": "Phone", "risk": RISK_LOW},
    {"name": "address", "label": "Practice address", "risk": RISK_LOW},
    {"name": "accepting_new_patients", "label": "Accepting new patients", "risk": RISK_LOW},
    {"name": "medicaid", "label": "Accepts Medicaid", "risk": RISK_HIGH},
]


def _provider_id_from_url(url: str) -> str:
    return url.rstrip("/").split("/")[-1] if url else ""


def _format_phone(raw: str) -> Optional[str]:
    """+19293333619 -> (929) 333-3619; passes through already-formatted values."""
    if not raw:
        return None
    digits = "".join(c for c in raw if c.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[0:3]}) {digits[3:6]}-{digits[6:]}"
    return raw.strip() or None


def _address_from_location(location: str) -> str:
    # Location column looks like "New York, NY 10001 · In-person"; keep the place.
    return location.split("·")[0].strip() if location else ""


def _today() -> str:
    return date.today().strftime("%b %d, %Y").replace(" 0", " ")


def _area(location: str) -> str:
    return "Online" if "online only" in (location or "").lower() else "Manhattan"


def _modality(location: str) -> str:
    part = location.split("·")[-1].lower() if "·" in location else (location or "").lower()
    has_ip = "in-person" in part or "in person" in part
    has_online = "online" in part
    if has_ip and has_online:
        return "both"
    if has_online:
        return "online"
    return "in-person"


def _clean_credentials(raw: str) -> str:
    # The dataset sometimes stores PT badges in this column ("Verified Verified",
    # "... 9 Endorsed"), which are not actual credentials. Strip them; the real
    # credential (e.g. LMSW) is confirmed via the NPI Registry lookup.
    drop = {"verified", "endorsed"}
    tokens = [t for t in (raw or "").split() if t.lower() not in drop and not t.isdigit()]
    return " ".join(tokens).strip()


# --- reconstruction of a page from persisted JSON ---------------------------

def _page_from_dict(d: dict[str, Any]) -> ProviderPage:
    return ProviderPage(
        id=d["id"],
        name=d["name"],
        credentials=d.get("credentials", ""),
        profile_url=d.get("profile_url", ""),
        location=d.get("location", ""),
        npi=d.get("npi"),
        fields={k: FieldState(**v) for k, v in d.get("fields", {}).items()},
        specialties=d.get("specialties", ""),
        approaches=d.get("approaches", ""),
        works_with_teens=d.get("works_with_teens", ""),
        summary=d.get("summary", ""),
        overall_confidence=d.get("overall_confidence", SEED_CONFIDENCE),
        status=d.get("status", STATUS_UNVERIFIED),
        verified_date=d.get("verified_date"),
        evidence=[Evidence(**e) for e in d.get("evidence", [])],
        history=[HistoryEntry(**h) for h in d.get("history", [])],
        tasks=[Task(**t) for t in d.get("tasks", [])],
    )


class KnowledgeStore:
    def __init__(self, subset_tsv: Path = SUBSET_TSV, state_json: Path = STATE_JSON):
        self.subset_tsv = subset_tsv
        self.state_json = state_json
        self._base: dict[str, ProviderPage] = self._load_base_pages()

    # -- base pages from the dataset -------------------------------------

    def _load_base_pages(self) -> dict[str, ProviderPage]:
        pages: dict[str, ProviderPage] = {}
        with open(self.subset_tsv, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                page = self._page_from_row(row)
                pages[page.id] = page
        return pages

    def _page_from_row(self, row: dict[str, str]) -> ProviderPage:
        url = (row.get("Psychology Today Profile") or "").strip()
        pid = _provider_id_from_url(url)
        phone = _format_phone((row.get("Contact") or "").strip())
        address = _address_from_location((row.get("Location / Online") or "").strip())
        medicaid = (row.get("Medicaid Listed") or "").strip() or "Unknown"

        # Demo provider carries a deliberately stale phone (see module docstring).
        if pid == seed.DEMO_PROVIDER_ID:
            phone = STALE_PHONE

        seed_values = {
            "phone": phone,
            "address": address or "New York, NY",
            "accepting_new_patients": "Yes",
            "medicaid": medicaid,
        }
        fields = {
            spec["name"]: FieldState(
                name=spec["name"],
                label=spec["label"],
                current_value=seed_values.get(spec["name"]),
                risk=spec["risk"],
                status=FIELD_UNVERIFIED,
            )
            for spec in FIELD_SPECS
        }

        return ProviderPage(
            id=pid,
            name=(row.get("Name") or "").strip(),
            credentials=_clean_credentials((row.get("Credentials") or "").strip()),
            profile_url=url,
            location=(row.get("Location / Online") or "").strip(),
            fields=fields,
            specialties=(row.get("Specialties") or "").strip(),
            approaches=(row.get("Treatment Approaches") or "").strip(),
            works_with_teens=(row.get("Works With Teens") or "").strip(),
            summary=(row.get("Emotional Tone") or "").strip(),
            overall_confidence=SEED_CONFIDENCE,
            status=STATUS_UNVERIFIED,
        )

    # -- persisted verification state ------------------------------------

    def _read_state(self) -> dict[str, Any]:
        if self.state_json.exists():
            try:
                return json.loads(self.state_json.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def _write_state(self, state: dict[str, Any]) -> None:
        self.state_json.parent.mkdir(parents=True, exist_ok=True)
        self.state_json.write_text(json.dumps(state, indent=2), encoding="utf-8")

    # -- public API (mirrors the MCP tools) ------------------------------

    def _effective_state(self, provider_id: str) -> dict[str, Any]:
        """Directory display state: persisted (real) > seeded > base unverified."""
        state = self._read_state()
        if provider_id in state:
            d = state[provider_id]
            return {
                "status": d.get("status", STATUS_UNVERIFIED),
                "overall_confidence": d.get("overall_confidence", SEED_CONFIDENCE),
                "verified_date": d.get("verified_date"),
            }
        seeded = seed.DIRECTORY_SEED.get(provider_id)
        if seeded:
            vd = seeded.get("verified_date")
            return {
                "status": seeded["status"],
                "overall_confidence": seeded.get("overall_confidence", SEED_CONFIDENCE),
                "verified_date": _today() if vd == "__TODAY__" else vd,
            }
        return {"status": STATUS_UNVERIFIED, "overall_confidence": SEED_CONFIDENCE, "verified_date": None}

    def list_pages(self) -> list[dict[str, Any]]:
        rows = []
        for base in self._base.values():
            st = self._effective_state(base.id)
            rows.append(
                {
                    "id": base.id,
                    "name": base.name,
                    "profession": base.credentials or "Therapist",
                    "specialty": "Teen therapist",
                    "area": _area(base.location),
                    "modality": _modality(base.location),
                    "status": st["status"],
                    "confidence": st["overall_confidence"],
                    "verified_date": st["verified_date"],
                }
            )
        return rows

    def directory_stats(self) -> dict[str, int]:
        today = _today()
        verified_today = under_review = 0
        for base in self._base.values():
            st = self._effective_state(base.id)
            if st["status"] == "verified" and st["verified_date"] == today:
                verified_today += 1
            if st["status"] in ("in_progress", "review"):
                under_review += 1
        return {
            "total": seed.TOTAL_PROVIDERS,
            "verified_today": seed.BASE_VERIFIED_TODAY + verified_today,
            "under_review": seed.BASE_UNDER_REVIEW + under_review,
        }

    def get_page(self, provider_id: str) -> Optional[ProviderPage]:
        """Fresh base page overlaid with persisted verification state, if any.

        Used for display: shows the compounding, resolved page after an
        investigation, or seed state before one.
        """
        state = self._read_state()
        if provider_id in state:
            return _page_from_dict(state[provider_id])
        return self.seed_page(provider_id)

    def seed_page(self, provider_id: str) -> Optional[ProviderPage]:
        """A fresh, un-persisted copy of the seed page.

        The orchestrator investigates from seed every time so the transformation
        always animates, regardless of prior resolutions.
        """
        base = self._base.get(provider_id)
        return copy.deepcopy(base) if base else None

    def save_page(self, page: ProviderPage) -> None:
        state = self._read_state()
        state[page.id] = page.to_dict()
        self._write_state(state)

    def reset_page(self, provider_id: str) -> Optional[ProviderPage]:
        """Drop persisted state so the demo starts fresh from seed."""
        state = self._read_state()
        if provider_id in state:
            del state[provider_id]
            self._write_state(state)
        return self._base.get(provider_id)

    def reset_all(self) -> None:
        self._write_state({})

    def recall_history(self, query: str = "") -> list[dict[str, Any]]:
        """Prior verification records + persisted page history matching `query`."""
        q = (query or "").lower()
        results: list[dict[str, Any]] = []

        # Seeded prior verification records.
        for pid, base in self._base.items():
            for h in seed.prior_history(pid):
                blob = f"{base.name} {h.text} {h.date}".lower()
                if not q or q in blob:
                    results.append({"provider_id": pid, "provider": base.name, **h.to_dict()})

        # History written by the society (persisted).
        state = self._read_state()
        for pid, pdict in state.items():
            name = pdict.get("name", "")
            for h in pdict.get("history", []):
                blob = f"{name} {h.get('text', '')} {h.get('date', '')}".lower()
                if not q or q in blob:
                    results.append({"provider_id": pid, "provider": name, **h})

        return results


# Module-level singleton used by the orchestrator, API, and MCP server.
store = KnowledgeStore()
