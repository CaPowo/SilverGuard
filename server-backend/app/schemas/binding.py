"""Guardian Binding & Remote Command Schemas (v1)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class BindDeviceReq(BaseModel):
    bind_code: str = Field(..., min_length=6, max_length=6, pattern="^[0-9]{6}$")
    relation_label: str = Field(default="长辈手机", min_length=1, max_length=64)


class UpdateBindingReq(BaseModel):
    relation_label: str = Field(..., min_length=1, max_length=64)


class RemoteCommandDispatchReq(BaseModel):
    command_type: str = Field(..., pattern="^(VOICE_WARN|BLOCK_APP|TRUST_APP|TRIGGER_SCAN)$")
    target_package: str = ""
    target_app_name: str = ""
    message: str = ""
