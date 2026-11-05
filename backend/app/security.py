"""Shared layer, part 1: login and role checks (token carries role and organisation)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .config import settings
from .db import get_graph

_bearer = HTTPBearer(auto_error=False)
_ITER = 120_000


class CurrentUser(BaseModel):
    userId: str
    email: str
    role: str
    displayName: str
    orgId: Optional[str] = None
    orgName: Optional[str] = None
    orgType: Optional[str] = None


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        expected = hash_password(password, base64.b64decode(salt_b64)).split("$")[2]
        return hmac.compare_digest(expected, digest_b64)
    except ValueError:
        return False


def create_token(user: CurrentUser) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user.userId, "role": user.role, "org": user.orgId,
               "iat": now, "exp": now + timedelta(hours=settings.jwt_hours)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def load_user(user_id: str) -> Optional[CurrentUser]:
    rows = get_graph().read(
        """
        MATCH (u:User {userId: $uid})
        OPTIONAL MATCH (u)-[:WORKS_FOR]->(o:Organization)
        RETURN properties(u) AS u, properties(o) AS o
        """, uid=user_id)
    if not rows:
        return None
    u, o = rows[0]["u"], rows[0]["o"] or {}
    return CurrentUser(userId=u["userId"], email=u["email"], role=u["role"], displayName=u.get("displayName", u["email"]),
                       orgId=o.get("orgId"), orgName=o.get("name"), orgType=o.get("type"))


def authenticate(email: str, password: str) -> Optional[CurrentUser]:
    rows = get_graph().read("MATCH (u:User {email: $email}) RETURN u.userId AS id, u.passwordHash AS h",
                            email=email.strip().lower())
    if not rows or not verify_password(password, rows[0]["h"]):
        return None
    return load_user(rows[0]["id"])


def optional_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Optional[CurrentUser]:
    if creds is None:
        return None
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = load_user(payload["sub"])
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


def current_user(user: Optional[CurrentUser] = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    return user


def require_role(*roles: str):
    def dep(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{user.role}' may not do this")
        return user
    return dep
