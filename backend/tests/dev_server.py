"""Run the API on an embedded FalkorDB, without Docker or Neo4j (UI development / sandbox).

    python tests/dev_server.py          -> http://localhost:8000
Production and the demo use Neo4j through docker compose.
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["SKIP_STARTUP_SEED"] = "1"
os.environ.setdefault("DATA_DIR", str(HERE.parents[1] / "data"))
os.environ.setdefault("ALLOW_RESET", "true")

import uvicorn  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402
from falkor_graph import FalkorGraph  # noqa: E402

if __name__ == "__main__":
    g = FalkorGraph(os.path.join(tempfile.mkdtemp(), "dev.db"))
    db.set_graph(g)
    print(seed(g, do_reset=True))
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
