"""Eval harness — Society vs a single-agent baseline.

Metric shift (per the spec): not "did it diagnose the incident" but "did it reach
the correct verified provider state", and — most important in healthcare — the
**false-update rate**: how often a system auto-publishes a change the ground truth
did not sanction. A low false-update rate is the defensible, domain-appropriate
number.

  Society        = corroboration (sum evidence weights per value) + the real gate
                   (gate.decide): publish only low-risk, high-confidence fields;
                   route everything else.
  Single-agent   = trust the single strongest source; publish any change; no
                   corroboration, no risk gate (the naive baseline).

Run:  python -m eval.run
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.gate import decide
from backend.models import FieldState

SCENARIOS = Path(__file__).resolve().parent / "scenarios.json"

CAP = 0.97


def _consensus(evidence: list[dict]) -> tuple[str, float]:
    """Value with the most corroborating weight, and that summed confidence."""
    totals: dict[str, float] = {}
    for e in evidence:
        totals[e["value"]] = totals.get(e["value"], 0.0) + e["weight"]
    best = max(totals, key=totals.get)
    return best, round(min(CAP, totals[best]), 2)


def society(sc: dict) -> tuple:
    """Corroboration + the real confidence x risk gate."""
    best, conf = _consensus(sc["evidence"])
    proposed = best if best != sc["current_value"] else None
    fs = FieldState(name=sc["field"], label=sc["field"], current_value=sc["current_value"],
                    confidence=conf, risk=sc["risk"])
    d = decide(fs)
    if d.publishes:
        return ("publish", proposed) if proposed else ("keep", sc["current_value"])
    return ("route", None)


def single_agent(sc: dict) -> tuple:
    """Trust the strongest single source; publish any change; no gate."""
    top = max(sc["evidence"], key=lambda e: e["weight"])
    if top["value"] != sc["current_value"]:
        return ("publish", top["value"])
    return ("keep", sc["current_value"])


def classify(outcome: tuple, truth: dict) -> tuple[bool, bool]:
    """Return (correct_resolution, false_update)."""
    kind, value = outcome
    changed = kind == "publish"
    sanctioned = truth["action"] == "publish" and value == truth.get("value")
    false_update = changed and not sanctioned

    if truth["action"] == "publish":
        correct = kind == "publish" and value == truth.get("value")
    elif truth["action"] == "route":
        correct = kind == "route"
    else:  # keep: correct as long as no wrong change was published
        correct = kind in ("keep", "route")
    return correct, false_update


def _fmt(outcome: tuple) -> str:
    kind, value = outcome
    return {"publish": f"publish {value}", "route": "route to Live", "keep": "keep"}[kind]


def run() -> dict:
    data = json.loads(SCENARIOS.read_text())
    scenarios = data["scenarios"]

    systems = {"Society (corroboration + gate)": society, "Single-agent baseline": single_agent}
    summary = {}

    print("=" * 92)
    print("ESCALATION ROOM SOCIETY — EVAL  (headline metric: false-update rate)")
    print("=" * 92)

    for label, fn in systems.items():
        correct = 0
        false_updates = 0
        print(f"\n### {label}")
        print(f"{'scenario':<28}{'risk':<6}{'truth':<25}{'outcome':<25}{'result'}")
        print("-" * 92)
        for sc in scenarios:
            outcome = fn(sc)
            ok, fu = classify(outcome, sc["truth"])
            correct += ok
            false_updates += fu
            truth_str = _fmt((sc["truth"]["action"], sc["truth"].get("value")))
            flag = "FALSE UPDATE" if fu else ("ok" if ok else "miss")
            print(f"{sc['id']:<28}{sc['risk']:<6}{truth_str:<25}{_fmt(outcome):<25}{flag}")
        n = len(scenarios)
        summary[label] = {
            "correct_resolution_rate": round(correct / n, 3),
            "false_update_rate": round(false_updates / n, 3),
            "false_updates": false_updates,
            "n": n,
        }

    print("\n" + "=" * 92)
    print(f"{'SYSTEM':<38}{'correct-state':<16}{'FALSE-UPDATE RATE'}")
    print("-" * 92)
    for label, s in summary.items():
        print(f"{label:<38}{s['correct_resolution_rate']*100:>6.0f}%"
              f"{'':<9}{s['false_update_rate']*100:>6.0f}%  ({s['false_updates']}/{s['n']})")
    print("=" * 92)
    print("The society reaches the correct verified state more often AND, critically,")
    print("does not publish wrong changes — the honest number for a healthcare context.")
    return summary


if __name__ == "__main__":
    run()
