-- ============================================================
-- 数据库结构（MySQL 8.0+）
-- 一共 7 张表：meta（设置）、teachers（导师）、classes（班级）、courses（课程）、
-- students（学生）、scores（成绩）、messages（留言）；另有 3 个统计用的视图。
--
-- 和 SQLite 版 schema.sql 的差别，学习时注意看：
--   1. 文本要写长度（VARCHAR），MySQL 不能像 SQLite 那样只写 TEXT；
--   2. 有 VARCHAR 的列，长度就是字符数，utf8mb4 下一个汉字算 1 个字符；
--   3. 取消触发器：scores.updated_at 用 ON UPDATE CURRENT_TIMESTAMP 自动刷新；
--   4. 外键、CHECK 约束 MySQL 8.0.16+ 才真正强制执行，低版本只解析不检查。
-- ============================================================

-- ---------- 设置表：存最后更新时间、校名、结构版本这类杂项 ----------
CREATE TABLE IF NOT EXISTS meta (
  `key`   VARCHAR(64)  NOT NULL,              -- 设置项的名字
  `value` TEXT         NOT NULL,              -- 设置项的内容
  PRIMARY KEY (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 导师表：任课老师的信息 ----------
CREATE TABLE IF NOT EXISTS teachers (
  id      VARCHAR(32)  NOT NULL,              -- 编号，如 t-meng
  name    VARCHAR(64)  NOT NULL,              -- 姓名，如 奶萌导师
  account VARCHAR(32)  NOT NULL,              -- 登录账号（工号），如 T1001
  title   VARCHAR(128) NULL,                  -- 职称，可不填
  PRIMARY KEY (id),
  UNIQUE KEY uk_teachers_name (name),
  UNIQUE KEY uk_teachers_account (account)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 班级表：学生所在的班 ----------
CREATE TABLE IF NOT EXISTS classes (
  id    VARCHAR(32) NOT NULL,                 -- 班级编号，如 M2401
  name  VARCHAR(64) NOT NULL,                 -- 班级名，如 萌系 2401
  grade VARCHAR(32) NULL,                     -- 年级，可不填
  PRIMARY KEY (id),
  UNIQUE KEY uk_classes_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 课程表：一门课的基本信息 ----------
CREATE TABLE IF NOT EXISTS courses (
  id         VARCHAR(32)  NOT NULL,           -- 课程编号，如 hug
  name       VARCHAR(128) NOT NULL,           -- 课程名，如 抱抱工程学
  teacher_id VARCHAR(32)  NOT NULL,           -- 任课导师的编号，对应 teachers.id
  credit     INT          NOT NULL DEFAULT 0, -- 学分，0 到 20
  term       VARCHAR(32)  NOT NULL DEFAULT '2026 秋', -- 开课学期
  sort_order INT          NOT NULL DEFAULT 0, -- 排序号，数字小的排前面
  PRIMARY KEY (id),
  KEY idx_courses_teacher (teacher_id),
  CONSTRAINT fk_courses_teacher FOREIGN KEY (teacher_id)
    REFERENCES teachers (id) ON DELETE RESTRICT,
  CONSTRAINT ck_courses_credit CHECK (credit BETWEEN 0 AND 20)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 学生表：学生的基本信息 ----------
CREATE TABLE IF NOT EXISTS students (
  sid       VARCHAR(12) NOT NULL,             -- 学号，8 到 12 位
  name      VARCHAR(64) NOT NULL,             -- 姓名
  class_id  VARCHAR(32) NULL,                 -- 所在班级的编号，没分班就是空
  status    VARCHAR(8)  NOT NULL DEFAULT 'ok',-- 状态：ok 正常，warn 需要提醒
  last_seen VARCHAR(32) NOT NULL DEFAULT '—', -- 最后上线时间，页面显示用
  sort_order INT        NOT NULL DEFAULT 0,   -- 排序号，数字小的排前面
  PRIMARY KEY (sid),
  KEY idx_students_class (class_id),
  CONSTRAINT fk_students_class FOREIGN KEY (class_id)
    REFERENCES classes (id) ON DELETE SET NULL,
  CONSTRAINT ck_students_sid CHECK (CHAR_LENGTH(sid) BETWEEN 8 AND 12),
  CONSTRAINT ck_students_status CHECK (status IN ('ok', 'warn'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 成绩表：一行 = 一个学生的一门课 ----------
-- score 是 NULL（空值）表示「已选课但还没出分」，不是 0 分，算平均分时会自动跳过。
-- updated_at 的 ON UPDATE CURRENT_TIMESTAMP：这一行任何字段被改，时间自动刷新，
-- 相当于 SQLite 版那个 trg_scores_touch 触发器，但不用写触发器。
CREATE TABLE IF NOT EXISTS scores (
  sid        VARCHAR(12) NOT NULL,            -- 学号，对应 students.sid
  course_id  VARCHAR(32) NOT NULL,            -- 课程编号，对应 courses.id
  score      DOUBLE      NULL,                -- 分数 0 到 100，没出分就是 NULL
  note       TEXT        NULL,                -- 导师给这个学生的备注，可空
  updated_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP
                          ON UPDATE CURRENT_TIMESTAMP, -- 这一行最后修改的时间
  PRIMARY KEY (sid, course_id),               -- 同一个学生对同一门课只有一条成绩
  KEY idx_scores_course (course_id),
  CONSTRAINT fk_scores_student FOREIGN KEY (sid)
    REFERENCES students (sid) ON DELETE CASCADE,
  CONSTRAINT fk_scores_course FOREIGN KEY (course_id)
    REFERENCES courses (id) ON DELETE CASCADE,
  CONSTRAINT ck_scores_range CHECK (score IS NULL OR (score BETWEEN 0 AND 100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 留言表：学生和导师的对话 ----------
CREATE TABLE IF NOT EXISTS messages (
  id         VARCHAR(32)  NOT NULL,           -- 留言编号
  sid        VARCHAR(12)  NULL,               -- 关联的学号，可空
  who        VARCHAR(64)  NOT NULL,           -- 发言人名字
  body       TEXT         NOT NULL,           -- 留言内容
  time_label VARCHAR(32)  NOT NULL DEFAULT '刚刚', -- 页面显示的时间，如「2 小时前」
  created_at DATETIME     NULL,               -- 实际创建时间，可空
  replied    TINYINT(1)   NOT NULL DEFAULT 0, -- 是否已回复：1 是，0 否
  reply      TEXT         NULL,               -- 回复内容，可空
  sort_order INT          NOT NULL DEFAULT 0, -- 排序号，数字小的排前面
  PRIMARY KEY (id),
  KEY idx_messages_replied (replied),
  CONSTRAINT fk_messages_student FOREIGN KEY (sid)
    REFERENCES students (sid) ON DELETE SET NULL,
  CONSTRAINT ck_messages_replied CHECK (replied IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 用户表：账号与登录信息（注册 / 登录用，对标 FastApi1 的 user 表）----------
CREATE TABLE IF NOT EXISTS `user` (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,         -- 自增主键
  username   VARCHAR(64)  NOT NULL,                        -- 登录用户名，唯一
  password   VARCHAR(255) NOT NULL,                        -- bcrypt 哈希后的密码，绝不存明文
  nickname   VARCHAR(50)  NULL,                            -- 昵称
  avatar     VARCHAR(255) NULL,                            -- 头像地址
  gender     ENUM('male','female','unknown') NOT NULL DEFAULT 'unknown', -- 性别
  bio        VARCHAR(500) NULL,                            -- 个人简介
  phone      VARCHAR(20)  NULL,                            -- 手机号，唯一，可空
  role       VARCHAR(16)  NOT NULL DEFAULT 'student',      -- 角色：student / teacher
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_username (username),
  UNIQUE KEY uk_user_phone (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 令牌表：保存签发的 JWT 及其过期时间（对标 FastApi1 的 user_token，支持吊销）----------
CREATE TABLE IF NOT EXISTS `user_token` (
  id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id    INT UNSIGNED NOT NULL,                        -- 对应 user.id
  token      VARCHAR(512) NOT NULL,                        -- 签发的 JWT 字符串
  expires_at DATETIME     NOT NULL,                        -- 过期时间
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_token_token (token),
  KEY idx_user_token_user (user_id),
  CONSTRAINT fk_user_token_user FOREIGN KEY (user_id)
    REFERENCES `user` (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------- 视图：写好的统计查询，直接查就能拿到平均分等结果 ----------
-- 平均分在数据库里算，Python 只负责搬运，这样页面、导出、SQL 查询三处口径完全一致。

CREATE OR REPLACE VIEW v_student_average AS
SELECT s.sid,
       s.name,
       c.name                                         AS cls,
       COUNT(sc.score)                                AS scored_count,
       -- 用 DECIMAL 而不是 ROUND：MySQL 对 DOUBLE 的 ROUND 是银行家舍入，
       -- 59.25 会变成 59.2；DECIMAL 是四舍五入，和原来的 SQLite 口径一致（59.3）。
       CAST(AVG(sc.score) AS DECIMAL(6, 1))           AS average,
       MAX(sc.score)                                  AS top_score,
       SUM(CASE WHEN sc.score < 60 THEN 1 ELSE 0 END) AS fail_count
  FROM students s
  LEFT JOIN classes c ON c.id = s.class_id
  LEFT JOIN scores  sc ON sc.sid = s.sid
 GROUP BY s.sid, s.name, c.name;

CREATE OR REPLACE VIEW v_course_average AS
SELECT co.id                  AS course_id,
       co.name                AS course_name,
       t.name                 AS teacher,
       co.credit              AS credit,
       COUNT(sc.score)        AS scored_count,
       CAST(AVG(sc.score) AS DECIMAL(6, 1)) AS class_average
  FROM courses co
  JOIN teachers t ON t.id = co.teacher_id
  LEFT JOIN scores sc ON sc.course_id = co.id
 GROUP BY co.id, co.name, t.name, co.credit;

-- 全校成绩总表：每个学生每门课一行，导出成绩单直接查它
CREATE OR REPLACE VIEW v_grade_report AS
SELECT s.sid,
       s.name  AS student,
       cl.name AS cls,
       co.name AS course,
       t.name  AS teacher,
       co.credit,
       sc.score,
       CASE
         WHEN sc.score IS NULL THEN '未出分'
         WHEN sc.score < 60   THEN '待补考'
         WHEN sc.score >= 90  THEN '优秀'
         WHEN sc.score >= 80  THEN '良好'
         ELSE '及格'
       END     AS rating
  FROM scores sc
  JOIN students s  ON s.sid = sc.sid
  JOIN courses  co ON co.id = sc.course_id
  JOIN teachers t  ON t.id = co.teacher_id
  LEFT JOIN classes cl ON cl.id = s.class_id;
