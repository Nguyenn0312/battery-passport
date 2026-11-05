"""Role views of one passport: the API returns only the permitted share of the data."""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from . import access
from .dictionary import FIELDS, ROLE_LABEL, SECTIONS
from .events import list_events
from .db import get_graph
from .dictionary import FIELDS as _FIELDS
from .repo import STAGE_LABEL, BatteryContext, current, latest, load_context, load_raw, measurements, modules

LOCKED = {"#1", "#11"}  # #1 is the key the QR links point to; #11 only changes through the workflow


def editable_static():
    """Static fields the owner may revise: Editing = Yes in the access matrix, except the locked ones."""
    return [f for f in _FIELDS if not f.dynamic and f.attr not in LOCKED and access.can_edit("owner", f.attr)]
from .rules import available_actions


def viewer_role(ctx: BatteryContext, user) -> Optional[str]:
    if user is None:
        return None
    return user.role if ctx.in_scope(user) else None


def field_values(raw: dict, ms: list[dict], role: Optional[str], in_scope: bool) -> list[dict[str, Any]]:
    sections: dict[str, list] = {k: [] for k in SECTIONS}
    for f in FIELDS:
        if not access.can_read(role, f.attr, in_scope):
            continue
        value = raw.get(f.node, {}).get(f.prop)
        item = {"key": f.key, "attr": f.attr, "label": f.label, "unit": f.unit, "kind": f.kind,
                "value": value, "source": "Passport", "at": None, "author": None,
                "level": access.level(f.attr), "dynamic": f.dynamic}
        rev = raw.get("revisions", {}).get(f.key)
        if rev:
            item.update(value=rev.get("value"), source="Owner revision", at=rev.get("revisedAt"), author=rev.get("revisedByName"))
        if f.dynamic:
            m = latest(ms, f.key)
            if m:
                item.update(value=m.get("value"), source=m.get("source"), at=m.get("measuredAt"), author=m.get("author"))
        if f.key == "accidentInfo" and not item["value"]:
            item["value"] = "None reported"
        sections[f.section].append(item)
    return [{"id": k, "title": SECTIONS[k], "fields": v} for k, v in sections.items() if v]


