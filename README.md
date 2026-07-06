# Escalation Room Society

**The AI maintenance layer for OpenPanels — "AI-maintained verified provider
openings for Medicaid families."**

A family's escalation about a provider — *"I called this number and it was
disconnected."* — becomes the input to a **society of specialized agents** that
investigate the claim against **real evidence sources**, reconcile conflicting
evidence, and improve the provider's OpenPanels page in real time. Every resolved
escalation permanently improves OpenPanels, so future families benefit.

> Society improves knowledge autonomously; **Escalation Room Live** (its sibling
> repo, `escalation-room-live`) coordinates people when the society cannot
> confidently resolve a case. This repo is the Society (Qwen Cloud hackathon,
> Track 3 "Agent Society").

Powered by **Qwen on Alibaba Cloud Model Studio**.

---

## Features

- **The OpenPanels directory.** A live-feeling maintained directory: summary
  stats ("266 providers · 18 verified today · 4 under review"), quick filter
  chips, and provider cards in four trust states (🟢 verified today · 🟡
  verification in progress · 🟠 human review · ⚪ never verified), each showing
  confidence and last-verified date. When an investigation completes, the
  directory itself visibly improves.
- **One-click escalation intake.** Pick a provider, choose a reported issue
  (default: *"I called this number and it was disconnected."*), press
  **Report this problem** — the society starts investigating immediately.
- **A society of seven specialized agents.** Each agent produces an
  **artifact**, not an opinion: real Psychology Today profile fetches, real
  NPPES NPI Registry lookups, prior verification history, a drafted
  verification task, an optional real outbound phone call, per-field evidence
  reconciliation, and a final publish/route decision (see the agent table
  below).
- **A guided 6-milestone investigation journey.** Granular backend events are
  grouped into six viewer-facing milestones streamed over **Server-Sent
  Events**: a compact rail advances, a shared detail panel shows only the
  active milestone, evidence lands one source at a time with the confidence
  score climbing in sync (0.41 → 0.63 → 0.78 → 0.91 → 0.95), and changed
  fields flash as the provider page transforms.
- **Evidence provenance.** Click **"Why do I trust this?"** on any evidence
  item to reveal which agent found it and where it came from.
- **Real-world phone verification.** The Phone Verification Agent places one
  scripted outbound call — simulated by default with identical UI states, one
  real Twilio call when explicitly armed — verifying the one thing no passive
  source can: whether there is an opening *today*.
- **The confidence × risk gate.** Every proposed change carries a confidence
  (from corroborating evidence) and a risk (impact if wrong). Low-risk,
  high-confidence changes auto-publish; high-impact or uncertain fields (like
  Medicaid acceptance) route to a human via Escalation Room Live. The gate is
  pure, unit-tested code.
- **A compounding knowledge artifact.** The shared artifact is the provider
  page — dataset row plus evolving verification state (status, confidence,
  evidence, history, tasks) persisted across investigations, so every resolved
  escalation permanently improves the directory.
- **An MCP server for the human handoff.** Society exposes its investigations,
  provider pages, and review queue as MCP tools (official `mcp` SDK /
  FastMCP); Escalation Room Live consumes them to present decision cards in
  Slack and write human decisions back.
- **Mock-first design.** `MOCK_MODE=1` runs the entire experience
  deterministically with zero API credits — same events, same animation — and
  the UI badge always shows whether you're in MOCK or LIVE mode.
- **An eval harness.** `eval/run.py` measures the domain-critical
  **false-update rate** against a single-agent baseline across
  conflicting-evidence and must-not-change scenarios.

## The demo (the spine)

One validated provider (Crystal Bent-Taylor, NYC), one concrete complaint. Watch the
provider page grow more trustworthy **as evidence arrives**:

```
escalation → investigation → phone corrected → confidence 0.41 → 0.63 → 0.78 → 0.91
           → the society CALLS the office: teen openings confirmed → confidence 0.95
           → verification history written → status flips "Verification in progress"
           → "Verified today"  … while the high-impact Medicaid field routes to Live.
```

That single arc demonstrates **autonomy**, the **confidence × risk gate**, and the
**Society → Live handoff**.

## Quickstart

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt

