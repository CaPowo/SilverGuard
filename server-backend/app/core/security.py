"""
Authentication, Password Hashing, JWT Access/Refresh Tokens, Device Token Auth & Strict RBAC Dependencies.
Uses standardized ApiError codes defined in docs/04.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.responses import ApiError
from app.models.entities import DeviceBinding, ElderDevice, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(raw_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(raw_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_device_token() -> tuple[str, str]:
    raw = "sg_dev_" + secrets.token_urlsafe(32)
    return raw, sha256_hex(raw)


def generate_refresh_token() -> tuple[str, str]:
    raw = "sg_rt_" + secrets.token_urlsafe(40)
    return raw, sha256_hex(raw)


def create_access_token(user_id: uuid.UUID, role: str, username: str) -> tuple[str, int]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_in = settings.jwt_access_expire_minutes * 60
    payload = {
        "sub": str(user_id),
        "role": role,
        "username": username,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm), expires_in


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_INVALID", "令牌类型无效")
        return payload
    except jwt.ExpiredSignatureError:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_EXPIRED", "登录状态已过期，请刷新令牌或重新登录")
    except jwt.InvalidTokenError:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_INVALID", "无效的认证令牌")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_MISSING", "缺少 Bearer 认证令牌")
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_INVALID", "令牌用户标识无效")

    user = await db.get(User, user_id)
    if not user:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_TOKEN_INVALID", "用户不存在")
    if not user.is_active:
        raise ApiError(status.HTTP_403_FORBIDDEN, "AUTH_USER_DISABLED", "该账号已被停用")
    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "ADMIN":
        raise ApiError(status.HTTP_403_FORBIDDEN, "RBAC_ADMIN_REQUIRED", "仅全局管理员可访问该社区情报与治理接口")
    return current_user


async def get_current_device(
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: AsyncSession = Depends(get_db),
) -> ElderDevice:
    if not x_device_id or not x_device_token:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "DEVICE_AUTH_FAILED", "缺少长辈端设备认证头 (X-Device-Id / X-Device-Token)")
    try:
        dev_uuid = uuid.UUID(x_device_id.strip())
    except Exception:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "DEVICE_AUTH_FAILED", "设备 ID 格式非法")

    device = await db.get(ElderDevice, dev_uuid)
    if not device or not hmac.compare_digest(device.device_token_hash, sha256_hex(x_device_token.strip())):
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "DEVICE_AUTH_FAILED", "设备未注册或设备凭证无效")
    return device


async def verify_device_access(
    user: User,
    device_id: uuid.UUID,
    db: AsyncSession,
    allow_admin: bool = True,
) -> ElderDevice:
    device = await db.get(ElderDevice, device_id)
    if not device:
        raise ApiError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "目标长辈设备不存在")

    if allow_admin and user.role == "ADMIN":
        return device

    binding = (
        await db.execute(
            select(DeviceBinding).where(
                and_(
                    DeviceBinding.user_id == user.id,
                    DeviceBinding.device_id == device_id,
                    DeviceBinding.status == "ACTIVE",
                )
            )
        )
    ).scalar_one_or_none()
    if not binding:
        raise ApiError(status.HTTP_403_FORBIDDEN, "RBAC_DEVICE_FORBIDDEN", "无权访问或操作未绑定的长辈设备")
    return device
