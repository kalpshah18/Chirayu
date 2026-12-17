"""FastAPI app for the finale dashboard (PLAN §5 Workstream E, B4).

- GET  /api/artifacts/{name}      any JSON artifact under artifacts/ (e.g. book.json, tamper/summary.json)
- POST /api/price                 {archetype, term, m_bar, cap?} -> live pricing (risk/pricing.py), falling
                                  back to the precomputed grid in pricer.json
- GET  /api/replay/info           the replay window and the lease it is mapped to
- GET  /api/replay/stream?speed=60  Server-Sent Events, one 1-minute row per tick
- POST /api/replay/inject         {kind, severity}: attack from the next tick
- POST /api/replay/reset          clears the attack, the alarm and the lease flag
- GET  /api/replay/status         alarm and flagged leases (the Book screen polls it)
- /                               the built dashboard (web/dist), offline: no CDN anything

Run: ``python -m uvicorn api.main:app --port 8000`` (``make demo`` does this).
"""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from tools.artifacts import ARTIFACTS, ROOT

from .replay import ReplayEngine, ReplayHub

DIST = ROOT / "web" / "dist"

app = FastAPI(title="Chirayu finale API")
_hub: ReplayHub | None = None


def hub() -> ReplayHub:
    global _hub
    if _hub is None:
        _hub = ReplayHub(ReplayEngine())
    return _hub


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "dist": DIST.exists()}


@app.get("/api/artifacts/{name:path}")
def artifact(name: str) -> JSONResponse:
    path = (ARTIFACTS / name).resolve()
    if not str(path).startswith(str(ARTIFACTS.resolve())) or path.suffix != ".json" or not path.exists():
        raise HTTPException(404, f"no artifact {name}")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


class PriceRequest(BaseModel):
    archetype: str
    term: int = 36
    m_bar: float = 0.40
    cap: float = 1.0


@app.post("/api/price")
def price(req: PriceRequest) -> dict:
    grid = json.loads((ARTIFACTS / "pricer.json").read_text(encoding="utf-8"))
    try:
        from risk.book import load_archetypes
        from risk.pricer_artifact import book_weights, price_at

        arch = load_archetypes()
        if req.cap == 1.0:
            gsu_h = {a: d["mean"] for a, d in arch.items()}
        else:
            levels = json.loads((ARTIFACTS / "powercap.json").read_text(encoding="utf-8"))["levels"]
            gsu_h = levels[f"{req.cap:g}"]["gsu_h"]
        pb = price_at(gsu_h, book_weights(list(arch)), req.term, req.m_bar)
        return {"source": "live", **pb["per_archetype"][req.archetype], "flat": pb["flat"]}
    except Exception as exc:  # noqa: BLE001 - the dashboard must never wait: fall back to the grid
        rows = [g for g in grid["grid"] if g["archetype"] == req.archetype and g["term"] == req.term]
        if not rows:
            raise HTTPException(404, f"no price for {req.archetype}") from exc
        best = min(rows, key=lambda g: (abs(g["m_bar"] - req.m_bar), abs(g["cap"] - req.cap)))
        return {"source": "grid", **best}


@app.get("/api/replay/info")
def replay_info() -> dict:
    return hub().engine.info()


@app.get("/api/replay/status")
def replay_status() -> dict:
    return hub().engine.status()


class InjectRequest(BaseModel):
    kind: str = "underreport_load"
    severity: float = 0.8


@app.post("/api/replay/inject")
def replay_inject(req: InjectRequest) -> dict:
    try:
        return hub().engine.inject(req.kind, req.severity)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/replay/reset")
def replay_reset() -> dict:
    return hub().engine.reset()


@app.get("/api/replay/stream")
async def replay_stream(request: Request, speed: float = 60.0):
    h = hub()
    q = h.subscribe(speed)

    async def events():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=5.0)
                except TimeoutError:
                    continue
                yield {"event": "tick", "data": json.dumps(msg)}
        finally:
            h.unsubscribe(q)

    return EventSourceResponse(events())


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(404, f"no API route /{full_path}")
        candidate = (DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
