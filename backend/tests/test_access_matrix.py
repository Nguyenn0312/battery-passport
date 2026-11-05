"""Audit: every Reading / Editing cell of data/access_matrix.csv against what the API does.

For each role, on a battery in that role's scope, an attribute must be returned exactly when
the matrix says Reading = Yes (or the attribute is Public), and a measurement must be accepted
exactly when the matrix says Editing = Yes.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SKIP_STARTUP_SEED", "1")
os.environ.setdefault("REFERENCE_DATE", "2026-11-05")
os.environ.setdefault("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data"))

from fastapi.testclient import TestClient  # noqa: E402

from app import access, db  # noqa: E402
from app.dictionary import FIELDS, MEASURABLE, MODULE_ATTRIBUTES  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

from falkor_graph import FalkorGraph  # noqa: E402

ACCOUNTS = {"owner": "owner@voltara.example", "client": "client1@example.com",
            "garage": "garage@martin.example", "sorting": "sorting@revolt.example"}
# a battery in each role's scope, in a state where that role may record measurements
IN_SCOPE = {"owner": "BP-0001", "client": "BP-0001", "garage": "BP-0002", "sorting": "BP-0006"}
VIEW_ATTRS = sorted({f.attr for f in FIELDS})


@pytest.fixture(scope="module")
def client():
    g = FalkorGraph(os.path.join(tempfile.mkdtemp(), "matrix.db"))
    db.set_graph(g)
    seed(g, do_reset=True)
    with TestClient(app) as c:
        yield c


def headers(c, role):
    r = c.post("/auth/login", json={"email": ACCOUNTS[role], "password": "demo1234"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def expected_read(role: str | None, attr: str) -> bool:
    if access.is_public(attr):
        return True
    if role is None:
        return False
    return role == "owner" or "R" in access.rights(role, attr)


@pytest.mark.parametrize("role", [None, "owner", "client", "garage", "sorting"])
def test_reading_matches_matrix(client, role):
    h = headers(client, role) if role else {}
    view = client.get(f"/p/{IN_SCOPE.get(role, 'BP-0001')}", headers=h).json()
    shown = {f["attr"] for s in view["sections"] for f in s["fields"]}
    if view.get("status") is not None:
        shown.add("#11")
    if view.get("modules"):
        shown.add("#75")
    wrong = {a: (a in shown, expected_read(role, a)) for a in VIEW_ATTRS + ["#75"] if (a in shown) != expected_read(role, a)}
    assert not wrong, f"{role}: attr -> (shown, matrix says) {wrong}"


@pytest.mark.parametrize("role", ["garage", "sorting"])
@pytest.mark.parametrize("attribute", sorted(MEASURABLE))
def test_editing_matches_matrix(client, role, attribute):
    h = headers(client, role)
    attr_id = MEASURABLE[attribute][0]
    item = {"attribute": attribute, "value": "report.pdf" if attribute == "accidentInfo" else 50}
    if attribute in MODULE_ATTRIBUTES:
        item["moduleIndex"] = 1
    r = client.post(f"/batteries/{IN_SCOPE[role]}/measurements", headers=h, json={"items": [item]})
    allowed = "E" in access.rights(role, attr_id)
    assert (r.status_code == 200) == allowed, f"{role} {attribute} ({attr_id}): HTTP {r.status_code}, matrix Editing={allowed}"


@pytest.mark.parametrize("role", ["owner", "client"])
def test_roles_without_measurement_rights(client, role):
    r = client.post(f"/batteries/{IN_SCOPE[role]}/measurements", headers=headers(client, role),
                    json={"items": [{"attribute": "soce", "value": 50}]})
    assert r.status_code == 403


def test_owner_static_editing_matches_matrix(client):
    from app.view import LOCKED, editable_static
    h = headers(client, "owner")
    editable = {f["attr"] for f in client.get("/p/BP-0003", headers=h).json()["editableStatic"]}
    from_matrix = {f.attr for f in FIELDS if not f.dynamic and "E" in access.rights("owner", f.attr)} - LOCKED
    assert editable == from_matrix
    assert {f.attr for f in editable_static()} == from_matrix
    ok = client.patch("/batteries/BP-0003/static", headers=h, json={"expectedCycles": "3200"})
    assert ok.status_code == 200
    assert client.patch("/batteries/BP-0003/static", headers=h, json={"batteryPassportId": "BP-9"}).status_code == 422
    assert client.patch("/batteries/BP-0003/static", headers=h, json={"soce": 99}).status_code == 422
    for role in ("garage", "sorting", "client"):
        assert client.patch("/batteries/BP-0003/static", headers=headers(client, role),
                            json={"warrantyUntil": "2040-01"}).status_code == 403


def test_new05_only_the_client_edits_it(client):
    assert {r for r, s in access.matrix()["NEW-05"]["rights"].items() if "E" in s} == {"client"}
    assert {r for r, s in access.matrix()["NEW-05"]["rights"].items() if "R" in s} == {"client", "garage", "sorting"}
