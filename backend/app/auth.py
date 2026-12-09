import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select

from .db import get_db
from .models import LoginSession, User, now


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000).hex()
    return f"pbkdf2_sha256$260000${salt}${digest}"


def verify_password(password, encoded):
    _, rounds, salt, digest = encoded.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds)).hex()
    return hmac.compare_digest(actual, digest)


DUMMY = hash_password("not-a-real-user")


def login(db, username, password, portal, response):
    user = db.scalar(select(User).where(User.username == username))
    valid = verify_password(password, user.password_hash if user else DUMMY)
    if not valid or not user or user.role != portal:
        raise HTTPException(401, "Неверное имя пользователя или пароль для этого кабинета")
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            user_id=user.id,
            portal=portal,
            expires_at=now() + timedelta(hours=8),
        )
    )
    db.commit()
    response.set_cookie(
        portal + "_session",
        token,
        httponly=True,
        samesite="strict",
        secure=False,
        max_age=28800,
        path="/api",
    )
    return user_view(user)


def user_view(user):
    return {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
    }


def authenticated(request, db, portal):
    token = request.cookies.get(portal + "_session", "")
    if not token:
        raise HTTPException(401, "Войдите в кабинет")
    session = db.get(LoginSession, hashlib.sha256(token.encode()).hexdigest())
    if not session or session.portal != portal or session.expires_at <= now():
        raise HTTPException(401, "Сессия истекла. Войдите снова")
    user = db.get(User, session.user_id)
    if not user or user.role != portal:
        raise HTTPException(403, "Недостаточно прав")
    return user


def passenger(request: Request, db=Depends(get_db)):
    return authenticated(request, db, "passenger")


def staff(request: Request, db=Depends(get_db)):
    return authenticated(request, db, "staff")