# Mock mode — deterministic, zero API credits, the reliable path for recording:
MOCK_MODE=1 .venv/bin/uvicorn backend.api:app --port 8000
# open http://localhost:8000
```

The app opens on the **OpenPanels directory** — a live-feeling maintained list with
summary stats ("266 providers · 18 verified today · 4 under review"), quick filter
chips, and provider cards in different trust states (🟢 verified today · 🟡
verification in progress · 🟠 human review · ⚪ never verified) with confidence and
last-verified. Pick a provider → choose a reported issue (defaults to *"I called this
number and it was disconnected."*) → **Report this problem**.

The compact 6-step rail advances while a **shared detail panel** shows only the
currently active milestone (a guided investigation, not a scrolling log). Evidence
arrives one source at a time with the confidence score climbing in sync, changed
fields flash, and the provider page transforms as the hero. Click **"Why do I trust
this?"** on any evidence item to reveal which agent found it. When the investigation
completes it briefly returns to the directory, where the provider now shows its
improved trust state (and "verified today" ticks up) — the directory itself got
better.

### Live mode (real Qwen + real fetches)

Put your Alibaba Cloud Model Studio (DashScope) key in `.env` (see `.env.example`):

```bash
QWEN_API_KEY=sk-...
```

Then run without forcing mock:

```bash
.venv/bin/uvicorn backend.api:app --port 8000        # live: real Qwen, real NPI + PT
.venv/bin/python -m backend.smoke_qwen               # proof: a live Qwen call
.venv/bin/python -m backend.agents.directory_agent   # proof: a live NPI Registry lookup
```

The mode badge in the top bar shows whether you're in **MOCK** or **LIVE**.

### Optional: one real verification call (Twilio)

The Phone Verification Agent's call is **simulated by default** — same UI states,
same evidence, zero network. To place one real call for the recording, set in `.env`:

```bash
ENABLE_TWILIO=1
TWILIO_ACCOUNT_SID=ACxxxxxxxx
TWILIO_AUTH_TOKEN=...
TWILIO_FROM_NUMBER=+1...    # your Twilio (trial) number
TWILIO_TO_NUMBER=+1...      # a number YOU control and answer on camera
```

Safety properties: the agent **only ever dials `TWILIO_TO_NUMBER`** — a number the
demo operator controls and answers as the receptionist — never a provider's real
office; all four values are required or it stays simulated; and any call failure
falls back to the simulated outcome so the demo never breaks. The call asks two
scripted questions — is the provider accepting new teen patients right now, and
does the practice take Medicaid — with pauses for the receptionist to answer
aloud. It verifies the one thing no passive source can: whether there is an
opening *today*. **No phone numbers are ever spoken on the call**, so the audio
is safe to publish. Answers are not machine-transcribed; the recorded outcome is
the scripted demo result (teens confirmed, Medicaid uncertain — so Medicaid
still routes to Live). Twilio trial note: trial calls start with Twilio's
"press any key to execute" preamble — answer, press a key, then the script plays.

#### How the call is implemented

Everything lives in `backend/agents/phone_verification_agent.py` (~180 lines,
no Twilio SDK — the existing `httpx` dependency talks straight to Twilio's REST
API):

1. **Placing the call.** One `POST` to Twilio's
   [Calls resource](https://www.twilio.com/docs/voice/api/call-resource)
   (`/2010-04-01/Accounts/{sid}/Calls.json`, HTTP basic auth with the account
   SID + auth token). The entire call script is passed **inline as TwiML** in
   the `Twiml` parameter, so the backend needs **no publicly reachable webhook**
   — it works from localhost.
2. **TTS.** Twilio's built-in text-to-speech speaks the script via the TwiML
   `<Say>` verb; `<Pause length="6"/>` after each question gives the
   receptionist time to answer aloud. No external TTS service is involved.
3. **STT: none, by design.** The receptionist's answers are heard on camera but
   never machine-transcribed. Transcription would require
   `<Gather input="speech">` plus a public webhook URL for Twilio's callbacks
   (e.g. an ngrok tunnel) — real complexity for no demo value, since the
   receptionist is the demo operator following a script. The *interpreted*
   outcome (teens confirmed, Medicaid uncertain) is therefore seeded, exactly
   like the History Agent; the real-world action on camera is the call itself.
4. **Call progress → UI states.** After creating the call, the agent polls the
   call resource every 2 s (up to ~3 min) and maps Twilio's lifecycle onto the
   three viewer-facing states streamed over SSE as `call_state_changed` events:
   `queued / initiated / ringing` → **dialing**, `in-progress` → **connected**,
   `completed` → **complete**, and `busy / failed / no-answer / canceled /
   timeout` → **failed** (which falls back to the simulated outcome so a take
   is never ruined).
5. **Mock-first.** Without `ENABLE_TWILIO=1` + full config the agent yields the
   same three states and the same evidence artifact with zero network — the
   flow is byte-identical to the real call minus the phone ringing.
6. **Artifacts.** On completion the orchestrator adds the "Direct phone
   verification" evidence to `accepting_new_patients` (0.85 → 0.97), steps
   overall confidence 0.91 → 0.95, and writes an "Office confirmed by phone"
   verification-history entry — while Medicaid stays routed to Escalation Room
   Live because the call answer was uncertain.

A regression test (`tests/test_phone_verification.py`) enforces that the TwiML
script and the call's evidence artifacts never contain a phone number, keeping
the recording publishable.

## The 6-milestone journey

The UI is a simple escalation journey, not backend plumbing. Granular events are
grouped into six milestones; each expands for detail:

| # | Milestone | What it shows |
|---|-----------|---------------|
| 1 | **Complaint received** | the family's complaint; page enters "Verification in progress" |
| 2 | **Evidence found** | Psychology Today (corrected phone), NPI Registry (identity confirmed), prior verification, then a **direct verification call** (dialing → connected → complete) |
| 3 | **Confidence updated** | trust score climbs 0.41 → 0.63 → 0.78 → 0.91 → 0.95 as evidence lands |
| 4 | **Provider page updated** | stale phone struck through, corrected phone published, history written, "Verified today" |
| 5 | **Needs human review** | Medicaid (high-impact) routes to Escalation Room Live instead of auto-publishing |
| 6 | **Complete** | "This provider page is now more trustworthy for every future family." |

## The confidence × risk gate (`backend/gate.py`)

Each proposed change carries a **confidence** (from corroborating evidence) and a
**risk** (impact if wrong):

- **Auto-publish** only when `risk == low` **and** `confidence ≥ 0.80` (e.g. contact-info fixes).
- **Route to Live** otherwise — especially high-impact fields like Medicaid
  acceptance, where wrongly removing a provider denies a family a real option.

This gate *is* the Society/Live boundary made concrete.

## The society (agents)

Each agent produces an **artifact**, not an opinion, and writes to the shared
provider page.

| Agent | Role | Source |
|-------|------|--------|
| **Profile Agent** | fetch Psychology Today profile; extract phone / accepting-new / insurance | **real fetch** (snapshot fallback) |
| **Directory Agent** | NPPES NPI Registry lookup; confirm identity, license, active status | **real lookup** |
| **History Agent** | read prior verification records | seeded knowledge base |
| **Communication Agent** | the active step — drafts a verification task / human-review handoff (never contacts a real office) | emits a task |
| **Phone Verification Agent** | the real-world action — one scripted outbound call verifying what no directory can: real-time teen availability (plus Medicaid) | **real Twilio call** to an operator-controlled number (simulated by default) |
| **Evidence Agent** | reconcile corroborating/conflicting evidence into per-field confidence | Qwen reasoning |
| **Publishing Agent** | apply the gate — **publish** a safe update to OpenPanels *or* **route** a risky field to Live | Qwen (decision model) |

## Architecture

```mermaid
flowchart TB
    FAMILY["Family escalation<br/>'I called this number and it was disconnected.'"]
    FRONTEND["frontend/ — the OpenPanels page<br/>directory · journey rail · provider page"]
    FAMILY --> FRONTEND

    subgraph BACKEND["Society backend (FastAPI)"]
        API["api.py<br/>serves the page + SSE event stream"]
        ORCH["orchestrator.py<br/>runs the society, emits milestone events"]
        API --> ORCH

        subgraph AGENTS["The agent society"]
            PROFILE["Profile Agent"]
            DIRECTORY["Directory Agent"]
            HISTORY["History Agent"]
            COMM["Communication Agent"]
            PHONE["Phone Verification Agent"]
        end

        EVIDENCE["Evidence Agent<br/>reconcile → per-field confidence"]
        PUBLISHING["Publishing Agent"]
        GATE{"gate.py<br/>confidence × risk"}
        STORE[("knowledge/store.py<br/>provider pages → data/state.json")]
        QUEUE["reviews.py<br/>human-review queue"]
        MCP["mcp_server.py<br/>FastMCP · localhost:8765/mcp"]

        ORCH --> AGENTS
        AGENTS --> EVIDENCE
        EVIDENCE --> PUBLISHING
        PUBLISHING --> GATE
        GATE -->|"low risk and confidence ≥ 0.80:<br/>auto-publish"| STORE
        GATE -->|"high impact or uncertain:<br/>route to a human"| QUEUE
        QUEUE <--> MCP
        STORE <--> MCP
    end

    FRONTEND <-->|"SSE"| API
    PROFILE -.->|"real fetch"| PT["Psychology Today<br/>(snapshot fallback)"]
    DIRECTORY -.->|"real lookup"| NPI["NPPES NPI Registry"]
    PHONE -.->|"ENABLE_TWILIO=1<br/>operator's number only"| TWILIO["Twilio"]
    EVIDENCE -.-> QWEN["Qwen — Alibaba Cloud<br/>Model Studio"]
    PUBLISHING -.-> QWEN
    MCP <-->|"MCP tools: list_pending_reviews · get_review<br/>resolve_review · add_review_evidence"| LIVE["Escalation Room Live<br/>(sibling repo → Slack)"]
