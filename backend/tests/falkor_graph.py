"""Test double for app.db.Graph backed by an embedded FalkorDB (OpenCypher) engine.

Lets the API and the acceptance scenarios run without a Neo4j server (CI, sandbox).
The production code only uses Cypher that both engines understand. FalkorDB has no
multi-statement transactions, so a failing write is not rolled back here; the API
validates everything before writing, so the tests do not depend on rollback.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Callable


def _plain(v: Any) -> Any:
    if isinstance(v, (dict, OrderedDict)):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if hasattr(v, "properties") and not isinstance(v, (str, bytes)):
        return dict(v.properties)
    return v


class FalkorTx:
    def __init__(self, g):
        self.g = g

    def run(self, query: str, **params) -> list[dict[str, Any]]:
        res = self.g.query(query, params)
        names = [h[1] for h in (res.header or [])]
        return [{n: _plain(v) for n, v in zip(names, row)} for row in res.result_set]


class FalkorGraph:
    def __init__(self, path: str, name: str = "bp"):
        from redislite.falkordb_client import FalkorDB
        self.db = FalkorDB(path)
        self.g = self.db.select_graph(name)

    def wait_until_ready(self, timeout: float = 0) -> None:
        return None

    def read(self, query: str, **params):
        return FalkorTx(self.g).run(query, **params)

    def write(self, fn: Callable):
        return fn(FalkorTx(self.g))

    def run(self, query: str, **params):
        return FalkorTx(self.g).run(query, **params)

    def close(self):
        pass
