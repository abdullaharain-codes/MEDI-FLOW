"""Request and response schemas for staff invite onboarding (IAM-01, IAM-02)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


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
