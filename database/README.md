# 奶國奶龍大學 · 数据库

这个文件夹存放站点的数据库文件、建库脚本和接口。

```
database/
├── nailong.db                ← 数据库文件（SQLite 3，直接双击就能用工具打开）
├── schema.sql                  建表 / 视图 / 索引 / 触发器
├── seed.sql                    初始演示数据（和前端 SEED 完全一致）
├── build-db.mjs                一条命令重建数据库
├── verify.mjs                  自检：39 项（结构、算分、约束、完整性）
├── server.mjs                  可选后端：把数据库暴露成接口
├── test-server.mjs             后端联调测试：46 项
└── queries.sql                 10 条常用查询示例
```

> `exports/nailong-grades.json` 是 `build-db.mjs` 运行时的导出产物，已从仓库清除；
> 需要时重跑 `node database/build-db.mjs` 会自动重建 `exports/`。

## 快速开始

```bash
node database/build-db.mjs     # 重新生成 nailong.db（会覆盖旧的）
node database/verify.mjs       # 自检（在副本上跑，不动 nailong.db）
node database/server.mjs       # 启动接口 → http://localhost:8787
node database/test-server.mjs  # 测接口（跑完自动还原数据库）
```

只需要 Node.js（本机已装 v24），**不需要 npm install** —— 用的是 Node 内置的 `node:sqlite`。

## 表结构

| 表 | 一行是什么 | 主键 | 说明 |
|---|---|---|---|
| `teachers` | 一位导师 | `id` | 奶萌 / 奶鼠 / 奶蛋，工号 T1001 起 |
| `classes` | 一个班级 | `id` | 萌系 2401、传播 2402、生活 2403 |
| `courses` | 一门课 | `id` | 抱抱工程学、温泉学导论……含学分、任教导师 |
| `students` | 一名学生 | `sid` | 学号 8–12 位，班级、状态、最近出勤 |
| `scores` | 一名学生的一门课 | `(sid, course_id)` | **成绩和备注都在这张表**，`score` 为 `NULL` = 选了课但还没出分 |
| `messages` | 一条留言 | `id` | 谁发的、内容、是否已回复 |
| `meta` | 一条元数据 | `key` | 校名、学期、最后更新时间 |

三个视图（只读，查起来方便）：

- `v_student_average` —— 每个学生的平均分 / 最高分 / 挂科数
- `v_course_average` —— 每门课的班级平均 / 已出分人数
- `v_grade_report` —— 全校成绩总表（含评级），导出 CSV 直接查它

## 设计上的几个考虑

- **成绩空值用 `NULL`，不是 0。** 前端里没出分就是 `null`，如果存 0 会把「没考」算成「考了 0 分」，平均分全错。
- **`scores` 一学生一课程一行。** 换课、加课只要加行，不用改表结构；前端那个 `scores: { hug: 92.5 }` 的对象是查出来拼的。
- **约束交给数据库。** 分数只能 0–100、学号只能 8–12 位、学号不能重复、选课必须挂到真实存在的学生和课程上——这些都在表定义里，不靠前端自觉。
- **删学生自动删他的成绩**（`ON DELETE CASCADE`），删课程同理；导师和班级则不允许被随便删掉（`RESTRICT`），避免出现「没有导师的课」。
- **备注跟着成绩行走。** 前端 `notes['2024591827:hug']` 这种字符串 key，在数据库里就是 `scores` 那行的 `note` 字段。

## 数据对得上吗？

`verify.mjs` 会拿 SQL 算出来的平均分，和前端 `shared/nailong-data.js` 里 `averageOf()`、`classAverage()` 的算法逐一对拍，确认接上后端后页面上的数字不会变：

| 学生 | 平均分 | | 课程 | 班级平均 |
|---|---|---|---|---|
| 奶小萌 2024591827 | 85.5 | | 抱抱工程学 | 73.6 |
| 奶小鼠 2024591828 | 89.7 | | 瞪眼艺术导论 | 73.0 |
| 奶小蛋 2024591829 | 59.3 | | 电话亭社会学导论 | 77.0 |
| 奶小皇 2024591830 | 79.0 | | 田野吉他 | 80.5 |
| 奶小蓝 2024591831 | 69.5 | | 温泉学导论 | 79.5 |
| | | | 蛋糕奶油工程 | 69.0 |

## 让前端读数据库（可选，一步）

前端数据层早就留好了口子。打开 `shared/nailong-data.js`，把第 20–22 行改成：

```js
var CONFIG = {
	mode: 'api',                            // 'local' → 'api'
	apiBase: 'http://localhost:8787',       // 后端的地址
	endpoints: { load: '/grades' },
	storeKey: 'nailong-grades-v1'
};
```

然后先 `node database/server.mjs`，再打开页面。**两个页面一行都不用改**——学生成绩页和教师端会自动走数据库，改分、增删学生、留言状态全部落库。

> 现在默认仍是 `local`（浏览器 localStorage），答辩演示不依赖任何服务，更稳。想演示数据库的时候再切。

## 接口一览（server.mjs）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/grades` | 整份数据，形状就是前端认识的 `{ courses, students, messages, notes, updatedAt }` |
| PUT | `/grades` | 用整份数据覆盖落库（**事务**，任何一行不合法就整体回滚） |
| GET | `/api/students` | 名单 + 平均分 |
| GET | `/api/students/:sid` | 单个学生 + 逐门课成绩 |
| GET | `/api/courses` | 课程 + 班级平均 |
| GET | `/api/messages` | 留言列表 |
| GET | `/api/health` | 健康检查（含数据量统计） |

写入是「整份覆盖」而不是逐条改，这样和前端的读写模型一模一样。要更细的粒度（比如只 `PATCH` 一个分数），在 `server.mjs` 里照着加即可。

## 用图形工具打开

`nailong.db` 是标准 SQLite 文件，推荐 [DB Browser for SQLite](https://sqlitebrowser.org/)（免费），或者 VS Code 的 SQLite 插件。打开后直接看 `v_grade_report` 视图就能看到全校成绩。
