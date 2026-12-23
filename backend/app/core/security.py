import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuthSession, User

hasher = PasswordHasher()
COOKIE = "pos_session"


def secret():
    value = os.getenv("JWT_SECRET", "")
    if len(value.encode()) < 32:
        raise RuntimeError("JWT_SECRET debe contener al menos 32 bytes")
    return value


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def issue_session(db: Session, user: User):
    now = datetime.now(timezone.utc)
    minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    if minutes < 1:
        raise RuntimeError("JWT_EXPIRE_MINUTES debe ser positivo")
    sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    expires = now + timedelta(minutes=minutes)
    token = jwt.encode({"sub": str(user.id), "jti": sid, "csrf": csrf, "ver": user.session_version,
                        "iat": now, "exp": expires}, secret(), algorithm="HS256")
    db.add(AuthSession(id=sid, user_id=user.id, expires_at=expires.replace(tzinfo=None)))
    db.commit()
    return token, csrf, minutes * 60


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(request.cookies.get(COOKIE, ""), secret(), algorithms=["HS256"],
                             options={"require": ["sub", "jti", "csrf", "ver", "exp", "iat"]})
        user_id = int(payload["sub"])
        if not isinstance(payload["jti"], str) or not isinstance(payload["csrf"], str) or not isinstance(payload["ver"], int):
            raise ValueError("Invalid claims")
        session = db.get(AuthSession, payload["jti"])
        user = db.get(User, user_id)
        if not session or session.user_id != user_id or session.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None) or not user or not user.is_active or user.session_version != payload["ver"]:
            raise ValueError("Invalid session")
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada")
    request.state.auth_payload = payload
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Acceso denegado")
    return user


def require_csrf(request: Request, user: User = Depends(get_current_user)) -> User:
    actual = request.headers.get("X-CSRF-Token", "")
    if not secrets.compare_digest(actual.encode("utf-8"), request.state.auth_payload["csrf"].encode("utf-8")):
        raise HTTPException(status_code=403, detail="CSRF inválido")
    return user


def require_admin_csrf(user: User = Depends(require_csrf)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Acceso denegado")
    return user
