"""用户数据访问层：查用户、建用户、密码校验、签发/校验 JWT 并落库。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from models.grades import Course, Score, Student
from models.users import User, UserToken
from utils.security import get_hashed_password, verify_password


def _utcnow() -> datetime:
    """当前 UTC 时间（去掉 tzinfo，存 MySQL DATETIME 用）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
    result = await db.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def create_user(
    db: AsyncSession,
    username: str,
    password: str,
    role: str = "student",
    nickname: str | None = None,
    phone: str | None = None,
) -> User:
    """新建用户：密码先哈希再入库。"""
    user = User(
        username=username,
        password=get_hashed_password(password),
        role=role,
        nickname=nickname or username,
        phone=phone,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def verify_user_password(user: User, password: str) -> bool:
    return verify_password(password, user.password)


def _encode_jwt(user: User) -> tuple[str, datetime]:
    """签发 JWT，返回 (token, 过期时间)。载荷含 sub/username/role/iat/exp。"""
    settings = get_settings()
    now = _utcnow()
    expires_at = now + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "iat": int(now.replace(tzinfo=timezone.utc).timestamp()),
        "exp": int(expires_at.replace(tzinfo=timezone.utc).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_at


async def create_token(db: AsyncSession, user: User) -> str:
    """为用户签发新 token，并写入 user_token 表。

    同一用户只保留一条有效 token（对齐 FastApi1 的 upsert 风格）：
    重新登录时删掉旧记录再插入新记录，旧 token 立即失效。
    """
    token, expires_at = _encode_jwt(user)
    # 每次登录顺带清理全表已过期的令牌，过期记录不会越积越多
    await db.execute(delete(UserToken).where(UserToken.expires_at < _utcnow()))
    # 同一用户只保留一条有效 token：先删旧记录，再插新记录
    await db.execute(delete(UserToken).where(UserToken.user_id == user.id))
    db.add(UserToken(user_id=user.id, token=token, expires_at=expires_at))
    await db.commit()
    return token


async def get_user_by_token(db: AsyncSession, token: str) -> User | None:
    """校验 token 并返回对应用户；无效/过期/已吊销都返回 None。"""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        # 签名不对、格式错误、已过期都会抛这里
        return None

    result = await db.execute(select(UserToken).where(UserToken.token == token))
    record = result.scalar_one_or_none()
    if record is None:
        return None
    if record.expires_at < _utcnow():
        return None

    try:
        user_id = int(payload.get("sub", "0"))
    except (TypeError, ValueError):
        return None
    return await get_user_by_id(db, user_id)


async def update_user(db: AsyncSession, user: User, fields: dict) -> User:
    """按传入字段更新用户资料（只更新非 None 的项）。"""
    for key, value in fields.items():
        if value is not None and hasattr(user, key):
            setattr(user, key, value)
    await db.commit()
    await db.refresh(user)
    return user


# ============================================================
# 注册学生 -> 成绩系统建学号记录
# ============================================================

# 学号格式：8-12 位纯数字（与 students.sid String(12) 及前端学号约定一致）
_STUDENT_SID_RE = re.compile(r"^\d{8,12}$")


def is_student_sid(value: str | None) -> bool:
    """判断是否满足学号格式（8-12 位数字）。"""
    return bool(_STUDENT_SID_RE.fullmatch((value or "").strip()))


async def ensure_student_record(db: AsyncSession, user: User) -> bool:
    """注册学生账号后，确保其学号在 students 表中存在，返回是否新建。

    - 仅 role='student' 处理，teacher 直接跳过；
    - sid 取 username；name 取 nickname（缺省 username）；
    - 已存在同 sid 则跳过（幂等，不重复插入也不报错）；
    - username 不符合 8-12 位数字学号格式则稳妥跳过，不抛异常；
    - 复用 entities.Student，class_id 留空、status/last_seen/sort_order 用表默认值；
    - 额外为每门现有课程补一行 score=NULL 的选课记录（代表「已选未出分」），
      让成绩明细/导出也能命中该生（未出分），而不影响课程平均分（COUNT 忽略 NULL）。
    """
    if user.role != "student":
        return False

    sid = (user.username or "").strip()
    if not is_student_sid(sid):
        return False

    exists = await db.execute(select(Student.sid).where(Student.sid == sid))
    if exists.scalar_one_or_none() is not None:
        return False  # 幂等：已有学号记录

    db.add(Student(sid=sid, name=(user.nickname or user.username or sid)))
    await db.flush()

    course_ids = (await db.execute(select(Course.id))).scalars().all()
    if course_ids:
        db.add_all([Score(sid=sid, course_id=cid, score=None) for cid in course_ids])
        await db.flush()

    await db.commit()
    return True
