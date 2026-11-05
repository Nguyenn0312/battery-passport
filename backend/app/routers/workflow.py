"""Mandatory workflow: who may move the battery to the next step, and when?"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import access
from ..db import clean, get_graph
from ..dictionary import MEASURABLE, MODULE_ATTRIBUTES, SOURCE_BY_ROLE
from ..events import append_event, now_iso, verify_chain
from ..notify import notify_org, notify_users
from ..repo import load_context, load_raw
from ..rules import enforce
from ..security import CurrentUser, current_user, require_role
from ..view import battery_view
from .passports import actor

router = APIRouter(tags=["workflow"])


def _short(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


# ---- Client: accident declaration ----------------------------------------------------
class AccidentIn(BaseModel):
    description: str = Field(min_length=3, max_length=2000)
    occurredAt: Optional[str] = None


@router.post("/batteries/{bpid}/accident-reports")
def declare_accident(bpid: str, body: AccidentIn, user: CurrentUser = Depends(require_role("client"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "declare_accident")
    report = clean({"reportId": _short("ACC"), "batteryPassportId": bpid, "description": body.description,
                    "occurredAt": body.occurredAt, "declaredAt": now_iso()})

    def work(tx):
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (u:User {userId: $u})
                  CREATE (a:AccidentReport) SET a = $p CREATE (a)-[:FOR]->(b) CREATE (a)-[:DECLARED_BY]->(u)""",
               b=bpid, u=user.userId, p=report)
        append_event(tx, "ACCIDENT_DECLARED", actor(user), {"reportId": report["reportId"]}, battery=bpid,
                     subject=("AccidentReport", report))
        if ctx.location_org_type == "GARAGE":
            notify_org(tx, ctx.location_org_id, "ACCIDENT_DECLARED", f"Accident declared on {bpid}",
                       f"The client declared an accident: {body.description}", bpid, f"/p/{bpid}")
    get_graph().write(work)
    return report


# ---- Garage / sorting centre: measurements ------------------------------------------
class MeasurementIn(BaseModel):
    attribute: str
    value: Optional[float | str] = None
    moduleIndex: Optional[int] = Field(None, ge=1, le=5)
    measuredOhms: Optional[float] = Field(None, gt=0)
    note: Optional[str] = None


class MeasurementsIn(BaseModel):
    items: list[MeasurementIn] = Field(min_length=1)


