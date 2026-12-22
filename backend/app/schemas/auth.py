from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


class RegisterRequest(BaseModel):
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = Field(default=None, min_length=7, max_length=32)
    username: Optional[str] = Field(default=None, min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    role: Optional[str] = Field(default="standard", pattern="^(standard|analyst|admin)$")
    ai_consent_granted: bool = False

    @model_validator(mode="after")
    def require_at_least_one_identifier(self):
        if not self.email and not (self.phone_number and self.phone_number.strip()) and not (self.username and self.username.strip()):
            raise ValueError("Provide at least one of: email, phone_number, or username.")
        return self


class LoginRequest(BaseModel):
    identifier: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    password: str = Field(..., min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_identifier_or_email(self):
        if not (self.identifier and self.identifier.strip()) and not self.email:
            raise ValueError("Provide identifier (email, phone number, or username) or email.")
        return self


class OtpRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)


class OtpVerifyRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(..., min_length=10)
    ai_consent_granted: bool = False


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    identifier: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[EmailStr] = None

    @model_validator(mode="after")
    def require_identifier_or_email(self):
        if not (self.identifier and self.identifier.strip()) and not self.email:
            raise ValueError("Provide email, phone number, or username.")
        return self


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
    email: Optional[str] = None
    phone_number: Optional[str] = None
    username: Optional[str] = None
    full_name: str
    role: str
    is_active: bool
    ai_consent_granted: bool
    auth_provider: str = "local"
    created_at: datetime


class UserProfileResponse(BaseModel):
    user_id: str
    email: Optional[str] = None
    phone_number: Optional[str] = None
    username: Optional[str] = None
    full_name: str
    role: str
    auth_provider: str = "local"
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
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = Field(default=None, max_length=32)
    username: Optional[str] = Field(default=None, max_length=64)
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
