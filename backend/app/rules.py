"""Shared layer, part 4: status rules. Each row is one valid action; the API rejects every other.

  Current step       Action                    Who            System checks
  Original           Declare an accident       Client         battery linked by OWNS
  Original           Record a measurement      Garage         battery at their garage
  Original           Request move to Waste     Garage         at their garage, >= 1 garage measurement, no open request
  Awaiting client    Consent yes / no (NEW-05) Client         battery linked by OWNS; "no" keeps the battery in service
  Awaiting approval  Approve / Reject          Passport owner the client said yes (reject needs a reason)
  Waste              Confirm removal           Garage         battery at their garage
  Waste, removed     Send to sorting centre    Passport owner target is a sorting centre
  In transfer        Receive                   Sorting centre named on the transfer, status Waste, client consent, hash chain valid
  Received           Inspect, measure, decide  Sorting centre holding the battery

403 = wrong role or battery outside the user's scope, 409 = step not valid in the current state.
"""
from __future__ import annotations

from typing import Callable, Optional

from fastapi import HTTPException

from . import access
from .repo import BatteryContext

Check = Callable[[BatteryContext, object], Optional[str]]  # returns a reason when NOT allowed


def _status(expected: str) -> Check:
    return lambda c, u: None if c.status == expected else f"status is {c.status}, expected {expected}"


def _all(*checks: Check) -> Check:
    def run(c, u):
        for chk in checks:
            reason = chk(c, u)
            if reason:
                return reason
        return None
    return run


def _owner_turn(c: BatteryContext) -> Optional[str]:
    if not c.open_request:
        return "no open request"
    if c.open_request.get("state") == "AWAITING_CLIENT":
        return "waiting for the client's consent"
    return None


def _consent_ok(c: BatteryContext) -> bool:
    """NEW-05: a battery that belongs to a client goes to waste only with that client's yes."""
    if not c.client_ids:
        return True
    return (c.approved_request or {}).get("clientConsent") == "YES"


RULES: dict[str, dict] = {
    "declare_accident": {"label": "Declare an accident", "roles": ("client",), "check": _status("Original")},
    "issue_qr": {"label": "Issue QR code", "roles": ("owner",), "check": lambda c, u: None},
    "edit_static": {"label": "Edit static data", "roles": ("owner",), "check": lambda c, u: None},
    "record_measurement": {
        "label": "Record measurement", "roles": ("garage", "sorting"),
        "check": lambda c, u: (_status("Original")(c, u) if u.role == "garage" else
                               None if (c.status == "Waste" and c.location_org_id == u.orgId) else
                               "the sorting centre measures only Waste batteries it holds"),
    },
    "request_waste": {
        "label": "Request Original → Waste", "roles": ("garage",),
        "check": _all(_status("Original"),
                      lambda c, u: "a request is already waiting for the owner" if c.open_request else None,
                      lambda c, u: None if c.garage_measurements > 0 else "record at least one garage measurement first"),
    },
    "client_consent": {
        "label": "Answer the garage (NEW-05)", "roles": ("client",),
        "check": _all(lambda c, u: None if access.can_edit("client", "NEW-05") else "the access matrix does not let the client edit NEW-05",
                      lambda c, u: None if (c.open_request or {}).get("state") == "AWAITING_CLIENT" else "no question waiting for you"),
    },
    "approve_request": {"label": "Approve Waste", "roles": ("owner",), "check": lambda c, u: _owner_turn(c)},
    "reject_request": {"label": "Reject request", "roles": ("owner",), "check": lambda c, u: _owner_turn(c)},
    "confirm_removal": {
        "label": "Confirm safe removal", "roles": ("garage",),
        "check": _all(_status("Waste"), lambda c, u: "removal already confirmed" if c.removed else None),
    },
    "send_transfer": {
        "label": "Send to a sorting centre", "roles": ("owner",),
        "check": _all(_status("Waste"),
                      lambda c, u: None if c.removed else "the garage has not confirmed removal yet",
                      lambda c, u: "battery already in transfer" if (c.transfer or {}).get("state") == "IN_TRANSFER" else None,
                      lambda c, u: "battery already at a sorting centre" if c.location_org_type == "SORTING_CENTRE" else None),
    },
    "receive": {
        "label": "Confirm reception", "roles": ("sorting",),
        "check": _all(lambda c, u: None if (c.transfer or {}).get("state") == "IN_TRANSFER" else "no transfer in progress",
                      lambda c, u: None if (c.transfer or {}).get("toOrgId") == u.orgId else "transfer is addressed to another centre",
                      _status("Waste"),
                      lambda c, u: None if _consent_ok(c) else "the car owner did not validate the Waste status (NEW-05)"),
    },
    "inspect": {
        "label": "Inspect modules", "roles": ("sorting",),
        "check": _all(_status("Waste"),
                      lambda c, u: None if c.location_org_id == u.orgId else "battery not received yet",
                      lambda c, u: "decision already recorded" if c.decision else None),
    },
    "decide": {
        "label": "Record decision", "roles": ("sorting",),
        "check": _all(_status("Waste"),
                      lambda c, u: None if c.location_org_id == u.orgId else "battery not received yet",
                      lambda c, u: "decision already recorded" if c.decision else None,
                      lambda c, u: None if len(c.inspected_modules) >= 5 else
                      f"inspect all 5 modules first ({len(c.inspected_modules)}/5 done)"),
    },
}


def scope_ok(ctx: BatteryContext, user, action: str) -> bool:
    if action == "receive":  # the centre named on the transfer is in scope before reception
        return user.role == "sorting"
    return ctx.in_scope(user)


def enforce(ctx: BatteryContext, user, action: str) -> None:
    rule = RULES[action]
    if user.role not in rule["roles"]:
        raise HTTPException(403, f"Role '{user.role}' may not: {rule['label']}")
    if not scope_ok(ctx, user, action):
        raise HTTPException(403, "Battery is not in your scope")
    reason = rule["check"](ctx, user)
    if reason:
        raise HTTPException(409, f"{rule['label']} is not valid now: {reason}")


def available_actions(ctx: BatteryContext, user) -> list[dict]:
    if user is None:
        return []
    out = []
    for key, rule in RULES.items():
        if user.role not in rule["roles"] or not scope_ok(ctx, user, key):
            continue
        reason = rule["check"](ctx, user)
        out.append({"action": key, "label": rule["label"], "allowed": reason is None, "reason": reason})
    return out
