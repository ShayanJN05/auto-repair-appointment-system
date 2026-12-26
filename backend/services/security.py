import hashlib
import hmac
import os
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models.enums import UserRole
from backend.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """One-way salted PBKDF2-HMAC-SHA256 password hashing (NFR-03)."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, dk = stored_hash.split("$", 1)
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(dk, check)


def create_access_token(user_id: int, role: UserRole) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توکن احراز هویت نامعتبر یا منقضی شده است.",
        ) from exc


@dataclass
class _OTPEntry:
    code: str
    expires_at: datetime
    last_sent_at: datetime
    failed_attempts: int = 0
    locked_until: datetime | None = None


class OTPManager:
    """
    Thread-safe OTP store with:
    - 5-minute TTL
    - Resend cooldown rate limit (429 Too Many Requests)
    - Max failed verification attempts + temporary lockout (429 Too Many Requests)
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._store: dict[str, _OTPEntry] = {}

    def reset(self) -> None:
        with self._lock:
            self._store.clear()

    def generate(self, mobile: str) -> str:
        now = datetime.now(timezone.utc)
        with self._lock:
            entry = self._store.get(mobile)
            if entry:
                if entry.locked_until and now < entry.locked_until:
                    remaining = int((entry.locked_until - now).total_seconds())
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"حساب موقتاً قفل شده است. لطفاً {remaining} ثانیه دیگر تلاش کنید.",
                    )
                cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
                if now - entry.last_sent_at < cooldown:
                    wait = int((cooldown - (now - entry.last_sent_at)).total_seconds())
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"لطفاً پیش از درخواست مجدد کد، {wait} ثانیه صبر کنید.",
                    )

            code = f"{secrets.randbelow(900000) + 100000}"
            self._store[mobile] = _OTPEntry(
                code=code,
                expires_at=now + timedelta(minutes=5),
                last_sent_at=now,
                failed_attempts=0,
                locked_until=None,
            )
            return code

    def verify(self, mobile: str, code: str) -> bool:
        now = datetime.now(timezone.utc)
        with self._lock:
            entry = self._store.get(mobile)
            if not entry:
                return False

            if entry.locked_until and now < entry.locked_until:
                remaining = int((entry.locked_until - now).total_seconds())
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"تعداد تلاش ناموفق بیش از حد مجاز است. لطفاً {remaining} ثانیه دیگر تلاش کنید.",
                )

            if now > entry.expires_at:
                self._store.pop(mobile, None)
                return False

            if hmac.compare_digest(entry.code, code):
                self._store.pop(mobile, None)
                return True

            entry.failed_attempts += 1
            if entry.failed_attempts >= settings.OTP_MAX_ATTEMPTS:
                entry.locked_until = now + timedelta(seconds=settings.OTP_LOCKOUT_SECONDS)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="به دلیل تلاش‌های ناموفق متعدد، درخواست کد برای این شماره موقتاً قفل شد.",
                )
            return False


otp_manager = OTPManager()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ابتدا وارد سیستم شوید.",
        )
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ساختار توکن احراز هویت نامعتبر است.",
        ) from exc

    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="کاربر یافت نشد.")
    return user


def require_roles(*allowed_roles: UserRole):
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="شما دسترسی لازم برای این عملیات را ندارید.",
            )
        return current_user

    return _checker
