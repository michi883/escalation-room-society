"""FastAPI app: serves the single-page frontend and streams investigations as
Server-Sent Events. The provider page animates its transformation by consuming
the same event stream the MCP server exposes.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .agents.phone_verification_agent import twilio_enabled
from .events import to_sse
from .knowledge.seed import DEMO_COMPLAINT, DEMO_PROVIDER_ID
from .knowledge.store import store
from .orchestrator import investigate
from .qwen_client import is_mock, qwen

_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = _ROOT / "frontend"

app = FastAPI(title="Escalation Room Society")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.middleware("http")
async def force_inline_browser_rendering(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Disposition"] = "inline"
    return response


@app.get("/")
async def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/api/mode")
async def mode():
    return {
        "mock": is_mock(),
        "mode": qwen.mode(),
        "twilio": twilio_enabled(),  # a real verification call will be placed
        "demo_provider": DEMO_PROVIDER_ID,
    }


@app.get("/api/providers")
async def providers():
    return {"stats": store.directory_stats(), "providers": store.list_pages()}


@app.get("/api/provider/{provider_id}")
async def provider(provider_id: str):
    page = store.get_page(provider_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Unknown provider")
    return page.to_dict()


@app.post("/api/provider/{provider_id}/reset")
async def reset(provider_id: str):
    page = store.reset_page(provider_id)
    if page is None:
        raise HTTPException(status_code=404, detail="Unknown provider")
    return page.to_dict()


@app.get("/api/history")
async def history(q: str = ""):
    return store.recall_history(q)


@app.get("/api/provider/{provider_id}/stream")
async def stream(provider_id: str, request: Request, complaint: str = "", live: int = 1):
    complaint = complaint or DEMO_COMPLAINT

    async def gen():
        async for evt in investigate(
            provider_id, complaint, live_fetch=bool(live)
        ):
            if await request.is_disconnected():
                break
            yield to_sse(evt)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
