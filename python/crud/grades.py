"""成绩业务逻辑（CRUD 层）：所有读写数据库的代码都在这里。

这一层只和数据库打交道，不关心 HTTP：
  - routers 负责收参数、返回响应；
  - crud  负责查库、拼对象、写入；
  - schemas 负责数据形状和校验。
分层和 A:\\FastApi1 的 crud/news.py 一样，只是这里的业务是一个「整份成绩表」。

平均分这类统计直接查数据库视图（v_student_average 等），不在 Python 里重算，
这样页面、导出、手写 SQL 三处的口径永远一致。
"""

from __future__ import annotations

import csv
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.grades import Course, Klass, Message, Meta, Score, Student, Teacher
from models.users import User
from schemas.grades import (
    CourseAverageOut,
    CourseItem,
    GradesPayload,
    HealthOut,
    MessageItem,
    StudentAverageOut,
    StudentDetailOut,
    StudentGradeItem,
    StudentItem,
)

# 落库时的兜底值（前端没填时用）
DEFAULT_CLASS_NAME = "未分班"
DEFAULT_TEACHER_NAME = "未分配"
DEFAULT_TERM = "2026 秋"
DEFAULT_LAST_SEEN = "—"

# 留言输出时的固定键顺序（前端不关心顺序，固定下来测试和 diff 更稳）
_MESSAGE_KEY_ORDER = ("id", "who", "sid", "time", "text", "createdAt", "replied", "reply")


# ============================================================
# 小工具：时间和 id
# ============================================================


def _parse_dt(value: str | None) -> datetime | None:
    """把前端传来的时间字符串变成 datetime；解析不了就当没填（NULL）。"""
    if not value:
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def _format_dt(value: datetime | None) -> str | None:
    """datetime 变成前端认识的 'YYYY-MM-DD HH:MM'；空值返回 None。"""
    return value.strftime("%Y-%m-%d %H:%M") if value else None


def _next_class_id(existing_names: dict[str, str]) -> str:
    """自动建班级时的 id：'C' + (当前条数 + 1)，补零到 3 位。
    插入后要把新名字写回 existing_names，否则同一个请求里建第二个班级会算出重复 id。
    """
    return f"C{len(existing_names) + 1:03d}"


def _next_teacher_id(existing_names: dict[str, str]) -> str:
    """自动建导师时的 id：'t-auto-' + (当前条数 + 1)。"""
    return f"t-auto-{len(existing_names) + 1}"


# ============================================================
# 读：整份数据
# ============================================================


async def read_all(db: AsyncSession) -> GradesPayload:
    """把 7 张表里前端要的部分拼成一份 GradesPayload。"""
    # 1) meta 是键值表，转成普通 dict 方便取 updated_at
    meta_rows = (await db.execute(select(Meta))).scalars().all()
    meta = {row.key: row.value for row in meta_rows}

    # 2) 课程、学生、成绩、留言各查一次（不要按学生循环查成绩，那是 N+1）
    courses = (
        await db.execute(select(Course).order_by(Course.sort_order, Course.id))
    ).scalars().all()
    students = (
        await db.execute(select(Student).order_by(Student.sort_order, Student.sid))
    ).scalars().all()
    score_rows = (await db.execute(select(Score))).scalars().all()
    messages = (
        await db.execute(select(Message).order_by(Message.sort_order, Message.id))
    ).scalars().all()

    # 3) 成绩按学号归组：{学号: {课程id: 分数或 None}}；备注单独拍平成 {"学号:课程id": 文字}
    scores_by_sid: dict[str, dict[str, float | None]] = defaultdict(dict)
    notes: dict[str, str] = {}
    for row in score_rows:
        # None 原样保留：「没出分」和「0 分」是两回事
        scores_by_sid[row.sid][row.course_id] = row.score
        if row.note:  # 空字符串的备注不收，和前端行为一致
            notes[f"{row.sid}:{row.course_id}"] = row.note

    # 4) 按前端约定的字段名组装（cls/last 是前端叫法，库里是 class_id/last_seen）
    return GradesPayload(
        updated_at=meta.get("updated_at", ""),
        courses=[
            CourseItem(
                id=course.id,
                name=course.name,
                teacher=course.teacher.name if course.teacher else DEFAULT_TEACHER_NAME,
                credit=course.credit,
            )
            for course in courses
        ],
        students=[
            StudentItem(
                sid=student.sid,
                name=student.name,
                cls=student.klass.name if student.klass else "",
                status=student.status,  # type: ignore[arg-type]
                last=student.last_seen,
                scores=scores_by_sid.get(student.sid, {}),
            )
            for student in students
        ],
        messages=[
            MessageItem(
                id=message.id,
                who=message.who,
                sid=message.sid,
                time=message.time_label,
                text=message.body,
                created_at=_format_dt(message.created_at),
                replied=bool(message.replied),
                reply=message.reply,
            )
            for message in messages
        ],
        notes=notes,
    )


