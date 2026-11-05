"""Shared layer, part 3: notifications (who must know that something happened?)."""
from __future__ import annotations

import uuid
from typing import Iterable, Optional

from .db import Tx, clean
from .events import now_iso


def notify_users(tx: Tx, user_ids: Iterable[str], kind: str, title: str, message: str,
                 battery: Optional[str] = None, link: Optional[str] = None) -> int:
    n = 0
    for uid in dict.fromkeys(u for u in user_ids if u):
        props = clean({"notificationId": str(uuid.uuid4()), "type": kind, "title": title, "message": message,
                       "batteryPassportId": battery, "link": link, "createdAt": now_iso(), "read": False})
        tx.run("""MATCH (u:User {userId: $uid}) CREATE (n:Notification) SET n = $props
                  CREATE (n)-[:NOTIFIES]->(u)""", uid=uid, props=props)
        if battery:
            tx.run("""MATCH (n:Notification {notificationId: $nid}) MATCH (b:BatteryInstance {batteryPassportId: $b})
                      CREATE (n)-[:FOR]->(b)""", nid=props["notificationId"], b=battery)
        n += 1
    return n


def org_users(tx: Tx, org_id: Optional[str]) -> list[str]:
    if not org_id:
        return []
    return [r["id"] for r in tx.run("MATCH (u:User)-[:WORKS_FOR]->(:Organization {orgId: $o}) RETURN u.userId AS id", o=org_id)]


def notify_org(tx: Tx, org_id: Optional[str], kind: str, title: str, message: str,
               battery: Optional[str] = None, link: Optional[str] = None) -> int:
    return notify_users(tx, org_users(tx, org_id), kind, title, message, battery, link)
