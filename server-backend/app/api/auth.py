"""Authentication & Session Lifecycle Endpoints (/api/v1/auth) with Brute-Force Protection."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.responses import ApiError, ok_response
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    get_current_user,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.core.ttl_store import get_ttl_store
from app.models.entities import Community, User, UserSession
from app.schemas.auth import LoginReq, PasswordChangeReq, RefreshReq, RegisterReq, UserOut
from app.services.policy_store import get_policy

router = APIRouter(prefix="/api/v1/auth", tags=["Public · Authentication"])


def _user_dict(user: User) -> dict[str, Any]:
    return UserOut(
        id=user.id,
        username=user.username,
        phone=user.phone,
        display_name=user.display_name,
        role=user.role,
        community_id=user.community_id,
        is_active=user.is_active,
        created_at=user.created_at,
    ).model_dump(mode="json")


async def _issue_session_tokens(db: AsyncSession, user: User, client_type: str = "web") -> dict[str, Any]:
    settings = get_settings()
    access_token, expires_in = create_access_token(user.id, user.role, user.username)
    raw_refresh, refresh_hash = generate_refresh_token()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_expire_days)

    db.add(
        UserSession(
            user_id=user.id,
            refresh_token_hash=refresh_hash,
            client_type=client_type,
            is_revoked=False,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _user_dict(user),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_user(req: RegisterReq, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    username = req.username.strip()
    if (await db.execute(select(User).where(User.username == username))).scalar_one_or_none():
        raise ApiError(400, "BAD_REQUEST", "该用户名已被注册")

    phone = req.phone.strip() if req.phone else None
    if phone and (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none():
        raise ApiError(400, "BAD_REQUEST", "该手机号已被注册")

    comm_id = req.community_id
    if comm_id is None:
        default_comm = (await db.execute(select(Community).order_by(Community.id.asc()))).scalars().first()
        comm_id = default_comm.id if default_comm else None

    # Public registration ALWAYS enforces role='USER'
    user = User(
        username=username,
        phone=phone,
        password_hash=hash_password(req.password),
        display_name=req.display_name.strip(),
        role="USER",
        community_id=comm_id,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return ok_response(await _issue_session_tokens(db, user, client_type="web"), message="注册成功")


@router.post("/login")
async def login_user(req: LoginReq, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    policy = get_policy()
    ttl_store = get_ttl_store()
    username = req.username.strip()

    locked, retry_after = await ttl_store.check_login_locked(username, int(policy["login_max_attempts"]))
    if locked:
        raise ApiError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "AUTH_LOGIN_LOCKED",
            f"连续登录失败次数过多，账号已临时锁定 {retry_after} 秒",
            data={"retry_after_seconds": retry_after},
        )

    user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        fails, rem = await ttl_store.record_login_failure(username, int(policy["login_lock_seconds"]))
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "AUTH_INVALID_CREDENTIALS",
            "用户名或密码错误",
            data={"failed_attempts": fails, "lock_remaining_seconds": rem},
        )
    if not user.is_active:
        raise ApiError(status.HTTP_403_FORBIDDEN, "AUTH_USER_DISABLED", "该账号已被停用")

    await ttl_store.clear_login_failures(username)
    return ok_response(await _issue_session_tokens(db, user, client_type=req.client_type))


@router.post("/refresh")
async def refresh_access_token(req: RefreshReq, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rt_hash = sha256_hex(req.refresh_token.strip())
    session = (
        await db.execute(select(UserSession).where(UserSession.refresh_token_hash == rt_hash))
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not session or session.is_revoked:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_REFRESH_INVALID", "刷新令牌无效或已吊销")

    exp = session.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_REFRESH_INVALID", "刷新令牌已过期，请重新登录")

    user = await db.get(User, session.user_id)
    if not user or not user.is_active:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_REFRESH_INVALID", "用户状态异常")

    session.is_revoked = True
    await db.flush()
    return ok_response(await _issue_session_tokens(db, user, client_type=session.client_type))


@router.post("/logout")
async def logout_user(
    req: RefreshReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rt_hash = sha256_hex(req.refresh_token.strip())
    session = (
        await db.execute(
            select(UserSession).where(
                UserSession.refresh_token_hash == rt_hash,
                UserSession.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if session:
        session.is_revoked = True
        await db.flush()
    return ok_response({"revoked": True}, message="已安全退出并吊销会话")


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return ok_response({"user": _user_dict(current_user)})


@router.patch("/password")
async def change_password(
    req: PasswordChangeReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not verify_password(req.old_password, current_user.password_hash):
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "AUTH_INVALID_CREDENTIALS", "原密码不正确")
    current_user.password_hash = hash_password(req.new_password)
    # Revoke all existing sessions to force re-auth on other terminals
    await db.execute(
        update(UserSession).where(UserSession.user_id == current_user.id).values(is_revoked=True)
    )
    await db.flush()
    return ok_response({"updated": True}, message="密码修改成功，旧登录会话已全部吊销")