def record_measurements(tx, bpid: str, user: CurrentUser, items: list[MeasurementIn], raw: dict) -> list[dict]:
    """Append (never overwrite) measurements; used by the measurement endpoint and inspections."""
    out = []
    initial = raw.get("sp", {}).get("initialModuleResistance")
    for it in items:
        attr_id, unit = MEASURABLE[it.attribute]
        value = it.value
        if it.attribute == "resistanceIncrease" and it.measuredOhms is not None:
            if not initial:
                raise HTTPException(422, "Initial resistance (#74) unknown, send the increase in % instead")
            value = round((it.measuredOhms / initial - 1) * 100, 2)
        if value is None or value == "":
            raise HTTPException(422, f"Missing value for {it.attribute}")
        if it.attribute != "accidentInfo":
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise HTTPException(422, f"{it.attribute} must be a number")
        m = clean({"measurementId": str(uuid.uuid4()), "batteryPassportId": bpid, "attribute": it.attribute,
                   "attributeId": attr_id, "value": value, "unit": unit, "moduleIndex": it.moduleIndex,
                   "measuredOhms": it.measuredOhms, "source": SOURCE_BY_ROLE[user.role],
                   "measuredAt": now_iso(), "note": it.note, "authorId": user.userId})
        if it.moduleIndex:
            tx.run("""MATCH (:BatteryInstance {batteryPassportId: $b})-[:HAS_MODULE]->(mod:Module {index: $i})
                      CREATE (m:Measurement) SET m = $p CREATE (mod)-[:HAS_MEASUREMENT]->(m)""",
                   b=bpid, i=it.moduleIndex, p=m)
        else:
            tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b})
                      CREATE (m:Measurement) SET m = $p CREATE (b)-[:HAS_MEASUREMENT]->(m)""", b=bpid, p=m)
        tx.run("""MATCH (m:Measurement {measurementId: $id}) MATCH (u:User {userId: $u})
                  CREATE (m)-[:MEASURED_BY]->(u)""", id=m["measurementId"], u=user.userId)
        append_event(tx, "MEASUREMENT_RECORDED", actor(user),
                     {"attribute": it.attribute, "attr": attr_id, "value": value, "moduleIndex": it.moduleIndex,
                      "source": m["source"]}, battery=bpid, subject=("Measurement", m))
        out.append(m)
    return out


@router.post("/batteries/{bpid}/measurements")
def add_measurements(bpid: str, body: MeasurementsIn, user: CurrentUser = Depends(require_role("garage", "sorting"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "record_measurement")
    for it in body.items:
        if it.attribute not in MEASURABLE:
            raise HTTPException(422, f"Unknown attribute '{it.attribute}'. Allowed: {sorted(MEASURABLE)}")
        if (it.attribute in MODULE_ATTRIBUTES) != (it.moduleIndex is not None):
            raise HTTPException(422, f"'{it.attribute}' {'needs' if it.attribute in MODULE_ATTRIBUTES else 'takes no'} moduleIndex")
        if not access.can_edit(user.role, MEASURABLE[it.attribute][0]):
            raise HTTPException(403, f"The access matrix does not let '{user.role}' edit {MEASURABLE[it.attribute][0]}")
    raw = load_raw(bpid)
    created = get_graph().write(lambda tx: record_measurements(tx, bpid, user, body.items, raw))
    return {"created": created, "battery": battery_view(bpid, user)}


# ---- Garage: request Original -> Waste ---------------------------------------------
class StatusRequestIn(BaseModel):
    diagnosis: str = Field(min_length=5, max_length=4000)
    faultyModules: list[int] = Field(default_factory=list)


@router.post("/batteries/{bpid}/status-requests")
def request_waste(bpid: str, body: StatusRequestIn, user: CurrentUser = Depends(require_role("garage"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "request_waste")
    raw = load_raw(bpid)
    warranty = raw["dd"].get("warranty")
    covered = bool(warranty) and str(warranty) >= date.today().isoformat()[:7]
    # NEW-05: when the battery belongs to a client, the client answers before the owner sees the request
    first = "AWAITING_CLIENT" if ctx.client_ids else "OPEN"
    req = clean({"requestId": _short("SCR"), "batteryPassportId": bpid, "fromStatus": "Original", "toStatus": "Waste",
                 "state": first, "diagnosis": body.diagnosis, "faultyModules": body.faultyModules or None,
                 "warrantyUntil": warranty, "warrantyCovered": covered, "createdAt": now_iso(),
                 "requestedBy": user.userId, "requestedByName": user.displayName, "garageName": user.orgName})

    def work(tx):
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (u:User {userId: $u})
                  CREATE (r:StatusChangeRequest) SET r = $p CREATE (r)-[:FOR]->(b) CREATE (r)-[:REQUESTED_BY]->(u)""",
               b=bpid, u=user.userId, p=req)
        append_event(tx, "STATUS_CHANGE_REQUESTED", actor(user),
                     {"requestId": req["requestId"], "fromStatus": "Original", "requestedStatus": "Waste",
                      "faultyModules": body.faultyModules, "waitingFor": "client" if ctx.client_ids else "owner"},
                     battery=bpid)
        if ctx.client_ids:
            notify_users(tx, ctx.client_ids, "CONSENT_REQUEST", f"{user.orgName} asks: put your battery {bpid} to waste?",
                         f"{body.diagnosis} Warranty: {'covered until ' + str(warranty) if covered else 'expired'}. "
                         "Answer yes or no on the battery page.", bpid, f"/p/{bpid}")
        else:
            notify_org(tx, ctx.owner_org_id, "STATUS_REQUEST", f"{user.orgName} requests Waste for {bpid}",
                       f"{body.diagnosis} (no client linked to this battery)", bpid, f"/p/{bpid}")
    get_graph().write(work)
    return req


@router.get("/status-requests")
def list_requests(state: Optional[str] = None, user: CurrentUser = Depends(require_role("owner", "garage"))):
    if user.role == "owner":
        q = """MATCH (:Organization {orgId: $o})-[:REPRESENTS]->(:EconomicOperator)-[:BUILD]->(b:BatteryInstance)
               MATCH (r:StatusChangeRequest)-[:FOR]->(b) RETURN properties(r) AS r"""
    else:
        q = """MATCH (r:StatusChangeRequest)-[:REQUESTED_BY]->(:User)-[:WORKS_FOR]->(:Organization {orgId: $o})
               RETURN properties(r) AS r"""
    rows = [r["r"] for r in get_graph().read(q, o=user.orgId)]
    rows = [r for r in rows if not state or r.get("state") == state]
    return sorted(rows, key=lambda r: r.get("createdAt", ""), reverse=True)