```

```
backend/
  models.py         ProviderPage / Evidence / FieldState / HistoryEntry / Task
  knowledge/        store.py (seed from TSV + persist state), seed.py (prior records)
  qwen_client.py    OpenAI-compatible Qwen client + MOCK_MODE  ← proves Alibaba/Qwen usage
  agents/           the seven agents above
  gate.py           confidence × risk decision (pure, unit-tested)
  events.py         milestone-tagged event types
  orchestrator.py   runs the society, emits the event stream (single source of truth)
  api.py            FastAPI: serves the page + SSE stream
  mcp_server.py     FastMCP: investigations, provider pages, and the Live review queue
  reviews.py        the Live-facing review workflow (list / get / resolve pending reviews)
frontend/           single-page provider page + journey rail (SSE-driven, animated)
eval/               scenarios.json + run.py (false-update rate vs single-agent baseline)
tests/              pytest for the gate, reconciliation, and the full flow
data/               providers_subset.tsv (public subset), snapshots/, state.json (runtime)
```

The shared artifact is the **provider page**: a dataset row plus evolving verification
state (status, confidence, evidence[], history[], tasks[]) that persists to
`data/state.json` — a compounding artifact.

## MCP

Society exposes an MCP server (official `mcp` SDK / FastMCP); Escalation Room Live
connects as an MCP client. When the gate routes a field to Live, the handoff becomes
an open review task that Live pulls, presents to a human, and resolves — the whole
Society ↔ Live boundary rides these tools.

```bash
.venv/bin/python -m backend.mcp_server            # stdio transport
.venv/bin/python -m backend.mcp_server --http     # streamable HTTP for Live
                                                  # http://localhost:8765/mcp (SOCIETY_MCP_PORT)
