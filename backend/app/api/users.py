from pathlib import Path
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.auth import normalize_phone, normalize_username
from app.api.deps import get_client_ip, get_current_user, log_audit
from app.core.config import get_settings
from app.database.session import get_db
from app.models.entities import User, UserProfile
from app.schemas.auth import UserProfileResponse, UserProfileUpdate

router = APIRouter(prefix="/api/users", tags=["User Profile"])
settings = get_settings()

ALLOWED_AVATAR_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB


def _build_profile_response(user: User, profile: UserProfile) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=user.id,
        email=user.email,
        phone_number=user.phone_number,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        auth_provider=user.auth_provider,
        organization=profile.organization,
        job_title=profile.job_title,
        bio=profile.bio,
        avatar_url=profile.avatar_url,
        preferred_currency=profile.preferred_currency,
        explanation_mode=profile.explanation_mode,
        theme_preference=profile.theme_preference,
        llm_provider_override=profile.llm_provider_override,
        external_ai_consent=profile.external_ai_consent,
    )


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return _build_profile_response(current_user, profile)


@router.put("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: UserProfileUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        db.flush()

    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.email is not None:
        new_email = payload.email.lower().strip()
        if new_email != current_user.email:
            if db.query(User).filter(User.email == new_email, User.id != current_user.id).first():
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already linked to another account.")
            current_user.email = new_email
    if payload.phone_number is not None:
        raw_p = payload.phone_number.strip()
        new_phone = normalize_phone(raw_p) if raw_p else None
        if new_phone and db.query(User).filter(User.phone_number == new_phone, User.id != current_user.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone number is already linked to another account.")
        current_user.phone_number = new_phone
    if payload.username is not None:
        raw_u = payload.username.strip()
        new_user = normalize_username(raw_u) if raw_u else None
        if new_user and db.query(User).filter(User.username == new_user, User.id != current_user.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken.")
        current_user.username = new_user
    if not current_user.email and not current_user.phone_number and not current_user.username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account must retain at least one login identifier (email, phone, or username).")
    if payload.organization is not None:
        profile.organization = payload.organization.strip()
    if payload.job_title is not None:
        profile.job_title = payload.job_title.strip()
    if payload.bio is not None:
        profile.bio = payload.bio.strip()
    if payload.preferred_currency is not None:
        profile.preferred_currency = payload.preferred_currency.upper().strip()
    if payload.explanation_mode is not None:
        profile.explanation_mode = payload.explanation_mode
    if payload.theme_preference is not None:
        profile.theme_preference = payload.theme_preference
    if payload.llm_provider_override is not None:
        profile.llm_provider_override = payload.llm_provider_override or None
    if payload.external_ai_consent is not None:
        profile.external_ai_consent = payload.external_ai_consent
        current_user.ai_consent_granted = payload.external_ai_consent

    db.commit()
    db.refresh(profile)
    db.refresh(current_user)

    log_audit(
        db,
        action="user.profile_update",
        user_id=current_user.id,
        resource_type="user_profile",
        resource_id=profile.id,
        ip_address=get_client_ip(request),
    )
    return _build_profile_response(current_user, profile)


@router.post("/profile/avatar", response_model=UserProfileResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if file.content_type not in ALLOWED_AVATAR_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PNG, JPEG, and WEBP images are supported for profile avatars.",
        )
    content = await file.read()
    if len(content) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Avatar image exceeds the 2 MB size limit.",
        )

    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[file.content_type]
    avatar_dir = Path(settings.UPLOAD_DIR) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{current_user.id}_{uuid.uuid4().hex[:8]}{ext}"
    dest = avatar_dir / filename
    dest.write_bytes(content)

    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    if not profile:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
        db.flush()

    profile.avatar_url = f"/api/users/avatars/{filename}"
    db.commit()
    db.refresh(profile)
    return _build_profile_response(current_user, profile)


@router.get("/avatars/{filename}")
def get_avatar(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    avatar_dir = (Path(settings.UPLOAD_DIR) / "avatars").resolve()
    target = (avatar_dir / filename).resolve()
    if not str(target).startswith(str(avatar_dir)) or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found.")
    return FileResponse(target)