def _request(rid: str) -> dict:
    rows = get_graph().read("MATCH (r:StatusChangeRequest {requestId: $r}) RETURN properties(r) AS r", r=rid)
    if not rows:
        raise HTTPException(404, "Request not found")
    return rows[0]["r"]


class ConsentIn(BaseModel):
    accept: bool
    comment: str = Field("", max_length=2000)


@router.post("/status-requests/{rid}/consent")
def client_consent(rid: str, body: ConsentIn, user: CurrentUser = Depends(require_role("client"))):
    """NEW-05: the car owner decides first whether the battery goes to waste."""
    req = _request(rid)
    bpid = req["batteryPassportId"]
    ctx = load_context(bpid)
    enforce(ctx, user, "client_consent")
    if (ctx.open_request or {}).get("requestId") != rid:
        raise HTTPException(409, "This request is not waiting for your answer")
    answer = "YES" if body.accept else "NO"
    consent = clean({"consentId": _short("CNS"), "requestId": rid, "batteryPassportId": bpid, "decision": answer,
                     "comment": body.comment.strip() or None, "answeredAt": now_iso()})

    def work(tx):
        tx.run("""MATCH (r:StatusChangeRequest {requestId: $r}) MATCH (u:User {userId: $u})
                  CREATE (c:ClientConsent) SET c = $p CREATE (c)-[:FOR]->(r) CREATE (c)-[:GIVEN_BY]->(u)
                  SET r.state = $state, r.clientConsent = $a, r.consentAt = $t, r.consentComment = $cm""",
               r=rid, u=user.userId, p=consent, state="OPEN" if body.accept else "DECLINED_BY_CLIENT",
               a=answer, t=consent["answeredAt"], cm=consent.get("comment", ""))
        append_event(tx, "CLIENT_CONSENT_GIVEN" if body.accept else "CLIENT_CONSENT_REFUSED", actor(user),
                     {"requestId": rid, "decision": answer}, battery=bpid, subject=("ClientConsent", consent))
        extra = f" Comment: {consent['comment']}" if consent.get("comment") else ""
        if body.accept:
            notify_org(tx, ctx.location_org_id, "CONSENT_YES", f"The client agrees: {bpid} may go to waste",
                       "The request now waits for the passport owner." + extra, bpid, f"/p/{bpid}")
            notify_org(tx, ctx.owner_org_id, "STATUS_REQUEST", f"{req.get('garageName', 'The garage')} requests Waste for {bpid}",
                       f"{req.get('diagnosis', '')} The client agreed on {consent['answeredAt'][:10]}.", bpid, f"/p/{bpid}")
        else:
            notify_org(tx, ctx.location_org_id, "CONSENT_NO", f"The client keeps {bpid}",
                       "The client refused to put the battery to waste. It stays in service." + extra, bpid, f"/p/{bpid}")
    get_graph().write(work)
    return _request(rid)


@router.post("/status-requests/{rid}/approve")
def approve(rid: str, user: CurrentUser = Depends(require_role("owner"))):
    req = _request(rid)
    bpid = req["batteryPassportId"]
    ctx = load_context(bpid)
    enforce(ctx, user, "approve_request")
    if req.get("state") != "OPEN" or (ctx.open_request or {}).get("requestId") != rid:
        raise HTTPException(409, "Request already decided")
    if not req.get("diagnosis") and ctx.garage_measurements == 0:
        raise HTTPException(409, "No diagnosis data attached to the request")

    def work(tx):
        tx.run("""MATCH (r:StatusChangeRequest {requestId: $r}) MATCH (u:User {userId: $u})
                  SET r.state = 'APPROVED', r.decidedAt = $t, r.decidedBy = $u CREATE (r)-[:DECIDED_BY]->(u)""",
               r=rid, u=user.userId, t=now_iso())
        tx.run("MATCH (b:BatteryInstance {batteryPassportId: $b}) SET b.status = 'Waste'", b=bpid)
        append_event(tx, "STATUS_CHANGE_APPROVED", actor(user),
                     {"requestId": rid, "fromStatus": "Original", "toStatus": "Waste"}, battery=bpid)
        notify_org(tx, ctx.location_org_id, "STATUS_WASTE", f"{bpid} is now Waste",
                   "The passport owner approved your request. Remove the battery safely using the dismantling and "
                   "safety information.", bpid, f"/p/{bpid}")
        notify_users(tx, ctx.client_ids, "STATUS_WASTE", f"Your battery {bpid} is now Waste",
                     "The manufacturer confirmed the garage diagnosis. The battery will be removed and sent to a "
                     "sorting centre.", bpid, f"/p/{bpid}")
    get_graph().write(work)
    return {**_request(rid), "status": "Waste"}


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


