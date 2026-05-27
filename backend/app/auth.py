from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Hospital, User


JWT_SECRET = os.getenv("MEDILENS_JWT_SECRET", "dev-change-me-before-production")
JWT_ISSUER = "medilens"
ACCESS_TOKEN_MINUTES = int(os.getenv("MEDILENS_ACCESS_TOKEN_MINUTES", "480"))
DEMO_ADMIN_PASSWORD = os.getenv("MEDILENS_DEMO_ADMIN_PASSWORD", "Admin@12345")
DEMO_PATIENT_PASSWORD = os.getenv("MEDILENS_DEMO_PATIENT_PASSWORD", "Patient@12345")

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 240_000)
    return f"pbkdf2_sha256${salt}${base64.urlsafe_b64encode(digest).decode('ascii')}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, salt, expected = password_hash.split("$", 2)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    actual = hash_password(password, salt).split("$", 2)[2]
    return hmac.compare_digest(actual, expected)


def create_access_token(user: User) -> str:
    now = datetime.now(UTC)
    payload = {
        "iss": JWT_ISSUER,
        "sub": str(user.id),
        "hospital_id": user.hospital_id,
        "role": user.role,
        "patient_id": user.patient_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ACCESS_TOKEN_MINUTES)).timestamp()),
    }
    return _encode_jwt(payload)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required.")
    payload = _decode_jwt(credentials.credentials)
    user = db.get(User, int(payload.get("sub", 0)))
    if not user or not user.is_active or user.hospital_id != payload.get("hospital_id"):
        raise HTTPException(status_code=401, detail="Invalid session.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "administrator":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def seed_default_tenant(db: Session) -> None:
    hospital = db.query(Hospital).filter(Hospital.slug == "demo-hospital").first()
    if not hospital:
        hospital = Hospital(name="Demo Hospital", slug="demo-hospital")
        db.add(hospital)
        db.commit()
        db.refresh(hospital)

    _ensure_user(
        db,
        hospital=hospital,
        user_id="admin",
        display_name="Hospital Administrator",
        role="administrator",
        password=DEMO_ADMIN_PASSWORD,
    )
    _ensure_user(
        db,
        hospital=hospital,
        user_id="P-42",
        display_name="Patient P-42",
        role="patient",
        password=DEMO_PATIENT_PASSWORD,
        patient_id="P-42",
    )


def _ensure_user(
    db: Session,
    *,
    hospital: Hospital,
    user_id: str,
    display_name: str,
    role: str,
    password: str,
    patient_id: str | None = None,
) -> None:
    user = db.query(User).filter(User.hospital_id == hospital.id, User.user_id == user_id).first()
    if user:
        return
    db.add(
        User(
            hospital_id=hospital.id,
            user_id=user_id,
            display_name=display_name,
            role=role,
            password_hash=hash_password(password),
            patient_id=patient_id,
        )
    )
    db.commit()


def _encode_jwt(payload: dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    signing_input = ".".join([_b64_json(header), _b64_json(payload)])
    signature = hmac.new(JWT_SECRET.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64(signature)}"


def _decode_jwt(token: str) -> dict[str, Any]:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".", 2)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid token.") from exc
    signing_input = f"{header_b64}.{payload_b64}"
    expected = _b64(hmac.new(JWT_SECRET.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(signature_b64, expected):
        raise HTTPException(status_code=401, detail="Invalid token signature.")
    payload = json.loads(_b64_decode(payload_b64))
    if payload.get("iss") != JWT_ISSUER or int(payload.get("exp", 0)) < int(datetime.now(UTC).timestamp()):
        raise HTTPException(status_code=401, detail="Token expired.")
    return payload


def _b64_json(value: dict[str, Any]) -> str:
    return _b64(json.dumps(value, separators=(",", ":")).encode("utf-8"))


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)
