#!/usr/bin/env bash
# Launch the Escalation Room Society demo (the OpenPanels web app).
#
# Reads everything it needs from .env (no arguments):
#   MOCK_MODE / QWEN_API_KEY -> reported: deterministic mock or live Qwen?
#   ENABLE_TWILIO + TWILIO_* -> reported: will the verification call REALLY dial?
#
# The backend loads .env itself (dotenv in qwen_client); this script only
# reports what will happen, then starts the server.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/uvicorn ]; then
  echo "No .venv found — bootstrap first (see README):" >&2
  echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

# Last assignment in .env wins; values are taken verbatim after the first '='.
env_get() { grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- ; }

# Mode resolution mirrors backend/qwen_client.is_mock():
# explicit MOCK_MODE wins; otherwise mock iff no Qwen key.
mock="$(env_get MOCK_MODE || true)"
key="$(env_get QWEN_API_KEY || true)"
[ -n "$key" ] || key="$(env_get DASHSCOPE_API_KEY || true)"
case "$(printf %s "$mock" | tr '[:upper:]' '[:lower:]')" in
  1|true|yes|on) mode=MOCK ;;
  "")            if [ -z "$key" ]; then mode=MOCK; else mode=LIVE; fi ;;
  *)             mode=LIVE ;;
esac

if [ "$mode" = MOCK ]; then
  echo "🎬 Qwen MOCK — deterministic outputs, zero API credits (the reliable path for recording)."
else
  echo "🧠 Qwen LIVE — real reasoning via Alibaba Cloud Model Studio."
fi

missing=()
for var in TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN TWILIO_FROM_NUMBER TWILIO_TO_NUMBER; do
  [ -z "$(env_get "$var" || true)" ] && missing+=("$var")
done

if [ "$(env_get ENABLE_TWILIO || true)" = "1" ] && [ ${#missing[@]} -eq 0 ]; then
  echo "📞 Twilio ARMED — the verification call will really dial $(env_get TWILIO_TO_NUMBER)"
  echo "   (yes, even in Qwen mock mode). Keep that phone nearby and answer as the receptionist."
elif [ "$(env_get ENABLE_TWILIO || true)" = "1" ]; then
  echo "⚠️  ENABLE_TWILIO=1 but ${missing[*]} not set — the call will be SIMULATED."
else
  echo "📴 Twilio not armed — the verification call will be SIMULATED (same states, no network)."
fi

port="${PORT:-8000}"
echo "▶  uvicorn backend.api:app --port $port   →   open http://localhost:$port"
exec .venv/bin/uvicorn backend.api:app --port "$port"
