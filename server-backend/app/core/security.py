"""
Authentication, Password Hashing, JWT Access/Refresh Tokens, Device Token Auth, and RBAC Dependencies.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.models.entities import DeviceBinding, ElderDevice, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(raw_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(raw_password.encode("utf-8"), salt).decode("utf-8")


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


def create_access_token(user_id: uuid.UUID, role: str, username: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "username": username,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_access_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌类型无效")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Bearer 认证令牌")
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌用户标识无效")

    user = await db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已停用")
    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅全局管理员可访问该社区情报与治理接口")
    return current_user


async def get_current_device(
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    db: AsyncSession = Depends(get_db),
) -> ElderDevice:
    if not x_device_id or not x_device_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少长辈端设备认证头 (X-Device-Id / X-Device-Token)")
    try:
        dev_uuid = uuid.UUID(x_device_id.strip())
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="设备 ID 格式非法")

    device = await db.get(ElderDevice, dev_uuid)
    if not device:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="设备未注册")

    expected_hash = device.device_token_hash
    actual_hash = sha256_hex(x_device_token.strip())
    if not hmac.compare_digest(expected_hash, actual_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="设备凭证无效")
    return device


async def verify_device_access(
    user: User,
    device_id: uuid.UUID,
    db: AsyncSession,
    allow_admin: bool = True,
) -> ElderDevice:
    """Enforces row-level multi-user RBAC isolation: USER can ONLY access devices bound in device_bindings."""
    device = await db.get(ElderDevice, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标长辈设备不存在")

    if allow_admin and user.role == "ADMIN":
        return device

    stmt = select(DeviceBinding).where(
        and_(
            DeviceBinding.user_id == user.id,
            DeviceBinding.device_id == device_id,
            DeviceBinding.status == "ACTIVE",
        )
    )
    res = await db.execute(stmt)
    binding = res.scalar_one_or_none()
    if not binding:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问或操作未绑定的长辈设备",
        )
    return device
