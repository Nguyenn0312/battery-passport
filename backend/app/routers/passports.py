"""Resolver, battery lists, QR issuing, static data, logs and hash-chain verification."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import Response

from .. import access
from ..config import settings
from ..db import clean, get_graph
from ..dictionary import FIELD_BY_KEY
from ..events import append_event, list_events, now_iso, verify_chain
from ..repo import exists, load_context, load_raw
from ..rules import enforce
from ..security import CurrentUser, current_user, optional_user, require_role
from ..services.qr import LabelSheet, passport_url, qr_png
from ..view import battery_view, editable_static, summary_row

router = APIRouter(tags=["passport"])


def actor(user: CurrentUser) -> dict[str, Any]:
    return {"userId": user.userId, "role": user.role, "displayName": user.displayName}


@router.get("/p/{bpid}")
def resolve(bpid: str, user: Optional[CurrentUser] = Depends(optional_user)):
    """Resolver: not found / public data / the logged-in role's view, in that order."""
    if not exists(bpid):
        raise HTTPException(404, "Passport not found")
    return battery_view(bpid, user)


def _scope_ids(user: CurrentUser) -> list[str]:
    g = get_graph()
    if user.role == "owner":
        q = """MATCH (:Organization {orgId: $o})-[:REPRESENTS]->(:EconomicOperator)-[:BUILD]->(b:BatteryInstance)
               RETURN b.batteryPassportId AS id"""
    elif user.role == "garage":
        q = "MATCH (b:BatteryInstance)-[:LOCATED_AT]->(:Organization {orgId: $o}) RETURN b.batteryPassportId AS id"
    elif user.role == "sorting":
        rows = g.read("MATCH (b:BatteryInstance)-[:LOCATED_AT]->(:Organization {orgId: $o}) RETURN b.batteryPassportId AS id",
                      o=user.orgId)
        rows += g.read("""MATCH (t:TransferOrder {state: 'IN_TRANSFER'})-[:TO]->(:Organization {orgId: $o})
                          MATCH (t)-[:FOR]->(b:BatteryInstance) RETURN b.batteryPassportId AS id""", o=user.orgId)
        return sorted({r["id"] for r in rows})
    else:
        q = "MATCH (:User {userId: $u})-[:OWNS]->(b:BatteryInstance) RETURN b.batteryPassportId AS id"
    return sorted({r["id"] for r in g.read(q, o=user.orgId, u=user.userId)})


@router.get("/batteries")
def list_batteries(user: CurrentUser = Depends(current_user)):
    """Passport owner: its batteries. Garage / sorting centre: batteries they hold or expect."""
    return [summary_row(b, user) for b in _scope_ids(user)]


@router.get("/me/batteries")
def my_batteries(user: CurrentUser = Depends(require_role("client"))):
    return [battery_view(b, user) for b in _scope_ids(user)]


# ---- QR codes -------------------------------------------------------------------------
def _save_qr(bpid: str, user: CurrentUser) -> str:
    url = passport_url(bpid)
    ctx = load_context(bpid)
    kind = "QR_REISSUED" if ctx.qr_url else "QR_ISSUED"

    def work(tx):
        tx.run("MATCH (b:BatteryInstance {batteryPassportId: $b}) SET b.qrUrl = $u, b.qrIssuedAt = $t",
               b=bpid, u=url, t=now_iso())
        append_event(tx, kind, actor(user), {"qrUrl": url}, battery=bpid)
    get_graph().write(work)
    return url


