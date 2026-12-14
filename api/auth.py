"""Local, single-tenant authorization. No provider credentials in sessions or responses."""

import hmac
import os
import secrets
from collections.abc import Iterator
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request, Response

from .db import DB, audit, connect, digest, require
from .schemas import Login

COOKIE = "tc_session"
RANK = {"viewer": 0, "operator": 1, "admin": 2}
PASSWORD = PasswordHasher()


def public() -> bool:
    return os.getenv("APP_MODE", "local") != "local"


def unit() -> Iterator[DB]:
    with connect() as db:
        yield db


Unit = Annotated[DB, Depends(unit, scope="function")]


def signin(db: DB, body: Login, response: Response) -> dict:
    require(not public(), "Публичная версия доступна только для чтения", 403)
    user = db.execute("SELECT * FROM app_user WHERE username=%s", (body.username,)).fetchone()
    try:
        if not user or not PASSWORD.verify(user["password_hash"], body.password):
            raise HTTPException(401, "Проверьте логин и пароль")
    except VerificationError as err:
        raise HTTPException(401, "Проверьте логин и пароль") from err
    raw = secrets.token_urlsafe(32)
    csrf = digest("csrf-v1:" + raw)
    db.execute("DELETE FROM auth_session WHERE expires<=now()")
    db.execute(
        "INSERT INTO auth_session VALUES(%s,%s,%s,now()+interval '8 hours')",
        (digest(raw), body.username, digest(csrf)),
    )
    response.set_cookie(
        COOKIE,
        raw,
        max_age=28800,
        httponly=True,
        samesite="strict",
        secure=os.getenv("APP_ORIGIN", "").startswith("https://"),
        path="/",
    )
    audit(db, body.username, "login", "session")
    return {"username": body.username, "role": user["role"], "csrf": csrf, "public": False}


def role(minimum: str):
    def get_user(request: Request, db: Unit) -> dict:
        if public():
            require(minimum == "viewer" and request.method == "GET", "Только чтение", 403)
            return {"username": "guest", "role": "viewer", "public": True, "csrf": ""}
        raw = request.cookies.get(COOKIE, "")
        session = db.execute(
            """SELECT a.username,u.role,a.csrf_hash FROM auth_session a JOIN app_user u USING(username)
                    WHERE session_hash=%s AND expires>now()""",
            (digest(raw),),
        ).fetchone()
        if not session:
            raise HTTPException(401, "Войдите заново")
        require(RANK[session["role"]] >= RANK[minimum], "Недостаточно прав", 403)
        if request.method != "GET":
            require(
                hmac.compare_digest(session["csrf_hash"], digest(request.headers.get("X-CSRF-Token", ""))),
                "Обновите страницу и повторите действие",
                403,
            )
        return {
            "username": session["username"],
            "role": session["role"],
            "csrf": digest("csrf-v1:" + raw),
            "public": False,
        }

    return get_user


Viewer = Annotated[dict, Depends(role("viewer"))]
Operator = Annotated[dict, Depends(role("operator"))]
Admin = Annotated[dict, Depends(role("admin"))]
