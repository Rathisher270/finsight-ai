from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Optional
from datetime import datetime


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    role: Optional[str] = Field(default="standard", pattern="^(standard|analyst|admin)$")
    ai_consent_granted: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserSummary"


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    ai_consent_granted: bool
    created_at: datetime


class UserProfileResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    organization: Optional[str] = None
    job_title: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    preferred_currency: str = "USD"
    explanation_mode: str = "professional"
    theme_preference: str = "dark"
    llm_provider_override: Optional[str] = None
    external_ai_consent: bool = False


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    organization: Optional[str] = Field(default=None, max_length=150)
    job_title: Optional[str] = Field(default=None, max_length=120)
    bio: Optional[str] = Field(default=None, max_length=1000)
    preferred_currency: Optional[str] = Field(default=None, max_length=10)
    explanation_mode: Optional[str] = Field(default=None, pattern="^(simple|professional)$")
    theme_preference: Optional[str] = Field(default=None, pattern="^(dark|light)$")
    llm_provider_override: Optional[str] = Field(default=None, max_length=40)
    external_ai_consent: Optional[bool] = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_agent: Optional[str]
    ip_address: Optional[str]
    is_revoked: bool
    created_at: datetime
    last_active_at: datetime
    expires_at: datetime
