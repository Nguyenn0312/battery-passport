"""Battery Passport PoC API (layer 2). Every request passes the shared layer first."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import get_graph
from .routers import auth, decision, passports, workflow
from .security import CurrentUser, require_role

log = logging.getLogger("battery-passport")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("SKIP_STARTUP_SEED") != "1":
        from .seed import is_empty, seed
        g = get_graph()
        g.wait_until_ready()
        if is_empty(g):
            log.warning("Empty database: seeding the sample dataset")
            print(seed(g), flush=True)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Battery Passport PoC",
    version="1.0.0",
    description="Mandatory flow (QR, diagnosis, Original to Waste, transfer, reception) and Challenge 3 "
                "(module inspection and weighted Reuse / Remanufacture / Repurpose / Recycle decision).",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, passports.router, workflow.router, decision.router):
    app.include_router(r)


@app.get("/health")
def health():
    try:
        get_graph().read("RETURN 1 AS ok")
        return {"status": "ok", "neo4j": "up"}
    except Exception as exc:  # pragma: no cover
        raise HTTPException(503, f"Neo4j unavailable: {exc}")


@app.post("/admin/reset", tags=["admin"])
def reset_demo(user: CurrentUser = Depends(require_role("owner"))):
    """Reload the sample dataset from scratch (demo rehearsal). Disabled unless ALLOW_RESET=true."""
    if os.getenv("ALLOW_RESET", "false").lower() != "true":
        raise HTTPException(403, "Reset disabled (set ALLOW_RESET=true)")
    from .seed import seed
    return seed(get_graph(), do_reset=True)
