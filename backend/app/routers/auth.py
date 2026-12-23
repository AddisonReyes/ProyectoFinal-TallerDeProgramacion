import os
import time
from collections import deque
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import COOKIE, get_current_user, hasher, issue_session, require_csrf, verify_password
from app.database import get_db
from app.models import AuthSession, User
from app.schemas.auth import Login, PasswordChange, UserOut

router = APIRouter()
_attempts: dict[str, deque[float]] = {}
_lock = Lock()
_dummy_hash = hasher.hash("unused dummy password for timing")


def limit_attempts(request: Request):
    # The direct peer is used; proxy headers are deliberately not trusted.
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _lock:
        for ip in list(_attempts):
            while _attempts[ip] and _attempts[ip][0] <= now - 60:
                _attempts[ip].popleft()
            if not _attempts[ip]:
                del _attempts[ip]
        if key not in _attempts and len(_attempts) >= 10000:
            raise HTTPException(status_code=429, detail="Demasiados intentos")
        attempts = _attempts.setdefault(key, deque())
        if len(attempts) >= 5:
            raise HTTPException(status_code=429, detail="Demasiados intentos; intente más tarde")
        attempts.append(now)


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_attempts(request)
    user = db.scalar(select(User).where(User.username == body.username))
    valid = verify_password(body.password, user.password_hash if user else _dummy_hash)
    if not user or not valid or not user.is_active:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    token, csrf, max_age = issue_session(db, user)
    response.set_cookie(COOKIE, token, httponly=True, secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
                        samesite="lax", max_age=max_age, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"user": UserOut.model_validate(user), "csrf_token": csrf}


@router.get("/me")
def me(request: Request, response: Response, user: User = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"user": UserOut.model_validate(user), "csrf_token": request.state.auth_payload["csrf"]}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    db.execute(delete(AuthSession).where(AuthSession.id == request.state.auth_payload["jti"]))
    db.commit()
    response.delete_cookie(COOKIE, path="/", secure=os.getenv("COOKIE_SECURE", "false").lower() == "true", httponly=True, samesite="lax")


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChange, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Contraseña actual incorrecta")
    user.password_hash = hasher.hash(body.new_password)
    user.session_version += 1
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
