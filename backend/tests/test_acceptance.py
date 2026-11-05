"""The 10 acceptance scenarios of the system design, run end to end through the API."""
from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SKIP_STARTUP_SEED", "1")
os.environ.setdefault("REFERENCE_DATE", "2026-11-05")
os.environ.setdefault("DATA_DIR", str(Path(__file__).resolve().parents[2] / "data"))

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

from falkor_graph import FalkorGraph  # noqa: E402

PW = "demo1234"
EXPECTED = list(csv.DictReader((Path(os.environ["DATA_DIR"]) / "expected_results.csv").open(encoding="utf-8")))


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    g = FalkorGraph(os.path.join(tmp, "bp.db"))
    db.set_graph(g)
    seed(g, do_reset=True)
    with TestClient(app) as c:
        yield c


def login(c, email):
    r = c.post("/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def attrs(view):
    return {f["attr"] for s in view["sections"] for f in s["fields"]}


def field(view, key):
    for s in view["sections"]:
        for f in s["fields"]:
            if f["key"] == key:
                return f
    return None


def notes(c, h):
    return c.get("/notifications", headers=h).json()


def test_1_public_scan(client):
    v = client.get("/p/BP-0001").json()
    assert v["viewer"]["role"] == "public"
    assert v["status"] is None and v["modules"] is None
    assert "#1" in attrs(v) and "#57" not in attrs(v) and "#11" not in attrs(v)
    assert client.get("/p/BP-9999").status_code == 404


def test_2_qr_issuing(client):
    h = login(client, "owner@voltara.example")
    r = client.post("/passports/qr/batch", headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    rows = client.get("/batteries", headers=h).json()
    assert len(rows) == 20 and all(x["qrIssuedAt"] for x in rows)
    ev = client.get("/batteries/BP-0003/events", headers=h).json()
    assert [e["type"] for e in ev].count("QR_ISSUED") == 1
    png = client.get("/passports/BP-0003/qr", headers=h)
    assert png.headers["content-type"] == "image/png"
    ev = client.get("/batteries/BP-0003/events", headers=h).json()
    assert [e["type"] for e in ev].count("QR_REISSUED") == 1


def test_3_role_scope(client):
    h = login(client, "garage@martin.example")
    v = client.get("/p/BP-0001", headers=h).json()
    assert v["viewer"]["role"] == "garage" and len(v["modules"]) == 5
    assert v["modules"][2]["faulty"] is True
    other = client.get("/p/BP-0004", headers=h).json()
    assert other["viewer"]["role"] == "public" and other["modules"] is None
    assert client.get("/batteries/BP-0004/measurements", headers=h).status_code == 403


def test_4_client_view(client):
    h = login(client, "client1@example.com")
    mine = client.get("/me/batteries", headers=h).json()
    assert [b["batteryPassportId"] for b in mine] == ["BP-0001", "BP-0013", "BP-0014", "BP-0017", "BP-0019"]
    assert mine[0]["status"] == "Original" and field(mine[0], "soce") and field(mine[0], "warrantyUntil")
    assert client.get("/batteries/BP-0004/measurements", headers=h).status_code == 403
    assert client.post("/batteries/BP-0001/transfers", headers=h, json={"toOrgId": "sorting-01"}).status_code == 403
    assert client.post("/batteries/BP-0001/decision", headers=h, json={"option": "Recycle"}).status_code == 403
    r = client.post("/batteries/BP-0001/accident-reports", headers=h, json={"description": "Minor collision on parking"})
    assert r.status_code == 200
    g = login(client, "garage@martin.example")
    assert any(n["type"] == "ACCIDENT_DECLARED" for n in notes(client, g))


def test_5_measurements_append_only(client):
    g = login(client, "garage@martin.example")
    items = [{"attribute": "resistanceIncrease", "moduleIndex": i, "measuredOhms": o}
             for i, o in [(1, 0.0226), (2, 0.0235), (3, 0.0581), (4, 0.023), (5, 0.022)]]
    items.append({"attribute": "soce", "value": 83.5})
    r = client.post("/batteries/BP-0001/measurements", headers=g, json={"items": items})
    assert r.status_code == 200, r.text
    v = r.json()["battery"]
    m3 = v["modules"][2]
    assert m3["lastSource"] == "GARAGE" and {x["source"] for x in m3["history"]} == {"BMS", "GARAGE"}
    assert field(v, "soce")["value"] == 83.5 and field(v, "soce")["source"] == "GARAGE"
    hist = client.get("/batteries/BP-0001/measurements", headers=g).json()
    soce = [x for x in hist if x["attribute"] == "soce"]
    assert [x["source"] for x in soce] == ["BMS", "GARAGE"] and soce[0]["value"] == 84.0
    assert all(x.get("measuredAt") for x in soce) and soce[1]["author"] == "Karim Benali"
    # the garage may not edit #78 cycles per the access matrix
    s = login(client, "garage@martin.example")
    assert client.post("/batteries/BP-0001/measurements", headers=s,
                       json={"items": [{"attribute": "cycles", "value": 700}]}).status_code == 403


def test_6_status_change(client):
    g = login(client, "garage@martin.example")
    o = login(client, "owner@voltara.example")
    c = login(client, "client1@example.com")
    r = client.post("/batteries/BP-0001/status-requests", headers=g,
                    json={"diagnosis": "Module 3 at 161% of the manufacturer limit, battery cannot be repaired.",
                          "faultyModules": [3]})
    assert r.status_code == 200, r.text
    rid = r.json()["requestId"]
    assert r.json()["state"] == "AWAITING_CLIENT"
    assert client.post("/batteries/BP-0001/status-requests", headers=g,
                       json={"diagnosis": "duplicate request"}).status_code == 409
    # step 4 of the lifecycle (NEW-05): the client decides, there is no owner approval step
    assert any(n["type"] == "CONSENT_REQUEST" for n in notes(client, c))
    assert client.post(f"/status-requests/{rid}/approve", headers=o).status_code in (404, 405)
    assert client.post(f"/status-requests/{rid}/consent", headers=g, json={"accept": True}).status_code == 403
    assert client.post(f"/status-requests/{rid}/consent", headers=o, json={"accept": True}).status_code == 403
    c2 = login(client, "client2@example.com")
    assert client.post(f"/status-requests/{rid}/consent", headers=c2, json={"accept": True}).status_code == 403
    assert client.get("/p/BP-0001", headers=o).json()["status"] == "Original"
    r = client.post(f"/status-requests/{rid}/consent", headers=c, json={"accept": True, "comment": "OK for me"})
    assert r.status_code == 200 and r.json()["state"] == "APPROVED" and r.json()["clientConsent"] == "YES"
    assert client.post(f"/status-requests/{rid}/consent", headers=c, json={"accept": False}).status_code == 409
    assert client.get("/p/BP-0001", headers=o).json()["status"] == "Waste"
    assert any(n["type"] == "STATUS_WASTE" for n in notes(client, g))
    assert any(n["type"] == "STATUS_WASTE" for n in notes(client, o))
    ev = [e["type"] for e in client.get("/batteries/BP-0001/events", headers=o).json()]
    assert ev[-2:] == ["CLIENT_CONSENT_GIVEN", "STATUS_CHANGED"]
    assert client.get("/batteries/BP-0001/verify", headers=o).json()["valid"] is True


def test_6c_no_client_linked(client):
    """BP-0002 has no client: the garage diagnosis sets Waste directly."""
    g = login(client, "garage@martin.example")
    assert client.post("/batteries/BP-0002/measurements", headers=g,
                       json={"items": [{"attribute": "soce", "value": 70}]}).status_code == 200
    r = client.post("/batteries/BP-0002/status-requests", headers=g, json={"diagnosis": "Pack out of order."})
    assert r.json()["state"] == "APPROVED"
    assert client.get("/p/BP-0002", headers=g).json()["status"] == "Waste"


def test_6b_client_refuses(client):
    """The other branch of step 4: 'no' keeps the battery in service, the garage may ask again later."""
    g2 = login(client, "garage@rivedroite.example")
    c2 = login(client, "client2@example.com")
    o = login(client, "owner@voltara.example")
    assert client.post("/batteries/BP-0004/measurements", headers=g2,
                       json={"items": [{"attribute": "soce", "value": 94}]}).status_code == 200
    rid = client.post("/batteries/BP-0004/status-requests", headers=g2,
                      json={"diagnosis": "Possible cell imbalance, replacement advised."}).json()["requestId"]
    r = client.post(f"/status-requests/{rid}/consent", headers=c2, json={"accept": False, "comment": "I keep it"})
    assert r.json()["state"] == "DECLINED_BY_CLIENT"
    v = client.get("/p/BP-0004", headers=o).json()
    assert v["status"] == "Original" and v["stage"]["code"] == "IN_SERVICE"
    assert any(n["type"] == "CONSENT_NO" for n in notes(client, g2))
    # the client keeps the battery and comes back at the next problem
    assert client.post("/batteries/BP-0004/status-requests", headers=g2,
                       json={"diagnosis": "Second visit: module 2 failed."}).status_code == 200


def test_7_transfer_and_reception(client):
    g = login(client, "garage@martin.example")
    o = login(client, "owner@voltara.example")
    s = login(client, "sorting@revolt.example")
    s2 = login(client, "sorting@circulo.example")
    assert client.post("/batteries/BP-0001/transfers", headers=o, json={"toOrgId": "sorting-01"}).status_code == 409
    rem = client.post("/batteries/BP-0001/removal", headers=g)
    assert rem.status_code == 200 and rem.json()["dismantlingInfo"].endswith(".pdf")
    assert client.post("/batteries/BP-0001/transfers", headers=o, json={"toOrgId": "garage-02"}).status_code == 422
    tr = client.post("/batteries/BP-0001/transfers", headers=o, json={"toOrgId": "sorting-01"})
    assert tr.status_code == 200
    tid = tr.json()["transferId"]
    assert any(n["type"] == "TRANSFER" for n in notes(client, s))
    incoming = client.get("/p/BP-0001", headers=s).json()["workflow"]["clientConsent"]
    assert incoming["clientConsent"] == "YES" and incoming["clientLinked"]
    assert client.post(f"/transfers/{tid}/receive", headers=s2).status_code == 409
    r = client.post(f"/transfers/{tid}/receive", headers=s)
    assert r.status_code == 200, r.text
    assert r.json()["stage"]["code"] == "AT_CENTRE"
    assert any(n["type"] == "RECEIVED" for n in notes(client, o))
    # the garage lost the battery from its scope
    assert client.get("/p/BP-0001", headers=g).json()["viewer"]["role"] == "public"


@pytest.mark.parametrize("row", EXPECTED, ids=[r["batteryPassportId"] for r in EXPECTED])
def test_8_decision_matches_expected(client, row):
    s = login(client, "sorting@revolt.example")
    r = client.get(f"/batteries/{row['batteryPassportId']}/recommendation", headers=s).json()
    assert r["recommendation"] == row["outcome"]
    assert (r["demand"] or {}).get("demandId", "") == row["demand"]
    if row["score"]:
        assert abs(r["score"] - float(row["score"])) <= 1
        assert all("contribution" in c for c in r["contributions"])


def test_8b_sensitivity_and_criteria(client):
    s = login(client, "sorting@revolt.example")
    o = login(client, "owner@voltara.example")
    assert client.get("/batteries/BP-0011/recommendation?profile=safety-first", headers=s).json()["recommendation"] == "Recycle"
    assert client.get("/batteries/BP-0011/recommendation?exclude=MD-004", headers=s).json()["recommendation"] == "Recycle"
    cfg = client.get("/decision-criteria", headers=s).json()
    bad = {c["key"]: 10 for c in cfg["criteria"]}
    assert client.put("/decision-criteria", headers=s, json={"weights": bad}).status_code == 422
    good = {c["key"]: c["weight"] for c in cfg["criteria"]}
    assert client.put("/decision-criteria", headers=s, json={"weights": good}).status_code == 200
    # override needs a reason
    assert client.post("/batteries/BP-0012/decision", headers=s, json={"option": "Recycle"}).status_code == 422
    # Reuse is not possible for the swollen BP-0007
    assert client.post("/batteries/BP-0007/decision", headers=s, json={"option": "Reuse", "justification": "try"}).status_code == 422
    d = client.post("/batteries/BP-0012/decision", headers=s, json={"option": "Reuse"})
    assert d.status_code == 200, d.text
    body = d.json()
    assert body["accepted"] and body["demandId"] == "MD-002" and body["contributions"] and body["authorName"]
    assert client.post("/batteries/BP-0012/decision", headers=s, json={"option": "Reuse"}).status_code == 409
    assert any(n["type"] == "DECISION" for n in notes(client, o))
    assert client.get("/p/BP-0012", headers=o).json()["status"] == "Waste"


def test_8c_full_flow_bp0001_inspection_and_decision(client):
    s = login(client, "sorting@revolt.example")
    assert client.post("/batteries/BP-0001/decision", headers=s, json={"option": "Recycle", "justification": "x" * 6}).status_code == 409
    for i in range(1, 6):
        body = {"severity": "Minor" if i == 3 else "None", "defects": ["Overheating marks"] if i == 3 else [],
                "description": "Heat marks" if i == 3 else ""}
        assert client.post(f"/modules/BP-0001-M{i}/inspections", headers=s, json=body).status_code == 200
    rec = client.get("/batteries/BP-0001/recommendation", headers=s).json()
    assert rec["faultyModules"] == [3] and rec["recommendation"] == "Remanufacture"
    d = client.post("/batteries/BP-0001/decision", headers=s, json={"option": rec["recommendation"]})
    assert d.status_code == 200, d.text


def test_9_integrity(client):
    o = login(client, "owner@voltara.example")
    assert client.get("/batteries/BP-0002/verify", headers=o).json()["valid"] is True
    db.get_graph().run("MATCH (e:Event {chainId: 'BP-0002', seq: 3}) SET e.data = '{\"tampered\":true}'")
    r = client.get("/batteries/BP-0002/verify", headers=o).json()
    assert r["valid"] is False and r["firstBrokenEvent"]["seq"] == 3
    # silently editing a measurement node is detected too
    db.get_graph().run("MATCH (m:Measurement {batteryPassportId: 'BP-0003', attribute: 'soce'}) SET m.value = 99.0")
    r = client.get("/batteries/BP-0003/verify", headers=o).json()
    assert r["valid"] is False and "Measurement" in r["firstBrokenEvent"]["problem"]
    # and editing the status outside the API
    db.get_graph().run("MATCH (b:BatteryInstance {batteryPassportId: 'BP-0004'}) SET b.status = 'Waste'")
    r = client.get("/batteries/BP-0004/verify", headers=o).json()
    assert r["valid"] is False and "status" in r["firstBrokenEvent"]["problem"]


def test_10_missing_voluntary_data(client):
    s = login(client, "sorting@revolt.example")
    db.get_graph().run("""MATCH (m:Measurement {batteryPassportId: 'BP-0010'})
                          WHERE m.attribute IN ['remainingCapacity', 'remainingPower', 'deepDischargeEvents', 'overchargeEvents']
                          DETACH DELETE m""")
    db.get_graph().run("""MATCH (:BatteryInstance {batteryPassportId: 'BP-0010'})-[:HAS_DYNAMIC_DURABILITY]->(d)
                          REMOVE d.deepDischargeEvents, d.overchargeEvents""")
    r = client.get("/batteries/BP-0010/recommendation", headers=s).json()
    dropped = [c["key"] for c in r["contributions"] if c["dropped"]]
    assert dropped == ["negativeEvents"] and r["recommendation"] == "Repurpose"
    assert abs(sum(c["effectiveWeight"] for c in r["contributions"]) - 100) < 0.1


def test_11_demo_batteries_in_service(client):
    """BP-0013 to BP-0020: In service at a garage, owned by client1 (garage-01) or client2 (garage-02)."""
    o = login(client, "owner@voltara.example")
    rows = {r["batteryPassportId"]: r for r in client.get("/batteries", headers=o).json()}
    demo = [f"BP-{i:04d}" for i in range(13, 21)]
    assert all(rows[b]["status"] == "Original" and rows[b]["stage"] == "IN_SERVICE" for b in demo)
    assert {rows[b]["locationType"] for b in demo} == {"GARAGE"}
    c2 = login(client, "client2@example.com")
    assert [b["batteryPassportId"] for b in client.get("/me/batteries", headers=c2).json()] == [
        "BP-0004", "BP-0015", "BP-0016", "BP-0018", "BP-0020"]
    assert client.post("/auth/login", json={"email": "client7@example.com", "password": "demo1234"}).status_code == 401
    for b in demo:
        assert client.get(f"/batteries/{b}/verify", headers=o).json()["valid"] is True
