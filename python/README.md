# 奶國奶龍大學 · Python 工程

站点的新后端：**FastAPI + MySQL 8**。分层参照 `A:\Python\FastApi1`（`config` / `models` / `schemas` /
`crud` / `routers`），但接口路径和 JSON 形状保持原样 —— 前端
`shared/nailong-data.js` 和所有页面都不用改。

| 对象 | 位置 | 关系 |
|---|---|---|
| 数据库 | MySQL `nailong` 库（127.0.0.1:3306） | 本工程重建的表结构与演示数据 |
| 网页 | `login/` `teacher/` `html5up-hyperspace/` `shared/` | 页面不动，本工程可同时托管静态页 |
| Node 版后端 | `database/server.mjs`（端口 8787，仍读 SQLite） | 接口形状一致，二选一起一个 |

> 前端数据层早就留好后门：`CONFIG.mode = 'api'`、`apiBase = 'http://127.0.0.1:8787'`，
> 学生成绩页和教师端就自动走本工程。

---

## 快速开始

前提：本机 MySQL 8 已启动（服务 `MySQL80`），`.env` 里的 `DATABASE_URL` 可连。

```powershell
cd A:\Python\Student\python

# 1) 建库 + 建表 + 视图（库不存在会自动 CREATE DATABASE）
.\.venv\Scripts\python.exe -m scripts.init_db

# 2) 灌演示数据（5 学生 / 6 课程 / 30 条成绩 / 4 条留言）
.\.venv\Scripts\python.exe -m scripts.seed_db

# 3) 启动
.\.venv\Scripts\python.exe run.py
#    等价写法：
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8787
```

打开 <http://127.0.0.1:8787/docs> 看接口文档，或
<http://127.0.0.1:8787/> 进页面（`.env` 里 `SERVE_PAGES=true` 时）。

装依赖（已装过，换机时用）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

