"""ORM 模型：7 张表和数据库一一对应。

和 SQLite 版（dataclass + from_row）的区别：
  - 一个类就是一张表，类属性就是列，SQLAlchemy 负责把查询结果变成对象；
  - 不用自己写 from_row / 拼 INSERT，读写都是操作对象；
  - 外键用 ForeignKey(...) 声明，ondelete 写法和 SQL 里一样。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config.db_conf import Base


class Meta(Base):
    """设置表：最后更新时间、校名、结构版本这类杂项。"""

    __tablename__ = "meta"

    key: Mapped[str] = mapped_column("key", String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class Teacher(Base):
    """导师表。"""

    __tablename__ = "teachers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    account: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str | None] = mapped_column(String(128))


class Klass(Base):
    """班级表（Class 是 Python 关键字，所以叫 Klass）。"""

    __tablename__ = "classes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    grade: Mapped[str | None] = mapped_column(String(32))


class Course(Base):
    """课程表。teacher 是关系属性，取 c.teacher.name 就能拿到导师名字（自动 JOIN）。"""

    __tablename__ = "courses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    teacher_id: Mapped[str] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False
    )
    credit: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    term: Mapped[str] = mapped_column(String(32), nullable=False, default="2026 秋")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    teacher: Mapped[Teacher] = relationship(lazy="joined")


class Student(Base):
    """学生表。klass 是关系属性（没分班时是 None）。"""

    __tablename__ = "students"

    sid: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    class_id: Mapped[str | None] = mapped_column(
        ForeignKey("classes.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="ok")
    last_seen: Mapped[str] = mapped_column(String(32), nullable=False, default="—")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    klass: Mapped[Klass | None] = relationship(lazy="joined")


class Score(Base):
    """成绩表：一行 = 一个学生的一门课。score 为 None 表示还没出分，不是 0 分。"""

    __tablename__ = "scores"

    sid: Mapped[str] = mapped_column(
        ForeignKey("students.sid", ondelete="CASCADE"), primary_key=True
    )
    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    score: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(Text)
    # 数据库里是 DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP，
    # 这里再声明一遍，SQLAlchemy 自己改行时也会带上时间。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Message(Base):
    """留言表。created_at 只到分钟，MySQL 的 DATETIME 没有时区。"""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sid: Mapped[str | None] = mapped_column(
        ForeignKey("students.sid", ondelete="SET NULL")
    )
    who: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    time_label: Mapped[str] = mapped_column(String(32), nullable=False, default="刚刚")
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    replied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reply: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)