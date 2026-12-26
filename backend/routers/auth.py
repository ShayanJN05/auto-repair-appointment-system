from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.dto import DemoLoginRequest, OTPRequest, OTPVerifyRequest, TokenResponse, UserOut
from backend.services.auth_service import AuthService
from backend.services.security import get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication (FR-01)"])


@router.post("/request-otp")
def request_otp(payload: OTPRequest, db: Session = Depends(get_db)):
    return AuthService(db).request_otp(payload.mobile)


@router.post("/verify-otp", response_model=TokenResponse)
def verify_otp(payload: OTPVerifyRequest, db: Session = Depends(get_db)):
    token, user = AuthService(db).verify_otp(
        mobile=payload.mobile,
        otp_code=payload.otp_code,
        full_name=payload.full_name,
        address=payload.address,
    )
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/demo-login", response_model=TokenResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    """Quick role-switching endpoint for demo/evaluation."""
    token, user = AuthService(db).demo_login(payload.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)
