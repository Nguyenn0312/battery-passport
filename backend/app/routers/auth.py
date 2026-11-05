from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..db import get_graph
from ..security import CurrentUser, authenticate, create_token, current_user

router = APIRouter(tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn):
    user = authenticate(body.email, body.password)
    if not user:
        raise HTTPException(401, "Wrong email or password")
    return {"token": create_token(user), "user": user}


@router.get("/auth/me")
def me(user: CurrentUser = Depends(current_user)):
    return user


@router.get("/auth/demo-accounts")
def demo_accounts():
    """Test accounts listed on the login page (PoC only, no passwords returned)."""
    rows = get_graph().read(
        """MATCH (u:User) OPTIONAL MATCH (u)-[:WORKS_FOR]->(o:Organization)
           RETURN u.email AS email, u.role AS role, u.displayName AS name, o.name AS org ORDER BY u.role, u.email""")
    return rows