跑测试 / 格式检查：

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check config models schemas crud routers utils db scripts tests main.py run.py version.py
```

> 测试会自动建一个 **`nailong_test`** 库，跑完删掉；每个用例前清空重灌 seed，
> 不会碰真实 `nailong` 库。想换测试库名就设环境变量 `TEST_DATABASE`。

---

## 目录结构

```
python/
├── main.py                      应用工厂：CORS、异常处理、静态页、路由注册
├── version.py                   版本号
├── config/
│   ├── settings.py              Settings（.env）+ 路径解析
│   └── db_conf.py               engine / AsyncSessionLocal / Base / get_db()
├── models/
│   ├── users.py                 user / user_token 表模型
│   └── grades.py                成绩相关业务表模型
├── schemas/
│   ├── grades.py                成绩接口出入参（前端契约，未改动）
│   └── users.py                 用户接口出入参
├── crud/
│   ├── grades.py                业务 + SQL：read_all / write_all / 视图查询 / CSV
│   └── users.py                 用户：注册/登录/JWT/建学号记录
├── routers/
│   ├── grades.py                GET/PUT /grades 等
│   ├── health.py                GET /api/health
│   ├── users.py                 /api/user/*
│   └── pages.py                 静态页面托管
├── utils/
│   ├── security.py              密码哈希
│   ├── auth.py                  get_current_user 依赖
│   ├── response.py              统一响应
│   └── exception.py             全局异常处理（register_exception_handlers）
├── db/
│   └── mysql_utils.py           脚本用同步连接：pymysql、拆 SQL、建/删库、清表
├── scripts/
│   ├── init_db.py              建库建表（--check / --recreate / --yes）
│   ├── seed_db.py              灌 seed（--force 覆盖）
│   ├── check_db.py             在临时库上自检约束/视图/级联，跑完即删
│   └── export_report.py        导出 v_grade_report → CSV
├── tests/
│   ├── conftest.py             测试库 fixture、TestClient、数据重置
│   ├── test_grades.py          接口 / 校验 / 回滚 / CSV
│   ├── test_export.py          导出过滤与格式
│   └── test_scripts.py         四个运维脚本
├── database/（上级目录）
│   ├── schema.mysql.sql        MySQL 版表 + 索引 + 视图
│   └── seed.mysql.sql          MySQL 版演示数据
└── .env / .env.example         配置
```

### 分层约定

```
routers → crud → models / config(db_conf, settings)
```

- **routers** 只收发 HTTP、拿 `AsyncSession`，不写 SQL。
- **crud** 放业务和查询；提交/回滚由 `get_db()` 统一处理。
- **models** 只描述表结构；三个视图用 `text()` 查，平均分仍由数据库算。
- 新依赖注入方式：`db: AsyncSession = Depends(get_db)`。

`get_db()` 的语义：请求正常结束 `commit`，抛异常 `rollback` 后原样抛出 ——
所以 PUT 整体覆盖是原子的，任何一行失败都不会留下半份数据。

---

## 接口（路径与 JSON 形状和旧版逐字一致）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/health` | 健康检查 + 学生/课程/已出分数量 |
| GET | `/grades` | 整份数据 `{courses, students, messages, notes, updatedAt}` |
| PUT | `/grades` | 整份覆盖落库（事务，任何一行不合法整体回滚） |
| GET | `/api/students` | 名单 + 平均分 |
| GET | `/api/students/{sid}` | 单个学生 + 逐门课成绩（不存在 → 404「没有这个学号」） |
| GET | `/api/courses` | 课程 + 班级平均 |
| GET | `/api/messages` | 留言列表 |
| GET | `/api/export/report` | 导出全校成绩总表 CSV（UTF-8 BOM） |
| POST | `/api/user/register` | 注册（学生自动建学号记录） |
| POST | `/api/user/login` | 登录，返回 JWT + 用户信息 |
| GET | `/api/user/info` | 当前用户资料（需 Authorization） |
| PUT | `/api/user/update` | 更新当前用户资料（需 Authorization） |

认证接口在 `routers/users.py`（`/api/user/register`、`/api/user/login`、`/api/user/info`、`/api/user/update`）；
密码用 bcrypt 哈希存 `user` 表，登录签发 JWT（默认 2 小时）落 `user_token` 表，前端 `shared/auth-guard.js` 负责存取。

---

## 数据约定（前端、数据库、Python 三方一致）

1. **未出分是 `null`，不是 0。** 数据库里是 `scores.score IS NULL`。
2. **平均分只算已出分的课**，保留 1 位小数（`v_student_average` / `v_course_average`）。
   MySQL 对 `DOUBLE` 的 `ROUND` 是银行家舍入（59.25 → 59.2），所以视图里用
   `CAST(AVG(score) AS DECIMAL(6,1))`，才是四舍五入（59.3），与前端一致。
3. **一个学生一门课一行**（`scores` 主键 `(sid, course_id)`）；前端
   `scores: { hug: 92.5 }` 是查出来拼的，不落库。
4. **约束交给数据库**：分数 0–100、学号 8–12 位、选课必须挂真实学生/课程；
   外键 `ON DELETE CASCADE`（成绩）/ `SET NULL`（班级、留言）。
5. `updatedAt` 由 PUT 写入时刷新（UTC，`YYYY-MM-DD HH:MM`）。

---

## 运维脚本

```powershell
python -m scripts.init_db                 # 建库 + 建表 + 视图
python -m scripts.init_db --check         # 只看现状，不写
python -m scripts.init_db --recreate      # 删库重建（要输入 yes 确认）
python -m scripts.seed_db                 # 灌数据（已有数据会拒绝）
python -m scripts.seed_db --force         # 清空 6 张业务表后重灌
python -m scripts.check_db                # 临时库自检，输出「失败 0 项」
python -m scripts.export_report --out data/report.csv
python -m scripts.export_report --cls 萌系 --only-unscored
```

`--database` 可临时指定库名（默认取 `DATABASE_URL` 里的库）。

> 旧 SQLite 的 `database/schema.sql`、`seed.sql` 和 Node 版 `server.mjs` 仍保留，
> 作为对照；本工程已不再读写 `database/nailong.db`。
