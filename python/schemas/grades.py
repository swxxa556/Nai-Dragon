"""成绩接口的出入参（Pydantic v2）。字段名必须和前端用的 JSON 一模一样，前端才能一行不改地换用这个后端。

整份数据的形状（GET /grades 返回、PUT /grades 接收）：
    updatedAt 更新时间；courses 课程 [{id, name, teacher, credit}]；
    students 学生 [{sid, name, cls, status, last, scores: {课程id: 分数或 null}}]；
    messages 留言 [{id, who, sid, time, text, createdAt?, replied, reply?}]；notes 备注 {"学号:课程id": 文字}。
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# ============================================================
# 复用的受限类型（约束值直接抄 schema.sql）
# ============================================================

# students.sid: CHECK (length(sid) BETWEEN 8 AND 12)
StudentId = Annotated[str, Field(min_length=8, max_length=12)]

# scores.score: CHECK (score IS NULL OR (score BETWEEN 0 AND 100))
# 注意 Field 只约束「有值时」的范围，None 由外层类型 float | None 允许。
# null 表示没出分，0 表示考了 0 分，两回事，不能用 default=0 把没出分变成 0 分。
ScoreValue = Annotated[float, Field(ge=0, le=100)]

# courses.credit: CHECK (credit BETWEEN 0 AND 20)
CreditValue = Annotated[int, Field(ge=0, le=20)]

# students.status: CHECK (status IN ('ok', 'warn'))
StudentStatus = Literal["ok", "warn"]

# 所有模型共用的配置：构造时可以用字段名也可以用别名；多出来的键直接忽略，不报错。
_BASE = ConfigDict(populate_by_name=True, extra="ignore")


# ============================================================
# 整份数据的三个成员
# ============================================================


class CourseItem(BaseModel):
    """courses 数组的一项。teacher 是导师名字不是编号，只校验是字符串（落库时找不到会自动建档）。"""

    model_config = _BASE

    id: str
    name: str = ""
    teacher: str = "未分配"
    credit: CreditValue = 0


class StudentItem(BaseModel):
    """students 数组的一项。cls、last 是给前端的名字，对应数据库的 class_id、last_seen。
    scores 是「课程id -> 分数或 null」的字典，落库时拆成 scores 表的一行行。
    """

    model_config = _BASE

    sid: StudentId
    name: str = ""
    cls: str = ""
    status: StudentStatus = "ok"
    last: str = "—"
    scores: dict[str, ScoreValue | None] = Field(default_factory=dict)


class MessageItem(BaseModel):
    """messages 数组的一项。sid 故意不限长度：留言允许匿名，前端会传空字符串。
    time 是给人看的相对时间（'刚刚'、'2 小时前'），对应数据库的 time_label。
    """

    model_config = _BASE

    id: str
    who: str = "匿名同学"
    sid: str | None = None
    time: str = "刚刚"
    text: str = ""
    created_at: str | None = Field(default=None, alias="createdAt")
    replied: bool = False
    reply: str | None = None


# ============================================================
# 整份数据
# ============================================================


class GradesPayload(BaseModel):
    """GET /grades 的返回、PUT /grades 的入参，两边形状完全相同。
    PUT 是整份覆盖：校验失败要整体拒绝，不能让半份数据落库。
    """

    model_config = _BASE

    updated_at: str = Field(default="", alias="updatedAt")
    courses: list[CourseItem] = Field(default_factory=list)
    students: list[StudentItem] = Field(default_factory=list)
    messages: list[MessageItem] = Field(default_factory=list)
    notes: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_score_courses_exist(self) -> GradesPayload:
        """学生成绩里引用的课程必须先出现在 courses 里，否则落库会撞外键报错；提前拦下，报错更清楚。"""
        known = {course.id for course in self.courses}
        for student in self.students:
            unknown = sorted(set(student.scores) - known)
            if unknown:
                raise ValueError(
                    f"学生 {student.sid} 的成绩引用了不存在的课程：{unknown}；"
                    f"这些课程必须先出现在 courses 里"
                )
        return self

    @model_validator(mode="after")
    def _check_no_duplicate_ids(self) -> GradesPayload:
        """学号、课程 id、留言 id 都不能重复（它们是数据库主键），提前查出来报错更清楚。"""
        for label, keys in (
            ("学号", [s.sid for s in self.students]),
            ("课程 id", [c.id for c in self.courses]),
            ("留言 id", [m.id for m in self.messages]),
        ):
            if len(set(keys)) != len(keys):
                dupes = sorted({k for k in keys if keys.count(k) > 1})
                raise ValueError(f"{label} 重复：{dupes}")
        return self


# ============================================================
# 查询类接口的返回
# ============================================================


class StudentAverageOut(BaseModel):
    """GET /api/students —— 直接来自视图 v_student_average。"""

    model_config = _BASE

    sid: str
    name: str
    cls: str | None = None
    scored_count: int = 0
    average: float | None = None       # 一科都没出分时 AVG 返回 NULL
    top_score: float | None = None
    fail_count: int = 0


class StudentGradeItem(BaseModel):
    """单个学生的逐门课成绩（oneStudent 里的 grades 数组）。"""

    model_config = _BASE

    course_id: str
    course: str
    teacher: str
    credit: int = 0
    score: float | None = None


class StudentDetailOut(StudentAverageOut):
    """GET /api/students/{sid} —— 在统计字段基础上多一个 grades（逐门课明细）。"""

    grades: list[StudentGradeItem] = Field(default_factory=list)


class CourseAverageOut(BaseModel):
    """GET /api/courses —— 直接来自视图 v_course_average。"""

    model_config = _BASE

    course_id: str
    course_name: str
    teacher: str
    credit: int = 0
    scored_count: int = 0
    class_average: float | None = None


class HealthOut(BaseModel):
    """GET /api/health —— 字段名和 Node 版逐个对齐。"""

    model_config = _BASE

    ok: bool = True
    database: str = ""
    students: int = 0
    courses: int = 0
    scored: int = 0


class ApiError(BaseModel):
    """出错的统一返回体：{"error": "错误说明"）。"""

    model_config = _BASE

    error: str