def to_api_dict(payload: GradesPayload) -> dict[str, Any]:
    """把 GradesPayload 变成发给前端的 dict。

    只有留言需要特殊处理：createdAt、reply 为空时整个键不输出（不是输出 null）。
    不能直接用 exclude_none=True 一刀切：scores 里的 null 表示「选了课但没出分」，必须保留。
    """
    data = payload.model_dump(by_alias=True)
    data["messages"] = [_message_to_api(message) for message in payload.messages]
    return data


def _message_to_api(message: MessageItem) -> dict[str, Any]:
    """单条留言 → 前端 JSON。空的可选键直接去掉，再按固定顺序排好。"""
    item = message.model_dump(by_alias=True, exclude_none=True)
    # createdAt、reply 即使是空字符串也视为「没填」，整个键不输出
    for key in ("createdAt", "reply"):
        if not item.get(key):
            item.pop(key, None)
    return {key: item[key] for key in _MESSAGE_KEY_ORDER if key in item}


# ============================================================
# 写：整份覆盖
# ============================================================


async def _delete_business_rows(db: AsyncSession) -> None:
    """清空成绩、留言、课程、学生四张表（teachers / classes / meta 保留）。

    删除顺序按外键依赖：先删引用别人的（成绩、留言），再删被引用的（课程、学生）。
    """
    await db.execute(delete(Score))
    await db.execute(delete(Message))
    await db.execute(delete(Course))
    await db.execute(delete(Student))
    await db.flush()


async def _ensure_classes(
    db: AsyncSession,
    students: list[StudentItem],
    class_by_name: dict[str, str],
) -> None:
    """给 payload 里出现、但库里还没有的班级建行，新 id 记回 class_by_name。

    旧班级不删：可能刚建好还没排学生，下次 PUT 还要继续用。
    """
    new_classes: list[Klass] = []
    for student in students:
        name = student.cls or DEFAULT_CLASS_NAME
        if name not in class_by_name:
            class_by_name[name] = _next_class_id(class_by_name)
            new_classes.append(Klass(id=class_by_name[name], name=name, grade=""))
    if new_classes:
        db.add_all(new_classes)
        await db.flush()  # 先落库，后面插学生时外键才找得到班级


async def _insert_students(
    db: AsyncSession,
    students: list[StudentItem],
    class_by_name: dict[str, str],
) -> None:
    """按 payload 顺序插入学生；sort_order 就是数组下标，页面顺序因此保持不变。"""
    db.add_all(
        [
            Student(
                sid=str(student.sid),
                name=student.name or "",
                class_id=class_by_name[student.cls or DEFAULT_CLASS_NAME],
                # 数据库只允许 ok / warn，其他值一律按 ok 存
                status="warn" if student.status == "warn" else "ok",
                last_seen=student.last or DEFAULT_LAST_SEEN,
                sort_order=index,
            )
            for index, student in enumerate(students, start=1)
        ]
    )
    await db.flush()


async def _ensure_teachers(
    db: AsyncSession,
    courses: list[CourseItem],
    teacher_by_name: dict[str, str],
) -> None:
    """给 payload 里出现、但库里还没有的导师建行（工号 AUTO + 序号）。"""
    new_teachers: list[Teacher] = []
    for course in courses:
        name = course.teacher or DEFAULT_TEACHER_NAME
        if name not in teacher_by_name:
            teacher_id = _next_teacher_id(teacher_by_name)
            teacher_by_name[name] = teacher_id
            new_teachers.append(
                Teacher(
                    id=teacher_id,
                    name=name,
                    account=f"AUTO{len(teacher_by_name)}",  # 和 id 的序号保持一致
                    title=None,
                )
            )
    if new_teachers:
        db.add_all(new_teachers)
        await db.flush()


