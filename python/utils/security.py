"""密码哈希与校验（bcrypt），与 FastApi1 的 utils/security.py 对齐。

只做两件事：把明文密码变成不可逆的哈希；登录时把明文和哈希比对。
数据库里永远只存哈希，绝不存明文。
"""

from __future__ import annotations

from passlib.context import CryptContext

# bcrypt 是业界常用的慢哈希，自带随机盐；deprecated="auto" 方便以后平滑升级算法
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_hashed_password(password: str) -> str:
    """把明文密码哈希后返回，存进数据库的就是它。"""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """校验明文密码和数据库里的哈希是否匹配。"""
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except (ValueError, TypeError):
        # 哈希格式损坏之类的异常一律视为校验失败，不让它冒泡成 500
        return False
