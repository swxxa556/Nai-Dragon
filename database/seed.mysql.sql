-- ============================================================
-- 初始演示数据（MySQL 版，和前端演示版看到的内容一致）
-- 每个 INSERT 都带 ON DUPLICATE KEY UPDATE：记录已存在就按新值覆盖，
-- 所以这个文件可以反复执行，效果相当于 SQLite 版的 INSERT OR REPLACE。
-- 注意不要用 MySQL 的 REPLACE INTO：它会先删行再插入，会触发外键级联删除。
-- ============================================================

-- ---------- 设置信息：校名、版本号、更新时间 ----------
INSERT INTO meta (`key`, `value`) VALUES
	('school',         '奶國奶龍大學'),
	('schema_version', 'v1'),
	('term',           '2026 秋'),
	('updated_at',     '2026-10-12 09:00')
ON DUPLICATE KEY UPDATE `value` = VALUES(`value`);

-- ---------- 导师 ----------
INSERT INTO teachers (id, name, account, title) VALUES
	('t-meng', '奶萌导师', 'T1001', '抱抱工程学教授'),
	('t-shu',  '奶鼠导师', 'T1002', '田野吉他讲师'),
	('t-dan',  '奶蛋导师', 'T1003', '温泉学研究员')
ON DUPLICATE KEY UPDATE
	name = VALUES(name), account = VALUES(account), title = VALUES(title);

-- ---------- 班级 ----------
INSERT INTO classes (id, name, grade) VALUES
	('M2401', '萌系 2401', '2024 级'),
	('C2402', '传播 2402', '2024 级'),
	('L2403', '生活 2403', '2024 级')
ON DUPLICATE KEY UPDATE name = VALUES(name), grade = VALUES(grade);

-- ---------- 课程 ----------
INSERT INTO courses (id, name, teacher_id, credit, term, sort_order) VALUES
	('hug',    '抱抱工程学',       't-meng', 3, '2026 秋', 1),
	('stare',  '瞪眼艺术导论',     't-meng', 2, '2026 秋', 2),
	('phone',  '电话亭社会学导论', 't-shu',  3, '2026 秋', 3),
	('guitar', '田野吉他：三个和弦', 't-shu', 1, '2026 秋', 4),
	('spa',    '温泉学导论',       't-dan',  3, '2026 秋', 5),
	('cake',   '蛋糕奶油工程',     't-dan',  2, '2026 秋', 6)
ON DUPLICATE KEY UPDATE
	name = VALUES(name), teacher_id = VALUES(teacher_id), credit = VALUES(credit),
	term = VALUES(term), sort_order = VALUES(sort_order);

-- ---------- 学生 ----------
INSERT INTO students (sid, name, class_id, status, last_seen, sort_order) VALUES
	('2024591827', '奶小萌', 'M2401', 'ok',   '今天 09:12', 1),
	('2024591828', '奶小鼠', 'C2402', 'ok',   '昨天 16:40', 2),
	('2024591829', '奶小蛋', 'L2403', 'warn', '3 天前',     3),
	('2024591830', '奶小皇', 'M2401', 'ok',   '今天 08:55', 4),
	('2024591831', '奶小蓝', 'L2403', 'ok',   '昨天 21:07', 5)
ON DUPLICATE KEY UPDATE
	name = VALUES(name), class_id = VALUES(class_id), status = VALUES(status),
	last_seen = VALUES(last_seen), sort_order = VALUES(sort_order);

