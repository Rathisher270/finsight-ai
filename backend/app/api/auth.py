from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import re
import secrets
import smtplib
from typing import List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Request, status
import httpx
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, log_audit
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_dependency
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_reset_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.database.session import get_db
from app.models.entities import LoginOtpCode, PasswordResetToken, User, UserProfile, UserSession, new_uuid
from app.schemas.auth import (
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    OtpRequest,
    OtpVerifyRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    TokenResponse,
    UserSummary,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"], dependencies=[Depends(rate_limit_dependency)])
settings = get_settings()

PHONE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.]{2,31}$")


def normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[\s\-().]", "", raw.strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if not PHONE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid phone number format. Use digits with optional country code (e.g., +919876543210 or 9876543210).",
        )
    return cleaned


def normalize_username(raw: str) -> str:
    cleaned = raw.strip().lstrip("@").lower()
    if not USERNAME_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must be 3–32 characters using letters, numbers, underscores, or dots.",
        )
    return cleaned


def _detect_identifier(raw: str) -> Tuple[str, str]:
    """Classifies a login/lookup identifier as ('email' | 'phone' | 'username', normalized_value)."""
    val = raw.strip()
    if "@" in val and "." in val.split("@", 1)[-1]:
        return "email", val.lower()
    digits_only = re.sub(r"[\s\-().]", "", val)
    if PHONE_RE.match(digits_only):
        return "phone", normalize_phone(val)
    return "username", normalize_username(val)


def _find_user_by_identifier(db: Session, raw: str) -> Tuple[Optional[User], str, str]:
    kind, norm = _detect_identifier(raw)
    if kind == "email":
        user = db.query(User).filter(User.email == norm).first()
    elif kind == "phone":
        user = db.query(User).filter(User.phone_number == norm).first()
    else:
        user = db.query(User).filter(User.username == norm).first()
    return user, kind, norm


def _issue_session_tokens(db: Session, user: User, request: Request) -> TokenResponse:
    session_id = new_uuid()
    refresh_token = create_refresh_token(subject=user.id, session_id=session_id)
    access_token = create_access_token(subject=user.id, role=user.role, session_id=session_id)

    session = UserSession(
        id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        user_agent=request.headers.get("user-agent", "")[:300],
        ip_address=get_client_ip(request),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserSummary.model_validate(user),
    )


def _deliver_otp(channel: str, destination: str, code: str) -> bool:
    if channel == "phone" and settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER:
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                    data={
                        "From": settings.TWILIO_FROM_NUMBER,
                        "To": destination,
                        "Body": f"Your FinSight AI verification code is {code}. It expires in 10 minutes.",
                    },
                )
                return 200 <= resp.status_code < 300
        except Exception:
            return False

    if channel == "email" and settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        try:
            msg = EmailMessage()
            msg["Subject"] = "Your FinSight AI Login Code"
            msg["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USER
            msg["To"] = destination
            msg.set_content(f"Your FinSight AI one-time login code is: {code}\n\nThis code expires in 10 minutes.")
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return True
        except Exception:
            return False

    return False


@router.get("/methods")
def get_auth_methods():
    """Returns enabled authentication methods for dynamic frontend rendering."""
    sms_configured = bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER)
    email_otp_configured = bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)
    return {
        "password_identifiers": ["email", "phone_number", "username"],
        "otp_login": {
            "enabled": settings.APP_ENV == "development" or sms_configured or email_otp_configured,
            "sms_configured": sms_configured,
            "email_configured": email_otp_configured,
            "dev_preview_mode": settings.APP_ENV == "development",
        },
        "google_oauth": {
            "enabled": bool(settings.GOOGLE_CLIENT_ID),
            "client_id": settings.GOOGLE_CLIENT_ID or None,
        },
    }


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip() if payload.email else None
    phone = normalize_phone(payload.phone_number) if (payload.phone_number and payload.phone_number.strip()) else None
    username = normalize_username(payload.username) if (payload.username and payload.username.strip()) else None

    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )
    if phone and db.query(User).filter(User.phone_number == phone).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone number already exists.",
        )
    if username and db.query(User).filter(User.username == username).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This username is already taken.",
        )

    role = payload.role or "standard"
    if role == "admin":
        # Prevent arbitrary public self-registration as admin unless first user
        if db.query(User).count() > 0:
            role = "standard"

    user = User(
        id=new_uuid(),
        email=email,
        phone_number=phone,
        username=username,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=role,
        is_active=True,
        ai_consent_granted=payload.ai_consent_granted,
        auth_provider="local",
    )
    db.add(user)
    db.flush()

    db.add(UserProfile(user_id=user.id, external_ai_consent=payload.ai_consent_granted))
    tokens = _issue_session_tokens(db, user, request)

    log_audit(
        db,
        action="auth.register",
        user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=get_client_ip(request),
        details={"methods": [k for k, v in [("email", email), ("phone", phone), ("username", username)] if v]},
    )
    return tokens


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    raw_ident = (payload.identifier or str(payload.email or "")).strip()
    user, kind, norm = _find_user_by_identifier(db, raw_ident)

    if not user or not verify_password(payload.password, user.hashed_password):
        log_audit(
            db,
            action="auth.login_failed",
            ip_address=get_client_ip(request),
            details={"identifier_type": kind, "identifier": norm},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is deactivated.",
        )

    tokens = _issue_session_tokens(db, user, request)
    log_audit(
        db,
        action="auth.login",
        user_id=user.id,
        resource_type="session",
        ip_address=get_client_ip(request),
        details={"method": f"{kind}_password"},
    )
    return tokens