```

Tools: `investigate_escalation(provider_id, complaint)`,
`get_provider_page(provider_id)`, `recall_history(query)`, and the Live handoff —
`list_pending_reviews()`, `get_review(task_id)`,
`resolve_review(task_id, decision, note, actor)` where a decision is `approve`,
`reject`, or `needs_evidence`, plus
`add_review_evidence(task_id, source, summary, ...)` for evidence Live gathers
at a reviewer's request (e.g. its verification call). Approving publishes the
field and writes "confirmed by human via Live" verification history.

## Eval (Track-3 evidence)

The domain-critical metric is the **false-update rate**: how often a system
auto-publishes a change the ground truth did not sanction. Includes
conflicting-evidence and control (must-not-change) scenarios.

```bash
.venv/bin/python -m eval.run
```

```
SYSTEM                                correct-state   FALSE-UPDATE RATE
Society (corroboration + gate)           100%              0%  (0/6)
Single-agent baseline                     50%             33%  (2/6)
```

The society reaches the correct verified state more often **and** does not publish
wrong changes — the honest, defensible number for a healthcare context.

## Tests

```bash
MOCK_MODE=1 .venv/bin/python -m pytest -q
```

## Real vs stubbed (demo scope)

- **Real (on camera):** Directory Agent NPI Registry lookup (no key, rock-solid);
  Profile Agent Psychology Today fetch (best-effort, cached snapshot fallback if
  Cloudflare blocks); one real Phone Verification Agent call over Twilio to an
  operator-controlled number. Live Qwen reasoning via Alibaba Cloud.
- **Stubbed / seeded:** History Agent (knowledge base); Communication Agent (emits a
  task, no real send); the verification call's *interpreted answers* are scripted
  (teens confirmed, Medicaid uncertain) — the call itself is real.
- The demo runs on one validated provider; the rest of the dataset is the "scale and
  compounding" story.

## Alibaba Cloud / Qwen

`backend/qwen_client.py` is the code that proves Alibaba/Qwen usage: it targets the
OpenAI-compatible endpoint of Alibaba Cloud Model Studio (DashScope),
`qwen-plus` for agents and `qwen-max` for the Publishing Agent's decision. Verify with
`python -m backend.smoke_qwen`.

## Data & constraints

- **No family or patient PII.** All escalations are synthetic; the demo's stale phone
  uses the reserved fictional `555-01xx` range.
- **The full scraped dataset is not republished.** `therapists_internal.tsv` is
  gitignored; only the small validated `data/providers_subset.tsv` ships. Respects
  Psychology Today's terms.
- The Communication Agent never autonomously contacts a real office. The Phone
  Verification Agent only ever dials the operator-controlled `TWILIO_TO_NUMBER`
  from env (never a number taken from provider data), and only when explicitly
  armed with `ENABLE_TWILIO=1`.
- Open-source under the **MIT** license (see `LICENSE`).