async def _insert_courses(
    db: AsyncSession,
    courses: list[CourseItem],
    teacher_by_name: dict[str, str],
) -> None:
    """按 payload 顺序插入课程，并挂到对应导师上。"""
    db.add_all(
        [
            Course(
                id=str(course.id),
                name=course.name or "",
                teacher_id=teacher_by_name[course.teacher or DEFAULT_TEACHER_NAME],
                credit=int(course.credit or 0),
                term=DEFAULT_TERM,
                sort_order=index,
            )
            for index, course in enumerate(courses, start=1)
        ]
    )
    await db.flush()


async def _insert_scores(db: AsyncSession, payload: GradesPayload) -> None:
    """一个学生的一门课写一行，只写 scores 字典里出现的课程。

    「表里没有这行」= 没选这门课；score 为 NULL = 选了但还没出分。两者不能混。
    """
    rows: list[Score] = []
    for student in payload.students:
        sid = str(student.sid)
        for course_id, raw_score in student.scores.items():
            # 空字符串也当没出分处理
            score = None if raw_score is None or raw_score == "" else float(raw_score)
            rows.append(
                Score(
                    sid=sid,
                    course_id=course_id,
                    score=score,
                    note=payload.notes.get(f"{sid}:{course_id}") or None,
                )
            )
    db.add_all(rows)
    await db.flush()


async def _insert_messages(db: AsyncSession, messages: list[MessageItem]) -> None:
    """按 payload 顺序插入留言。"""
    db.add_all(
        [
            Message(
                id=str(message.id),
                # 空字符串要转成 NULL：没关联学生就存 NULL，存空串会撞外键
                sid=str(message.sid) if message.sid else None,
                who=message.who or "匿名同学",
                body=message.text or "",
                time_label=message.time or "刚刚",
                created_at=_parse_dt(message.created_at),
                replied=bool(message.replied),
                reply=message.reply or None,
                sort_order=index,
            )
            for index, message in enumerate(messages, start=1)
        ]
    )
    await db.flush()


async def _touch_updated_at(db: AsyncSession) -> None:
    """刷新 meta.updated_at（UTC，精确到分钟），前端用它显示「最后保存时间」。"""
    now_label = datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
    await db.merge(Meta(key="updated_at", value=now_label))
    await db.flush()


async def _sync_deleted_student_accounts(
    db: AsyncSession,
    existing_sids: set[str],
    payload: GradesPayload,
) -> None:
    """教师删学生是整份覆盖写回：被移出名单的学生，其登录账号(user)也一并删除，
    让「成绩记录」和「登录账号」同步消失（user_token 由数据库级联删除）。

    只删「本次确实被移除」的学号对应账号，避免误删其他账号。
    """
    removed = existing_sids - {str(student.sid) for student in payload.students}
    if not removed:
        return
    await db.execute(delete(User).where(User.role == "student", User.username.in_(removed)))
    await db.flush()


async def write_all(db: AsyncSession, payload: GradesPayload) -> GradesPayload:
    """整份覆盖写入，返回写入后的最新数据。

    事务由 get_db 依赖负责：路由正常返回才 commit，中途抛异常整体回滚。
    所以这里不写 commit，也不要自己 try/except 吃掉异常。

    执行顺序（任何一步失败，前面删掉的都不会真正生效）：
        1. 读出已有班级 / 导师的「名字 → id」
        2. 清空四张业务表
        3. 补建缺少的班级 → 插入学生
        4. 补建缺少的导师 → 插入课程
        5. 插入成绩、留言 → 刷新 meta.updated_at
    """
    teacher_by_name: dict[str, str] = {
        row.name: row.id for row in (await db.execute(select(Teacher))).scalars().all()
    }
    class_by_name: dict[str, str] = {
        row.name: row.id for row in (await db.execute(select(Klass))).scalars().all()
    }
    # 记下这次覆盖前的学生名单：被移出名单的学生，其登录账号也要一起删
    existing_student_sids = {
        str(sid) for sid in (await db.execute(select(Student.sid))).scalars().all()
    }

    await _delete_business_rows(db)
    await _ensure_classes(db, payload.students, class_by_name)
    await _insert_students(db, payload.students, class_by_name)
    await _ensure_teachers(db, payload.courses, teacher_by_name)
    await _insert_courses(db, payload.courses, teacher_by_name)
    await _insert_scores(db, payload)
    await _insert_messages(db, payload.messages)
    await _sync_deleted_student_accounts(db, existing_student_sids, payload)
    await _touch_updated_at(db)

    # 刚写进去的对象还在会话缓存里，清掉缓存再读，拿到的一定是库里的真实值
    db.expire_all()
    return await read_all(db)