-- ---------- 成绩（score 为 NULL = 选了课但还没出分，不是 0 分） ----------
INSERT INTO scores (sid, course_id, score, note, updated_at) VALUES
	-- 奶小萌
	('2024591827', 'hug',    92.5, NULL, '2026-10-12 09:00'),
	('2024591827', 'stare',  88.0, NULL, '2026-10-12 09:00'),
	('2024591827', 'phone',  76.0, NULL, '2026-10-12 09:00'),
	('2024591827', 'guitar', NULL, NULL, '2026-10-12 09:00'),
	('2024591827', 'spa',    NULL, NULL, '2026-10-12 09:00'),
	('2024591827', 'cake',   NULL, NULL, '2026-10-12 09:00'),
	-- 奶小鼠
	('2024591828', 'hug',    84.0, NULL, '2026-10-12 09:00'),
	('2024591828', 'stare',  NULL, NULL, '2026-10-12 09:00'),
	('2024591828', 'phone',  90.0, NULL, '2026-10-12 09:00'),
	('2024591828', 'guitar', 95.0, NULL, '2026-10-12 09:00'),
	('2024591828', 'spa',    NULL, NULL, '2026-10-12 09:00'),
	('2024591828', 'cake',   NULL, NULL, '2026-10-12 09:00'),
	-- 奶小蛋
	('2024591829', 'hug',    58.0, NULL, '2026-10-12 09:00'),
	('2024591829', 'stare',  62.0, NULL, '2026-10-12 09:00'),
	('2024591829', 'phone',  NULL, NULL, '2026-10-12 09:00'),
	('2024591829', 'guitar', NULL, NULL, '2026-10-12 09:00'),
	('2024591829', 'spa',    71.0, NULL, '2026-10-12 09:00'),
	('2024591829', 'cake',   46.0, NULL, '2026-10-12 09:00'),
	-- 奶小皇
	('2024591830', 'hug',    78.0, NULL, '2026-10-12 09:00'),
	('2024591830', 'stare',  81.0, NULL, '2026-10-12 09:00'),
	('2024591830', 'phone',  69.0, NULL, '2026-10-12 09:00'),
	('2024591830', 'guitar', NULL, NULL, '2026-10-12 09:00'),
	('2024591830', 'spa',    88.0, NULL, '2026-10-12 09:00'),
	('2024591830', 'cake',   NULL, NULL, '2026-10-12 09:00'),
	-- 奶小蓝
	('2024591831', 'hug',    55.5, NULL, '2026-10-12 09:00'),
	('2024591831', 'stare',  61.0, NULL, '2026-10-12 09:00'),
	('2024591831', 'phone',  73.0, NULL, '2026-10-12 09:00'),
	('2024591831', 'guitar', 66.0, NULL, '2026-10-12 09:00'),
	('2024591831', 'spa',    NULL, NULL, '2026-10-12 09:00'),
	('2024591831', 'cake',   92.0, NULL, '2026-10-12 09:00')
ON DUPLICATE KEY UPDATE
	score = VALUES(score), note = VALUES(note), updated_at = VALUES(updated_at);

-- ---------- 留言 ----------
INSERT INTO messages (id, sid, who, body, time_label, created_at, replied, reply, sort_order) VALUES
	('m1', '2024591829', '奶小蛋', '想换到奶蛋导师的温泉学导论，还来得及吗？',           '10 分钟前', '2026-10-12 08:50', 0, NULL, 1),
	('m2', '2024591827', '奶小萌', '老师，周报可以补交吗？上周在照顾生病的金鱼。',       '2 小时前',  '2026-10-12 07:00', 0, NULL, 2),
	('m3', '2024591831', '奶小蓝', '吉他课的三和弦谱子能发一份电子版吗？',               '6 小时前',  '2026-10-12 03:00', 0, NULL, 3),
	('m4', '2024591830', '奶小皇', '宿舍楼的热水今天不太热，报修单已经提交了。',         '昨天 20:14','2026-10-11 20:14', 1, NULL, 4)
ON DUPLICATE KEY UPDATE
	sid = VALUES(sid), who = VALUES(who), body = VALUES(body),
	time_label = VALUES(time_label), created_at = VALUES(created_at),
	replied = VALUES(replied), reply = VALUES(reply), sort_order = VALUES(sort_order);
