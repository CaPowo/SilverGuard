"""Authentication & Session Lifecycle Endpoints (JWT Access + Revocable Refresh Token)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    get_current_user,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.models.entities import Community, User, UserSession
from app.schemas.auth import AuthTokenResp, LoginReq, RefreshReq, RegisterReq, UserOut

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        phone=user.phone,
        display_name=user.display_name,
        role=user.role,
        community_id=user.community_id,
        is_active=user.is_active,
        created_at=user.created_at,
    )


async def _issue_session_tokens(db: AsyncSession, user: User, client_type: str = "web") -> AuthTokenResp:
    settings = get_settings()
    access_token = create_access_token(user.id, user.role, user.username)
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
    return AuthTokenResp(
        access_token=access_token,
        refresh_token=raw_refresh,
        user=_to_user_out(user),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=AuthTokenResp)
async def register_user(req: RegisterReq, db: AsyncSession = Depends(get_db)) -> AuthTokenResp:
    username = req.username.strip()
    exists = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=400, detail="该用户名已被注册")

    phone = req.phone.strip() if req.phone else None
    if phone:
        phone_exists = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
        if phone_exists:
            raise HTTPException(status_code=400, detail="该手机号已被注册")

    comm_id = req.community_id
    if comm_id is None:
        default_comm = (await db.execute(select(Community).order_by(Community.id.asc()))).scalars().first()
        comm_id = default_comm.id if default_comm else None

    # Public registration ALWAYS enforces role='USER' (prevents privilege escalation)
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
    return await _issue_session_tokens(db, user, client_type="web")


@router.post("/login", response_model=AuthTokenResp)
async def login_user(req: LoginReq, db: AsyncSession = Depends(get_db)) -> AuthTokenResp:
    user = (await db.execute(select(User).where(User.username == req.username.strip()))).scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该账号已被停用")
    return await _issue_session_tokens(db, user, client_type=req.client_type)


@router.post("/refresh", response_model=AuthTokenResp)
async def refresh_access_token(req: RefreshReq, db: AsyncSession = Depends(get_db)) -> AuthTokenResp:
    rt_hash = sha256_hex(req.refresh_token.strip())
    session = (
        await db.execute(select(UserSession).where(UserSession.refresh_token_hash == rt_hash))
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not session or session.is_revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="刷新令牌无效或已吊销")

    exp = session.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="刷新令牌已过期，请重新登录")

    user = await db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户状态异常")

    # Rotate refresh token (revoke old session, issue new session)
    session.is_revoked = True
    await db.flush()
    return await _issue_session_tokens(db, user, client_type=session.client_type)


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
    return {"ok": True, "message": "已安全退出并吊销会话"}


@router.get("/me")
async def get_me(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"ok": True, "user": _to_user_out(current_user).model_dump(mode="json")}