@router.get("/passports/{bpid}/qr")
def issue_qr(bpid: str, user: CurrentUser = Depends(require_role("owner"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "issue_qr")
    url = _save_qr(bpid, user)
    return Response(qr_png(url), media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="{bpid}-qr.png"'})


@router.post("/passports/qr/batch")
def issue_batch(user: CurrentUser = Depends(require_role("owner"))):
    ids = _scope_ids(user)
    sheet = LabelSheet(cols=3, rows=7)
    for bpid in ids:
        url = _save_qr(bpid, user)
        sheet.add(url, bpid, load_raw(bpid)["model"].get("name", ""))
    pdf = sheet.as_pdf()
    try:
        settings.export_dir.mkdir(parents=True, exist_ok=True)
        (settings.export_dir / "qr_labels.pdf").write_bytes(pdf)
    except OSError:
        pass
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="qr_labels.pdf"'})


# ---- Static data (owner) ------------------------------------------------------------
@router.patch("/batteries/{bpid}/static")
def edit_static(bpid: str, changes: dict[str, Any] = Body(..., examples=[{"warrantyUntil": "2030-06"}]),
                user: CurrentUser = Depends(require_role("owner"))):
    ctx = load_context(bpid)
    enforce(ctx, user, "edit_static")
    editable = {f.key: f for f in editable_static()}
    bad = [k for k in changes if k not in editable]
    if bad or not changes:
        raise HTTPException(422, f"Not editable: {bad}. The access matrix lets the owner edit: {sorted(editable)}")
    for key, value in list(changes.items()):
        if editable[key].kind == "number":
            try:
                changes[key] = float(str(value).replace(",", "."))
            except ValueError:
                raise HTTPException(422, f"{editable[key].label} must be a number")
        elif value is None or not str(value).strip():
            raise HTTPException(422, f"{editable[key].label} cannot be empty")
    raw = load_raw(bpid)

    def work(tx):
        for key, value in changes.items():
            f = FIELD_BY_KEY[key]
            prev = raw["revisions"].get(key, {}).get("value", raw.get(f.node, {}).get(f.prop))
            rev = clean({"revisionId": str(uuid.uuid4()), "batteryPassportId": bpid, "field": key, "attr": f.attr,
                         "value": value, "previous": prev, "revisedAt": now_iso(), "revisedBy": user.userId,
                         "revisedByName": user.displayName})
            tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) CREATE (r:StaticRevision) SET r = $p
                      CREATE (b)-[:HAS_REVISION]->(r)""", b=bpid, p=rev)
            append_event(tx, "STATIC_DATA_UPDATED", actor(user), {"field": key, "attr": f.attr, "value": value,
                                                                   "previous": prev}, battery=bpid,
                         subject=("StaticRevision", rev))
    get_graph().write(work)
    return battery_view(bpid, user)


# ---- Logs ----------------------------------------------------------------------------
@router.get("/batteries/{bpid}/measurements")
def measurement_log(bpid: str, user: CurrentUser = Depends(current_user)):
    ctx = load_context(bpid)
    if not ctx.in_scope(user):
        raise HTTPException(403, "Battery is not in your scope")
    view = battery_view(bpid, user)
    return view["measurements"]


@router.get("/batteries/{bpid}/events")
def event_log(bpid: str, user: CurrentUser = Depends(require_role("owner", "sorting"))):
    ctx = load_context(bpid)
    if not ctx.in_scope(user):
        raise HTTPException(403, "Battery is not in your scope")
    return list_events(get_graph(), bpid)


@router.get("/batteries/{bpid}/verify")
def verify(bpid: str, user: CurrentUser = Depends(require_role("owner", "sorting"))):
    ctx = load_context(bpid)
    if not ctx.in_scope(user):
        raise HTTPException(403, "Battery is not in your scope")
    return verify_chain(get_graph(), bpid)


@router.get("/system/verify")
def verify_system(user: CurrentUser = Depends(require_role("owner", "sorting"))):
    return verify_chain(get_graph(), "SYSTEM")


@router.get("/organizations")
def organizations(type: Optional[str] = Query(None), user: CurrentUser = Depends(current_user)):
    rows = get_graph().read("MATCH (o:Organization) RETURN properties(o) AS o")
    orgs = [r["o"] for r in rows]
    return sorted([o for o in orgs if not type or o.get("type") == type], key=lambda o: o["orgId"])


@router.get("/access-matrix")
def access_matrix():
    """The single configuration table that drives role filtering."""
    return access.summary()
