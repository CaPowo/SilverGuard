"""Authentication, User & Community Schemas (v1)."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    phone: str | None = None
    display_name: str
    avatar_data: str = ""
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


class PasswordChangeReq(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class AvatarUpdateReq(BaseModel):
    avatar_data: str = Field(default="", max_length=320000)