@router.post("/otp/request")
def request_otp(payload: OtpRequest, request: Request, db: Session = Depends(get_db)):
    user, kind, norm = _find_user_by_identifier(db, payload.identifier)
    if kind not in {"email", "phone"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="OTP sign-in requires a registered email address or phone number.",
        )

    code = f"{secrets.randbelow(1_000_000):06d}"
    delivered = False
    if user and user.is_active:
        delivered = _deliver_otp(kind, norm, code)
        if not delivered and settings.APP_ENV != "development":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"OTP delivery via {kind} is not configured on this server. Please sign in with password or configure SMTP/Twilio.",
            )
        # Invalidate previous unused codes for this user
        db.query(LoginOtpCode).filter(
            LoginOtpCode.user_id == user.id,
            LoginOtpCode.used.is_(False),
        ).update({"used": True})

        db.add(
            LoginOtpCode(
                user_id=user.id,
                channel=kind,
                destination=norm,
                code_hash=hash_token(code),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            )
        )
        db.commit()
        log_audit(
            db,
            action="auth.otp_request",
            user_id=user.id,
            ip_address=get_client_ip(request),
            details={"channel": kind, "delivered": delivered},
        )
    elif settings.APP_ENV != "development":
        # Check provider config before responding
        has_provider = (
            (kind == "phone" and bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER))
            or (kind == "email" and bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD))
        )
        if not has_provider:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"OTP delivery via {kind} is not configured on this server. Please sign in with password.",
            )

    res = {
        "message": f"If an active account matches that {kind}, a 6-digit verification code has been issued.",
        "channel": kind,
    }
    if settings.APP_ENV == "development" and user and user.is_active:
        res["dev_otp"] = code
    return res


