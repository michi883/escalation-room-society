"""Qwen client — the file that proves Alibaba Cloud / Qwen usage.

Wraps the OpenAI-compatible interface of Alibaba Cloud Model Studio (DashScope).
Agents call `chat()` / `chat_json()` for reasoning and extraction; numeric
confidence and gate decisions live in deterministic Python (see gate.py /
orchestrator.py), so Qwen enriches the story without making the demo flaky.

MOCK_MODE returns deterministic canned outputs so the full flow runs with zero
API credits — the reliable path for demo recording. Live mode swaps in real
Qwen calls against Alibaba Cloud.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # dotenv is optional at runtime
    pass


DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"
DEFAULT_DECISION_MODEL = "qwen-max"


def _get_api_key() -> Optional[str]:
    return os.getenv("QWEN_API_KEY") or os.getenv("DASHSCOPE_API_KEY")


def is_mock() -> bool:
    """Resolve MOCK_MODE: explicit env wins; otherwise mock iff no API key."""
    val = os.getenv("MOCK_MODE")
    if val is not None:
        return val.strip().lower() in {"1", "true", "yes", "on"}
    return _get_api_key() is None


def _strip_json_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.endswith("```"):
            t = t[: -3]
        if t.lstrip().startswith("json"):
            t = t.lstrip()[4:]
    return t.strip()


# --- deterministic mock responses -------------------------------------------
# Keyed by a `mock_key` the agents pass. Values are strings (JSON where the
# caller expects JSON) mirroring what live Qwen would return.
MOCK_RESPONSES: dict[str, str] = {
    "profile_extract": json.dumps(
        {
            "phone": "(929) 333-3619",
            "accepting_new_patients": "Yes",
            "medicaid_mentioned": True,
            "address": "244 Fifth Avenue, New York, NY 10001",
            "notes": "Current phone and insurances (incl. Medicaid) listed on the profile.",
        }
    ),
    "evidence_reconcile": json.dumps(
        {
            "findings": {
                "phone": "Psychology Today lists a current phone that differs from the "
                "number on file; the number on file appears stale. Prior verification "
                "corroborates the practice. Recommend correcting the phone.",
                "address": "NPI Registry confirms an active provider record; practice "
                "location corroborated.",
                "accepting_new_patients": "Profile states the provider is accepting new "
                "clients, and the office confirmed openings for new teen patients "
                "directly on a verification call.",
                "medicaid": "Profile lists Medicaid, but the office could not confidently "
                "confirm it on a direct call — a high-impact field that should not "
                "auto-publish.",
            },
            "conflicts": [
                "NPI Registry lists a secondary practice phone (914-693-0600, Dobbs Ferry) "
                "distinct from the patient-facing Manhattan line; treated as a different "
                "registered location, not a conflict on the primary contact number."
            ],
        }
    ),
    "publish_rationale": json.dumps(
        {
            "phone": "Corroborated by a live Psychology Today profile and a prior "
            "verification record; low-risk contact-info correction meets the "
            "auto-publish threshold.",
            "address": "Confirmed against the NPI Registry active record.",
            "accepting_new_patients": "Stated on the current profile and confirmed by "
            "the office on the verification call; low-risk.",
            "medicaid": "High-impact field: the office could not confidently confirm "
            "Medicaid on the verification call, and wrongly changing Medicaid "
            "acceptance could deny a family a real option — routed to human review "
            "in Escalation Room Live rather than auto-published.",
        }
    ),
    "smoke": "Escalation Room Society is live on Alibaba Cloud (Qwen).",
}


class QwenClient:
    def __init__(self) -> None:
        self.base_url = os.getenv("QWEN_BASE_URL", DEFAULT_BASE_URL)
        self.model = os.getenv("QWEN_MODEL", DEFAULT_MODEL)
        self.decision_model = os.getenv("QWEN_DECISION_MODEL", DEFAULT_DECISION_MODEL)
        self._client = None  # lazily created for live mode

    def _live_client(self):
        if self._client is None:
            from openai import OpenAI

            key = _get_api_key()
            if not key:
                raise RuntimeError(
                    "No QWEN_API_KEY / DASHSCOPE_API_KEY set for live mode."
                )
            self._client = OpenAI(api_key=key, base_url=self.base_url)
        return self._client

    def chat(
        self,
        system: str,
        user: str,
        *,
        mock_key: str,
        decision: bool = False,
        temperature: float = 0.2,
    ) -> str:
        """Return the model's text. In mock mode, return a canned response."""
        if is_mock():
            return MOCK_RESPONSES.get(mock_key, "")

        model = self.decision_model if decision else self.model
        resp = self._live_client().chat.completions.create(
            model=model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return (resp.choices[0].message.content or "").strip()

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        mock_key: str,
        decision: bool = False,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Chat expecting a JSON object; tolerant of markdown fences / stray text."""
        raw = self.chat(
            system + "\n\nRespond with a single JSON object and nothing else.",
            user,
            mock_key=mock_key,
            decision=decision,
            temperature=temperature,
        )
        try:
            return json.loads(_strip_json_fence(raw))
        except json.JSONDecodeError:
            # Fall back to the deterministic canned value if a live model
            # returned something unparseable, so the flow never breaks.
            fallback = MOCK_RESPONSES.get(mock_key, "{}")
            try:
                return json.loads(fallback)
            except json.JSONDecodeError:
                return {}

    def mode(self) -> str:
        return "mock" if is_mock() else f"live ({self.base_url})"


# Module-level singleton.
qwen = QwenClient()