# ============================================================
# 查询类接口（直接查视图，平均分由数据库算）
# ============================================================


async def list_students(db: AsyncSession) -> list[StudentAverageOut]:
    """GET /api/students —— 直接读视图，不在 Python 里重算平均分（重算容易和数据库算的口径对不上）。"""
    rows = (await db.execute(text("SELECT * FROM v_student_average ORDER BY sid"))).mappings()
    return [StudentAverageOut.model_validate(dict(row)) for row in rows]


async def list_courses(db: AsyncSession) -> list[CourseAverageOut]:
    """GET /api/courses —— 同样直接读视图。"""
    rows = (
        await db.execute(text("SELECT * FROM v_course_average ORDER BY course_id"))
    ).mappings()
    return [CourseAverageOut.model_validate(dict(row)) for row in rows]


async def get_student(db: AsyncSession, sid: str) -> StudentDetailOut | None:
    """GET /api/students/{sid} —— 统计 + 逐门课明细。学号不存在返回 None（调用方转 404）。"""
    row = (
        await db.execute(
            text("SELECT * FROM v_student_average WHERE sid = :sid"), {"sid": sid}
        )
    ).mappings().first()
    if row is None:
        return None

    # 一门课一行，按 courses.sort_order 排序，和页面上课程的顺序一致。
    grade_rows = (
        await db.execute(
            text(
                """
                SELECT c.id AS course_id, c.name AS course, t.name AS teacher,
                       c.credit, s.score
                  FROM scores s
                  JOIN courses  c ON c.id = s.course_id
                  JOIN teachers t ON t.id = c.teacher_id
                 WHERE s.sid = :sid
                 ORDER BY c.sort_order
                """
            ),
            {"sid": sid},
        )
    ).mappings()

    grades = [StudentGradeItem.model_validate(dict(g)) for g in grade_rows]
    return StudentDetailOut.model_validate({**dict(row), "grades": grades})


async def list_messages(db: AsyncSession) -> list[MessageItem]:
    """GET /api/messages —— 就是 read_all() 里那段留言，形状完全一样。"""
    return (await read_all(db)).messages


async def health(db: AsyncSession, database_name: str = "") -> HealthOut:
    """GET /api/health —— 健康检查。scored 统计的是「已出分的选课数」，不是学生数也不是课程数。"""
    students = (
        await db.execute(select(func.count()).select_from(Student))
    ).scalar_one()
    courses = (await db.execute(select(func.count()).select_from(Course))).scalar_one()
    scored = (
        await db.execute(
            select(func.count()).select_from(Score).where(Score.score.is_not(None))
        )
    ).scalar_one()
    return HealthOut(
        ok=True,
        database=database_name,
        students=students,
        courses=courses,
        scored=scored,
    )


# ============================================================
# 导出
# ============================================================


async def export_report_csv(
    db: AsyncSession,
    dest: Path,
    *,
    course: str | None = None,
    cls: str | None = None,
    student: str | None = None,
    only_unscored: bool = False,
) -> Path:
    """查 v_grade_report 导出全校成绩总表。可选过滤：course 课程、cls 班级、student 学生（都按名字模糊匹配）、
    only_unscored 只导出未出分的。
    文件用 utf-8-sig 编码（不然 Excel 打开中文会乱码）、newline=""（csv 模块要求，不然 Windows 上会多空行）。
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    # 拼 WHERE。用参数化查询（:名字），不把用户输入直接拼进 SQL。
    conditions: list[str] = []
    params: dict[str, str] = {}

    if course:
        # 视图里只有课程名字（course 列）没有课程 id，所以按名字模糊匹配。
        conditions.append("course LIKE :course")
        params["course"] = f"%{course}%"
    if cls:
        conditions.append("cls LIKE :cls")
        params["cls"] = f"%{cls}%"
    if student:
        # 姓名或学号都能匹配，方便「只导出某个学生」
        conditions.append("(student LIKE :student OR sid LIKE :student)")
        params["student"] = f"%{student}%"
    if only_unscored:
        conditions.append("score IS NULL")

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    result = await db.execute(
        text(
            f"""
            SELECT sid, student, cls, course, teacher, credit, score, rating
              FROM v_grade_report
              {where}
             ORDER BY sid, course
            """
        ),
        params,
    )
    rows = result.mappings().all()
    columns = ["sid", "student", "cls", "course", "teacher", "credit", "score", "rating"]

    with dest.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        writer.writerows([row[col] for col in columns] for row in rows)

    return dest
