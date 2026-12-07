"""登录态校验：从请求头 Authorization 取出 JWT，验签、验过期并查出用户。"""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_conf import get_db
from crud import users as users_crud
from models.users import User


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> User:
    """FastAPI 依赖：需要登录的接口在参数里写 current = Depends(get_current_user)。

    校验规则（与 FastApi1 的 get_current_user 一致，但 token 是 JWT）：
      1. 必须有 Authorization 头，形如 "Bearer <token>" 或直接 "<token>"；
      2. JWT 必须签名正确且未过期；
      3. 数据库 user_token 里必须有这条记录（支持服务端吊销 / 重新登录后旧 token 失效）。
    任何一步不满足都返回 401。
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="未登录：缺少 Authorization 请求头")

    token = authorization.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="未登录：Token 为空")

    user = await users_crud.get_user_by_token(db, token)
    if user is None:
        raise HTTPException(status_code=401, detail="Token 无效或已过期")
    return user