@router.post("/otp/verify", response_model=TokenResponse)
def verify_otp(payload: OtpVerifyRequest, request: Request, db: Session = Depends(get_db)):
    user, kind, _ = _find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired verification code.")

    entry = (
        db.query(LoginOtpCode)
        .filter(LoginOtpCode.user_id == user.id, LoginOtpCode.used.is_(False))
        .order_by(LoginOtpCode.created_at.desc())
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No active verification code found. Request a new code.")

    exp = entry.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        entry.used = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Verification code has expired.")

    if entry.attempts >= 5:
        entry.used = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many incorrect code attempts. Request a new code.")

    if entry.code_hash != hash_token(payload.code):
        entry.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid verification code.")

    entry.used = True
    tokens = _issue_session_tokens(db, user, request)
    log_audit(
        db,
        action="auth.login",
        user_id=user.id,
        ip_address=get_client_ip(request),
        details={"method": f"{kind}_otp"},
    )
    return tokens


@router.post("/google", response_model=TokenResponse)
def google_oauth_login(payload: GoogleAuthRequest, request: Request, db: Session = Depends(get_db)):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server (GOOGLE_CLIENT_ID missing).",
        )

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": payload.id_token},
            )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Unable to verify Google token: {exc}") from exc

    if resp.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google ID token.")

    info = resp.json()
    if info.get("aud") != settings.GOOGLE_CLIENT_ID or info.get("email_verified") not in {True, "true"}:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google token audience or email verification mismatch.")

    email = str(info.get("email", "")).lower().strip()
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account did not return an email address.")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        full_name = (info.get("name") or email.split("@")[0])[:150]
        user = User(
            id=new_uuid(),
            email=email,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            full_name=full_name,
            role="analyst",
            is_active=True,
            ai_consent_granted=payload.ai_consent_granted,
            auth_provider="google",
        )
        db.add(user)
        db.flush()
        db.add(UserProfile(user_id=user.id, external_ai_consent=payload.ai_consent_granted))

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This user account is deactivated.")

    tokens = _issue_session_tokens(db, user, request)
    log_audit(db, action="auth.login", user_id=user.id, ip_address=get_client_ip(request), details={"method": "google_oauth"})
    return tokens


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    decoded = decode_token(payload.refresh_token)
    if not decoded or decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    user_id = decoded.get("sub")
    session_id = decoded.get("sid")
    session = (
        db.query(UserSession)
        .filter(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.is_revoked.is_(False),
        )
        .first()
    )
    if not session or session.refresh_token_hash != hash_token(payload.refresh_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session is invalid or revoked.")

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        session.is_revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session has expired.")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")

    new_refresh = create_refresh_token(subject=user.id, session_id=session.id)
    new_access = create_access_token(subject=user.id, role=user.role, session_id=session.id)
    session.refresh_token_hash = hash_token(new_refresh)
    session.last_active_at = datetime.now(timezone.utc)
    db.commit()

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserSummary.model_validate(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_header = request.headers.get("authorization", "")
    token = auth_header.replace("Bearer ", "").strip()
    decoded = decode_token(token)
    if decoded and decoded.get("sid"):
        session = (
            db.query(UserSession)
            .filter(UserSession.id == decoded["sid"], UserSession.user_id == current_user.id)
            .first()
        )
        if session:
            session.is_revoked = True
            db.commit()

    log_audit(
        db,
        action="auth.logout",
        user_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    raw_ident = (payload.identifier or str(payload.email or "")).strip()
    user, _, _ = _find_user_by_identifier(db, raw_ident)
    raw_token = None
    if user:
        raw_token = generate_reset_token()
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        db.add(reset_entry)
        db.commit()
        log_audit(
            db,
            action="auth.forgot_password",
            user_id=user.id,
            ip_address=get_client_ip(request),
        )

    response = {
        "message": "If an account matching that identifier exists, password reset instructions have been generated.",
    }
    if settings.APP_ENV == "development" and raw_token:
        response["dev_reset_token"] = raw_token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    token_h = hash_token(payload.token)
    entry = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_h, PasswordResetToken.used.is_(False))
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    exp = entry.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == entry.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.hashed_password = hash_password(payload.new_password)
    entry.used = True
    # Revoke active sessions on password reset
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    db.commit()

    log_audit(db, action="auth.reset_password", user_id=user.id, ip_address=get_client_ip(request))
    return {"message": "Password has been reset successfully. Please log in with your new password."}


@router.get("/sessions", response_model=List[SessionOut])
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id)
        .order_by(UserSession.created_at.desc())
        .limit(20)
        .all()
    )


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    session.is_revoked = True
    db.commit()
    return {"message": "Session revoked."}
