"""Password check, JWT tokens and the "who is logged in" dependency."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.config import settings
from app.db import TenantDB, database

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)
# Compared against when the email does not exist, so both cases take similar time
DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())


@dataclass
class CurrentUser:
    id: int
    name: str
    email: str
    institute_id: int
    institute_name: str


def login(email: str, password: str) -> str | None:
    """Return a token if the email and password are correct."""
    # The one query without a tenant filter: we do not know the institute yet
    user = database()["users"].find_one({"email": str(email).lower().strip()})
    stored_hash = user["password_hash"].encode() if user else DUMMY_HASH
    # bcrypt only reads the first 72 bytes
    if not bcrypt.checkpw(password.encode()[:72], stored_hash) or user is None:
        return None
    return create_token(user["_id"], user["institute_id"])


def create_token(user_id: int, institute_id: int, minutes: int | None = None) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=minutes or settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "institute_id": institute_id, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    """The only place the app gets institute_id from. Never from the request body."""
    error = HTTPException(401, "Please log in again", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise error
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[ALGORITHM],
                             options={"require": ["exp", "sub"]})
        user_id, institute_id = int(payload["sub"]), int(payload["institute_id"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise error

    db = TenantDB(institute_id)
    users = db.find("users", {"_id": user_id})
    if not users:
        raise error
    institute = db.find("institutes")[0]
    return CurrentUser(user_id, users[0]["name"], users[0]["email"], institute_id, institute["name"])
