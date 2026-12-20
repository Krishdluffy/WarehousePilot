import os
import secrets
import time
from collections import deque
from threading import Lock
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, SecretStr, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from models import User, Shipment

router = APIRouter(prefix="/api/v1/auth", tags=["Accounts"])
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())
key = os.environ.get("JWT_SECRET") or secrets.token_urlsafe(48)
if len(key) < 32:
    raise RuntimeError("JWT_SECRET must contain at least 32 characters")
cookie = "freight_session"
ttl = 3600
attempts = deque()
lock = Lock()


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class Registration(Credentials):
    owner_code: SecretStr | None = None


def session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


Store = Annotated[Session, Depends(session)]


def throttle(request: Request):
    now = time.monotonic()
    host = request.client.host if request.client else "local"
    with lock:
        while attempts and attempts[0][0] < now - 60:
            attempts.popleft()
        if sum(ip == host for _, ip in attempts) >= 15:
            raise HTTPException(429, "Please wait one minute before trying again.")
        attempts.append((now, host))


def current(request: Request, db: Store):
    denied = HTTPException(401, "Please sign in.")
    try:
        data = jwt.decode(request.cookies.get(cookie, ""), key, algorithms=["HS256"],
                          issuer="freightpilot", options={"require":["sub","exp","jti"]})
        user = db.get(User, int(data["sub"]))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise denied
    if not user or not user.session_id or user.session_id != data["jti"]:
        raise denied
    return user


def private_store(user: Annotated[User, Depends(current)], db: Store):
    db.info["uid"] = user.id
    return db


def profile(user):
    return {"id": user.id, "email": user.email, "role": user.role}


def sign_in(db, user, response, request):
    user.session_id = secrets.token_hex(24)
    db.commit()
    token = jwt.encode(dict(sub=str(user.id), jti=user.session_id, iss="freightpilot",
                            exp=int(time.time()) + ttl), key, algorithm="HS256")
    response.set_cookie(cookie, token, httponly=True, samesite="strict", max_age=ttl,
                        secure=request.url.hostname not in ("localhost","127.0.0.1","testserver"))
    return profile(user)


@router.post("/register", status_code=201, dependencies=[Depends(throttle)])
def register(data: Registration, request: Request, response: Response, db: Store):
    role = "member"
    if data.owner_code is not None:
        expected = request.app.state.owner_code
        if not expected or not secrets.compare_digest(data.owner_code.get_secret_value().encode(), expected.encode()):
            raise HTTPException(403, "Invalid owner code.")
        role = "owner"
    user = User(email=data.email.lower(), password_hash=hasher.hash(data.password.get_secret_value()), role=role)
    db.add(user)
    try:
        db.flush()
        if role == "owner":
            db.execute(update(Shipment).where(Shipment.owner_id.is_(None)).values(owner_id=user.id))
        return sign_in(db, user, response, request)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email or owner role already registered.")


@router.post("/login", dependencies=[Depends(throttle)])
def login(data: Credentials, request: Request, response: Response, db: Store):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    try:
        hasher.verify(user.password_hash if user else dummy, data.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "Incorrect email or password.")
    if user is None:
        raise HTTPException(401, "Incorrect email or password.")
    return sign_in(db, user, response, request)


@router.get("/me")
def me(user: Annotated[User, Depends(current)]):
    return profile(user)


@router.post("/logout")
def logout(response: Response, user: Annotated[User, Depends(current)], db: Store):
    user.session_id = None
    db.commit()
    response.delete_cookie(cookie)
    return {"signed_out": True}
