"""用户路由：注册、登录、查当前用户、改资料。路径与 FastApi1 对齐：/api/user/*。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_conf import get_db
from crud import users as users_crud
from models.users import User
from schemas.users import (
    LoginRequest,
    UserAuthResponse,
    UserInfoResponse,
    UserRequest,
    UserUpdateRequest,
)
from utils.auth import get_current_user
from utils.response import error_response, success_response

router = APIRouter(prefix="/api/user", tags=["user"])


@router.post("/register", summary="用户注册")
async def register(payload: UserRequest, db: AsyncSession = Depends(get_db)):
    """注册：查重 -> 建用户（密码哈希）-> 签发 token -> 返回 token + 用户信息。"""
    existing = await users_crud.get_user_by_username(db, payload.username)
    if existing is not None:
        return error_response("用户名已存在", code=400)

    user = await users_crud.create_user(
        db,
        username=payload.username,
        password=payload.password,
        role=payload.role,
        nickname=payload.nickname,
        phone=payload.phone,
    )

    # 注册学生时同步在成绩系统 students 表建学号记录（教师不建）；失败不阻断注册
    try:
        await users_crud.ensure_student_record(db, user)
    except Exception:
        await db.rollback()

    token = await users_crud.create_token(db, user)
    data = UserAuthResponse(token=token, user_info=UserInfoResponse.model_validate(user))
    return success_response("注册成功", data)


@router.post("/login", summary="用户登录")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    """登录：查用户 -> 校验密码哈希 -> 签发 token -> 返回 token + 用户信息。"""
    user = await users_crud.get_user_by_username(db, payload.username)
    if user is None or not await users_crud.verify_user_password(user, payload.password):
        return error_response("用户名或密码错误", code=400)

    token = await users_crud.create_token(db, user)
    data = UserAuthResponse(token=token, user_info=UserInfoResponse.model_validate(user))
    return success_response("登录成功", data)


@router.get("/info", summary="获取当前登录用户")
async def info(current_user: User = Depends(get_current_user)):
    """需要携带 Authorization 头；返回当前 token 对应的用户信息。"""
    return success_response("获取成功", UserInfoResponse.model_validate(current_user))


@router.put("/update", summary="更新当前用户资料")
async def update(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await users_crud.update_user(db, current_user, payload.model_dump(exclude_unset=True))
    return success_response("更新成功", UserInfoResponse.model_validate(user))
