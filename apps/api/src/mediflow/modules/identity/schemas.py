"""Request and response schemas for staff auth (IAM-01, IAM-02, IAM-05, IAM-06)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InviteAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    password: str


class InviteAcceptResponse(BaseModel):
    secret: str
    otpauth_uri: str


class InviteVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    code: str


class InviteVerifyResponse(BaseModel):
    recovery_codes: list[str]


class SignInRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    code: str | None = Field(default=None, max_length=6)
    recovery_code: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _exactly_one_second_factor(self) -> SignInRequest:
        if (self.code is None) == (self.recovery_code is None):
            raise ValueError("Provide exactly one of code or recovery_code")
        return self


class SignInResponse(BaseModel):
    email: str
    csrf_token: str


class MeResponse(BaseModel):
    email: str
    csrf_token: str


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(max_length=128)
    password: str = Field(max_length=256)