@router.post("/status-requests/{rid}/reject")
def reject(rid: str, body: RejectIn, user: CurrentUser = Depends(require_role("owner"))):
    req = _request(rid)
    bpid = req["batteryPassportId"]
    ctx = load_context(bpid)
    enforce(ctx, user, "reject_request")
    if req.get("state") != "OPEN":
        raise HTTPException(409, "Request already decided")

    def work(tx):
        tx.run("""MATCH (r:StatusChangeRequest {requestId: $r}) MATCH (u:User {userId: $u})
                  SET r.state = 'REJECTED', r.decidedAt = $t, r.decidedBy = $u, r.decisionReason = $why
                  CREATE (r)-[:DECIDED_BY]->(u)""", r=rid, u=user.userId, t=now_iso(), why=body.reason)
        append_event(tx, "STATUS_CHANGE_REJECTED", actor(user), {"requestId": rid, "reason": body.reason,
                                                                  "status": "Original"}, battery=bpid)
        notify_org(tx, ctx.location_org_id, "REQUEST_REJECTED", f"Waste request for {bpid} rejected",
                   body.reason, bpid, f"/p/{bpid}")
    get_graph().write(work)
    return _request(rid)


# ---- Garage: removal ----------------------------------------------------------------
@router.post("/batteries/{bpid}/removal")
def confirm_removal(bpid: str, user: CurrentUser = Depends(require_role("garage"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "confirm_removal")
    circ = load_raw(bpid)["circ"]

    def work(tx):
        append_event(tx, "BATTERY_REMOVED", actor(user), {"garage": user.orgName}, battery=bpid)
        notify_org(tx, ctx.owner_org_id, "BATTERY_REMOVED", f"{bpid} removed by {user.orgName}",
                   "The battery was removed safely and is ready to be sent to a sorting centre.", bpid,
                   f"/p/{bpid}")
    get_graph().write(work)
    return {"removed": True, "dismantlingInfo": circ.get("dismantlingInfo"), "safetyMeasures": circ.get("safetyMeasures")}


# ---- Owner: transfer to a sorting centre --------------------------------------------
class TransferIn(BaseModel):
    toOrgId: str


@router.post("/batteries/{bpid}/transfers")
def send_transfer(bpid: str, body: TransferIn, user: CurrentUser = Depends(require_role("owner"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "send_transfer")
    org = get_graph().read("MATCH (o:Organization {orgId: $o}) RETURN properties(o) AS o", o=body.toOrgId)
    if not org or org[0]["o"].get("type") != "SORTING_CENTRE":
        raise HTTPException(422, "Target organisation must be a sorting centre")
    tr = {"transferId": _short("TR"), "batteryPassportId": bpid, "state": "IN_TRANSFER", "createdAt": now_iso(),
          "createdBy": user.userId}

    def work(tx):
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (to:Organization {orgId: $to})
                  CREATE (t:TransferOrder) SET t = $p CREATE (t)-[:FOR]->(b) CREATE (t)-[:TO]->(to)""",
               b=bpid, to=body.toOrgId, p=tr)
        if ctx.location_org_id:
            tx.run("""MATCH (t:TransferOrder {transferId: $t}) MATCH (f:Organization {orgId: $f})
                      CREATE (t)-[:FROM]->(f)""", t=tr["transferId"], f=ctx.location_org_id)
        append_event(tx, "TRANSFER_CREATED", actor(user), {"transferId": tr["transferId"], "from": ctx.location_org_id,
                                                            "to": body.toOrgId}, battery=bpid)
        notify_org(tx, body.toOrgId, "TRANSFER", f"Incoming battery {bpid}",
                   f"{ctx.model_name} sent from {ctx.location_name}. Scan the QR code at reception.", bpid,
                   f"/p/{bpid}")
    get_graph().write(work)
    return {**tr, "toOrgId": body.toOrgId, "fromOrgId": ctx.location_org_id}


@router.get("/transfers")
def list_transfers(user: CurrentUser = Depends(require_role("owner", "sorting"))):
    if user.role == "owner":
        q = """MATCH (:Organization {orgId: $o})-[:REPRESENTS]->(:EconomicOperator)-[:BUILD]->(b:BatteryInstance)
               MATCH (t:TransferOrder)-[:FOR]->(b)"""
    else:
        q = "MATCH (t:TransferOrder)-[:TO]->(:Organization {orgId: $o})"
    rows = get_graph().read(q + """
        OPTIONAL MATCH (t)-[:FROM]->(f:Organization) OPTIONAL MATCH (t)-[:TO]->(to:Organization)
        RETURN properties(t) AS t, f.name AS fromName, to.name AS toName, to.orgId AS toOrgId""", o=user.orgId)
    out = [{**r["t"], "fromName": r["fromName"], "toName": r["toName"], "toOrgId": r["toOrgId"]} for r in rows]
    return sorted(out, key=lambda t: t.get("createdAt", ""), reverse=True)


# ---- Sorting centre: reception ------------------------------------------------------
@router.post("/transfers/{tid}/receive")
def receive(tid: str, user: CurrentUser = Depends(require_role("sorting"))):
    rows = get_graph().read("MATCH (t:TransferOrder {transferId: $t}) RETURN properties(t) AS t", t=tid)
    if not rows:
        raise HTTPException(404, "Transfer not found")
    bpid = rows[0]["t"]["batteryPassportId"]
    ctx = load_context(bpid)
    if (ctx.transfer or {}).get("transferId") != tid:
        raise HTTPException(409, "This transfer is not the battery's current transfer")
    enforce(ctx, user, "receive")
    chain = verify_chain(get_graph(), bpid)
    if not chain["valid"]:
        raise HTTPException(409, {"message": "Hash chain broken: reception refused", "verify": chain})

    def work(tx):
        tx.run("MATCH (b:BatteryInstance {batteryPassportId: $b})-[r:LOCATED_AT]->() DELETE r", b=bpid)
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (o:Organization {orgId: $o})
                  CREATE (b)-[:LOCATED_AT]->(o)""", b=bpid, o=user.orgId)
        tx.run("MATCH (t:TransferOrder {transferId: $t}) SET t.state = 'RECEIVED', t.receivedAt = $at, t.receivedBy = $u",
               t=tid, at=now_iso(), u=user.userId)
        append_event(tx, "BATTERY_RECEIVED", actor(user), {"transferId": tid, "centre": user.orgId,
                                                            "statusChecked": ctx.status, "chainHead": chain["head"]},
                     battery=bpid)
        notify_org(tx, ctx.owner_org_id, "RECEIVED", f"{bpid} received by {user.orgName}",
                   "Waste status and hash chain checked at reception. Inspection will follow.", bpid,
                   f"/p/{bpid}")
    get_graph().write(work)
    return battery_view(bpid, user)


# ---- Everyone: notifications --------------------------------------------------------
@router.get("/notifications")
def notifications(user: CurrentUser = Depends(current_user)):
    rows = get_graph().read("MATCH (n:Notification)-[:NOTIFIES]->(:User {userId: $u}) RETURN properties(n) AS n",
                            u=user.userId)
    return sorted([r["n"] for r in rows], key=lambda n: n.get("createdAt", ""), reverse=True)


@router.post("/notifications/{nid}/read")
def mark_read(nid: str, user: CurrentUser = Depends(current_user)):
    get_graph().run("""MATCH (n:Notification {notificationId: $n})-[:NOTIFIES]->(:User {userId: $u})
                       SET n.read = true""", n=nid, u=user.userId)
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_read(user: CurrentUser = Depends(current_user)):
    get_graph().run("MATCH (n:Notification)-[:NOTIFIES]->(:User {userId: $u}) SET n.read = true", u=user.userId)
    return {"ok": True}
