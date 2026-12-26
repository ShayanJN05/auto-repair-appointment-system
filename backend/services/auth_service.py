from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.config import settings
from backend.models.enums import UserRole
from backend.models.user import Customer, User
from backend.repositories.user_repo import UserRepository
from backend.services.security import create_access_token, hash_password, otp_manager


class AuthService:
    """Implements FR-01 / UC01: Mobile OTP Registration & Login with anti-enumeration & env guards."""

    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def request_otp(self, mobile: str) -> dict:
        code = otp_manager.generate(mobile)
        # Uniform response prevents account enumeration (no `is_registered` leak)
        resp: dict = {
            "mobile": mobile,
            "message": "در صورت معتبر بودن شماره، کد تایید پیامکی ارسال شد.",
        }
        if not settings.is_production and settings.EXPOSE_OTP_DEBUG_CODE:
            resp["otp_debug_code"] = code
        return resp

    def verify_otp(
        self,
        mobile: str,
        otp_code: str,
        full_name: str | None = None,
        address: str | None = None,
    ) -> tuple[str, User]:
        if not otp_manager.verify(mobile, otp_code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="کد تایید اشتباه یا منقضی شده است.",
            )
        user = self.repo.get_by_mobile(mobile)
        if not user:
            if not full_name:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="برای ثبت‌نام اولیه، وارد کردن نام و نام خانوادگی الزامی است.",
                )
            user = Customer(
                full_name=full_name.strip(),
                mobile=mobile,
                password_hash=hash_password(otp_code),
                address=address,
            )
            user = self.repo.add(user)

        token = create_access_token(user.user_id, user.role)
        return token, user

    def demo_login(self, role: UserRole) -> tuple[str, User]:
        if settings.is_production or not settings.ALLOW_DEMO_LOGIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="ورود نمایشی در محیط عملیاتی غیرفعال است.",
            )
        user = self.repo.get_first_by_role(role)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="کاربر نمونه برای این نقش یافت نشد.")
        token = create_access_token(user.user_id, user.role)
        return token, user
