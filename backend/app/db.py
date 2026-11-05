"""Thin Neo4j access layer.

All queries return plain dicts (`properties(n)` or scalars), never driver objects, so
the rest of the code is independent of the driver. Writes run inside one managed
transaction: the business change and its Event are committed together or not at all.
"""
from __future__ import annotations

import time
from typing import Any, Callable, TypeVar

from neo4j import GraphDatabase

from .config import settings

T = TypeVar("T")


def clean(props: dict[str, Any]) -> dict[str, Any]:
    """Neo4j cannot store null or nested maps as properties."""
    return {k: v for k, v in props.items() if v is not None}


class Tx:
    def __init__(self, tx):
        self._tx = tx

    def run(self, query: str, **params) -> list[dict[str, Any]]:
        return [r.data() for r in self._tx.run(query, params)]


class Graph:
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def wait_until_ready(self, timeout: float = 90) -> None:
        deadline = time.time() + timeout
        while True:
            try:
                self.driver.verify_connectivity()
                return
            except Exception:  # pragma: no cover - startup race with the container
                if time.time() > deadline:
                    raise
                time.sleep(2)

    def read(self, query: str, **params) -> list[dict[str, Any]]:
        with self.driver.session() as s:
            return s.execute_read(lambda tx: [r.data() for r in tx.run(query, params)])

    def write(self, fn: Callable[[Tx], T]) -> T:
        with self.driver.session() as s:
            return s.execute_write(lambda tx: fn(Tx(tx)))

    def run(self, query: str, **params) -> list[dict[str, Any]]:
        return self.write(lambda tx: tx.run(query, **params))

    def close(self) -> None:
        self.driver.close()


_graph: Graph | None = None


def get_graph() -> Graph:
    global _graph
    if _graph is None:
        _graph = Graph(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
    return _graph


def set_graph(graph) -> None:
    """Used by the tests to plug in another Cypher engine."""
    global _graph
    _graph = graph