def _float(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def module_view(bpid: str, raw: dict, ms: list[dict], with_inspections: bool) -> list[dict[str, Any]]:
    initial, limit = _float(current(raw, "moduleInitialResistance")), _float(current(raw, "moduleResistanceLimit"))
    out = []
    for m in modules(bpid):
        hist = [x for x in ms if x.get("attribute") == "resistanceIncrease" and x.get("moduleIndex") == m["index"]]
        last = hist[-1] if hist else None
        inc = last.get("value") if last else None
        now = initial * (1 + inc / 100) if (initial is not None and inc is not None) else None
        ratio = now / limit if (now is not None and limit) else None
        view = {"moduleId": m["moduleId"], "index": m["index"], "initialResistance": initial, "limit": limit,
                "resistanceIncrease": inc, "currentResistance": round(now, 5) if now is not None else None,
                "ratio": round(ratio, 3) if ratio is not None else None,
                "faulty": bool(ratio is not None and ratio > 1.0),
                "lastSource": last.get("source") if last else None, "lastAt": last.get("measuredAt") if last else None,
                "history": [{"value": x.get("value"), "source": x.get("source"), "at": x.get("measuredAt"),
                             "author": x.get("author"), "measuredOhms": x.get("measuredOhms")} for x in hist]}
        if with_inspections:
            view["inspections"] = m.get("inspections", [])
            view["latestInspection"] = (m.get("inspections") or [None])[-1]
        out.append(view)
    return out


def battery_view(bpid: str, user) -> dict[str, Any]:
    ctx = load_context(bpid)
    in_scope = ctx.in_scope(user)
    role = viewer_role(ctx, user)
    raw = load_raw(bpid)
    ms = measurements(bpid)

    view: dict[str, Any] = {
        "batteryPassportId": bpid,
        "batteryId": raw["b"].get("batteryId"),
        "model": {"name": raw["model"].get("name"), "modelId": raw["model"].get("modelId")},
        "manufacturer": raw["eo"].get("name"),
        "category": raw["type"].get("name"),
        "viewer": {"role": role or "public", "label": ROLE_LABEL[role or "public"], "inScope": in_scope,
                   "loggedIn": user is not None,
                   "note": None if (user is None or in_scope) else
                   "This battery is outside your scope: only public data is shown."},
        "sections": field_values(raw, ms, role, in_scope),
        "status": None, "stage": None, "modules": None, "measurements": None, "workflow": None,
        "actions": available_actions(ctx, user) if user else [],
        "events": None, "qr": None,
    }
    if access.can_read(role, "#11", in_scope):
        view["status"] = ctx.status
        view["stage"] = {"code": ctx.stage, "label": STAGE_LABEL[ctx.stage]}
        view["location"] = {"orgId": ctx.location_org_id, "name": ctx.location_name, "type": ctx.location_org_type}
    if access.can_read(role, "#75", in_scope):
        view["modules"] = module_view(bpid, raw, ms, with_inspections=role in ("owner", "sorting"))
    if role:
        view["measurements"] = [m for m in ms if access.can_read(role, m.get("attributeId", ""), in_scope)]
        view["workflow"] = workflow_view(ctx, role)
        if raw["dd"].get("warranty"):
            view["warranty"] = {"until": raw["dd"]["warranty"],
                                "covered": str(raw["dd"]["warranty"]) >= date.today().isoformat()[:7]}
    if role in ("owner", "sorting"):
        view["events"] = [{k: e.get(k) for k in ("seq", "type", "at", "actorName", "actorRole", "hash", "prevHash")}
                          | {"data": e["dataParsed"]} for e in list_events(get_graph(), bpid)]
    elif role in ("garage", "client"):
        view["events"] = [{k: e.get(k) for k in ("seq", "type", "at", "actorRole")} for e in list_events(get_graph(), bpid)]
    if role == "owner":
        view["qr"] = {"url": ctx.qr_url, "issuedAt": ctx.qr_issued_at}
        view["editableStatic"] = [{"key": f.key, "attr": f.attr, "label": f.label, "kind": f.kind,
                                   "value": current(raw, f.key)} for f in editable_static()]
    if role in ("owner", "garage", "client"):
        view["accidentReports"] = [r["a"] for r in get_graph().read(
            """MATCH (a:AccidentReport)-[:FOR]->(:BatteryInstance {batteryPassportId: $b})
               RETURN properties(a) AS a ORDER BY a.declaredAt""", b=bpid)]
    return view


def workflow_view(ctx: BatteryContext, role: str) -> dict[str, Any]:
    w: dict[str, Any] = {"stage": ctx.stage, "removed": ctx.removed, "garageMeasurements": ctx.garage_measurements,
                         "inspectedModules": sorted(ctx.inspected_modules)}
    if role in ("owner", "garage"):
        w["openRequest"] = ctx.open_request
        w["lastRequest"] = ctx.last_request
    consent_keys = ("requestId", "state", "clientConsent", "consentAt", "consentComment")
    if role == "client" and ctx.last_request:
        w["lastRequest"] = {k: ctx.last_request.get(k) for k in
                            consent_keys + ("diagnosis", "createdAt", "warrantyCovered", "warrantyUntil", "garageName",
                                            "faultyModules")}
    if role in ("owner", "sorting"):
        w["transfer"] = ctx.transfer
        w["decision"] = ctx.decision
    if role in ("owner", "garage", "sorting") and access.can_read(role, "NEW-05", True):
        # NEW-05: the car owner's answer, checked by the sorting centre at reception
        src = ctx.approved_request or ctx.last_request
        w["clientConsent"] = ({k: src.get(k) for k in consent_keys} | {"clientLinked": bool(ctx.client_ids)}
                              if src else {"clientLinked": bool(ctx.client_ids)})
    return w


def summary_row(bpid: str, user) -> dict[str, Any]:
    ctx = load_context(bpid)
    raw = load_raw(bpid)
    ms = measurements(bpid)
    soce = latest(ms, "soce")
    return {
        "batteryPassportId": bpid, "batteryId": raw["b"].get("batteryId"), "model": raw["model"].get("name"),
        "category": raw["type"].get("name"), "chemistry": raw["comp"].get("batteryChemistry"),
        "status": ctx.status, "stage": ctx.stage, "stageLabel": STAGE_LABEL[ctx.stage],
        "location": ctx.location_name, "locationType": ctx.location_org_type,
        "soce": soce.get("value") if soce else raw["dp"].get("soce"),
        "warrantyUntil": raw["dd"].get("warranty"),
        "qrIssuedAt": ctx.qr_issued_at if user.role == "owner" else None,
        "openRequest": ctx.open_request.get("requestId") if (ctx.open_request and user.role in ("owner", "garage")) else None,
        "decision": ctx.decision.get("option") if (ctx.decision and user.role in ("owner", "sorting")) else None,
        "transferState": (ctx.transfer or {}).get("state") if user.role in ("owner", "sorting") else None,
        "inspected": len(ctx.inspected_modules) if user.role == "sorting" else None,
    }
