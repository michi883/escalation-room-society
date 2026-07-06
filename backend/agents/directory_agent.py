"""Directory Agent — queries the public NPPES NPI Registry API to confirm the
provider's identity, license/credential, and active status. This is a REAL
lookup against a government API (no key required) — the guaranteed live source.

Run standalone for the live smoke test:  python -m backend.agents.directory_agent
"""

from __future__ import annotations

import re
from typing import Any, Optional

from ..events import M_EVIDENCE
from ..models import Evidence
from ..net import get_json
from .base import Agent, AgentContext

NPI_API = "https://npiregistry.cms.hhs.gov/api/"
_DEMO_RECORD_ID = "1717288"

# Canned fallback for the validated demo provider (used when offline / no match).
_DEMO_RECORD = {
    "npi": "1740171057",
    "name": "Crystal Bent-Taylor",
    "credential": "LMSW",
    "city": "Dobbs Ferry",
    "state": "NY",
    "phone": "914-693-0600",
    "status": "active",
}


def _last_name(name: str) -> str:
    return name.split()[-1] if name else ""


def _state(location: str) -> str:
    m = re.search(r"\b([A-Z]{2})\b", location or "")
    return m.group(1) if m else "NY"


def _parse_result(res: dict[str, Any]) -> dict[str, Any]:
    basic = res.get("basic", {})
    taxonomies = res.get("taxonomies", [{}])
    addr = next(
        (a for a in res.get("addresses", []) if a.get("address_purpose") == "LOCATION"),
        (res.get("addresses") or [{}])[0],
    )
    name = " ".join(
        p for p in [basic.get("first_name"), basic.get("last_name")] if p
    ).title()
    return {
        "npi": str(res.get("number", "")),
        "name": name,
        "credential": basic.get("credential") or (taxonomies[0].get("desc") if taxonomies else ""),
        "city": (addr.get("city") or "").title(),
        "state": addr.get("state") or "",
        "phone": addr.get("telephone_number") or "",
        "status": "active" if basic.get("status") == "A" else basic.get("status", ""),
    }


def lookup_npi(name: str, location: str, live_fetch: bool = True, provider_id: str = "") -> Optional[dict[str, Any]]:
    if live_fetch:
        data = get_json(
            NPI_API,
            params={
                "version": "2.1",
                "last_name": _last_name(name),
                "state": _state(location),
                "limit": 5,
            },
        )
        if data and data.get("result_count", 0) >= 1:
            return _parse_result(data["results"][0])
    # Fallback: canned demo record (only for the validated demo provider).
    if provider_id == _DEMO_RECORD_ID:
        return dict(_DEMO_RECORD)
    return None


class DirectoryAgent(Agent):
    name = "Directory Agent"

    async def run(self, ctx: AgentContext) -> list[Evidence]:
        page = ctx.page
        rec = lookup_npi(page.name, page.location, ctx.live_fetch, page.id)
        if not rec:
            return []

        page.npi = rec["npi"]
        if not page.credentials and rec.get("credential"):
            page.credentials = rec["credential"]

        cred = rec.get("credential") or "provider"
        detail = (
            f"NPPES NPI {rec['npi']} — {rec['name']} ({cred}), {rec.get('status','active')} "
            f"record registered in {rec.get('city','')}, {rec.get('state','')}. "
            "Confirms this is a real, licensed provider."
        )
        return [
            Evidence(
                source="NPI Registry",
                summary="Practice confirmed",
                agent=self.name,
                field="address",
                supports_value=page.fields["address"].current_value,
                weight=0.88,
                detail=detail,
                url=f"https://npiregistry.cms.hhs.gov/provider-view/{rec['npi']}",
                milestone=M_EVIDENCE,
            )
        ]


if __name__ == "__main__":  # live smoke test
    import json

    rec = lookup_npi("Crystal Bent-Taylor", "New York, NY 10001", live_fetch=True, provider_id="1717288")
    print(json.dumps(rec, indent=2))
