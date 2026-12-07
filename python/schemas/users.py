"""用户相关的请求/响应模型，字段与 FastApi1 的 schemas/users.py 对齐。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class UserRequest(BaseModel):
    """注册请求体。"""

    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)
    # 领域适配：本项目的账号分学生/教师两种角色
    role: str = Field(default="student", pattern="^(student|teacher)$")
    nickname: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=20)


class LoginRequest(BaseModel):
    """登录请求体。"""

    username: str
    password: str


class UserInfoBase(BaseModel):
    id: int
    username: str
    nickname: str | None = None
    avatar: str | None = None
    gender: str | None = None
    bio: str | None = None
    phone: str | None = None
    role: str | None = None


class UserInfoResponse(UserInfoBase):
    """返回给前端的用户信息（不含密码）。"""

    model_config = ConfigDict(from_attributes=True)


class UserAuthResponse(BaseModel):
    """注册/登录成功后的返回：token + 用户信息。user_info 序列化成 userInfo。"""

    model_config = ConfigDict(populate_by_name=True)

    token: str
    user_info: UserInfoResponse = Field(..., alias="userInfo")


class UserUpdateRequest(BaseModel):
    """更新资料请求体，字段都可选，只改传了的字段。"""

    nickname: str | None = Field(default=None, max_length=50)
    avatar: str | None = Field(default=None, max_length=255)
    gender: str | None = Field(default=None, pattern="^(male|female|unknown)$")
    bio: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=20)
