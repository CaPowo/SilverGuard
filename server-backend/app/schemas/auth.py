"""Authentication, User & Community Schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CommunityOut(BaseModel):
    id: int
    code: str
    name: str
    city: str
    district: str


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    phone: str | None = None
    display_name: str
    role: str
    community_id: int | None = None
    is_active: bool
    created_at: datetime


class RegisterReq(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    community_id: int | None = None


class LoginReq(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)
    client_type: str = Field(default="web", pattern="^(web|android)$")


class RefreshReq(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class AuthTokenResp(BaseModel):
    ok: bool = True
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut
