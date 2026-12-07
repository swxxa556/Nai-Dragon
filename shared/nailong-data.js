/*
 * 奶國奶龍大學 · 成绩数据层
 * 管一份成绩数据（课程、学生、留言），教师端和学生端读写的是同一份，
 * 老师录完成绩，学生页刷新就能看到。
 * 数据放哪由下面 CONFIG 决定：'local' 存 localStorage（浏览器本地存储），'api' 走后端接口。
 */
(function (global) {
	'use strict';

	var CONFIG = {
		mode: 'api',                   // 'local' 演示用 | 'api' 走后端
		apiBase: 'http://127.0.0.1:8787',  // Python 后端（app/main.py）
		endpoints: { load: '/grades' },
		storeKey: 'nailong-grades-v1'
	};

	// 演示数据：老师端录入会改动 students[*].scores，学生端只读
	var SEED = {
		updatedAt: '2026-10-12 09:00',
		courses: [
			{ id: 'hug', name: '抱抱工程学', teacher: '奶萌导师', credit: 3 },
			{ id: 'stare', name: '瞪眼艺术导论', teacher: '奶萌导师', credit: 2 },
			{ id: 'phone', name: '电话亭社会学导论', teacher: '奶鼠导师', credit: 3 },
			{ id: 'guitar', name: '田野吉他：三个和弦', teacher: '奶鼠导师', credit: 1 },
			{ id: 'spa', name: '温泉学导论', teacher: '奶蛋导师', credit: 3 },
			{ id: 'cake', name: '蛋糕奶油工程', teacher: '奶蛋导师', credit: 2 }
		],
		students: [
			{
				sid: '2024591827', name: '奶小萌', cls: '萌系 2401', status: 'ok', last: '今天 09:12',
				scores: { hug: 92.5, stare: 88, phone: 76, guitar: null, spa: null, cake: null }
			},
			{
				sid: '2024591828', name: '奶小鼠', cls: '传播 2402', status: 'ok', last: '昨天 16:40',
				scores: { hug: 84, stare: null, phone: 90, guitar: 95, spa: null, cake: null }
			},
			{
				sid: '2024591829', name: '奶小蛋', cls: '生活 2403', status: 'warn', last: '3 天前',
				scores: { hug: 58, stare: 62, phone: null, guitar: null, spa: 71, cake: 46 }
			},
			{
				sid: '2024591830', name: '奶小皇', cls: '萌系 2401', status: 'ok', last: '今天 08:55',
				scores: { hug: 78, stare: 81, phone: 69, guitar: null, spa: 88, cake: null }
			},
			{
				sid: '2024591831', name: '奶小蓝', cls: '生活 2403', status: 'ok', last: '昨天 21:07',
				scores: { hug: 55.5, stare: 61, phone: 73, guitar: 66, spa: null, cake: 92 }
			}
		],
		messages: [
			{ id: 'm1', who: '奶小蛋', sid: '2024591829', time: '10 分钟前', text: '想换到奶蛋导师的温泉学导论，还来得及吗？', replied: false },
			{ id: 'm2', who: '奶小萌', sid: '2024591827', time: '2 小时前', text: '老师，周报可以补交吗？上周在照顾生病的金鱼。', replied: false },
			{ id: 'm3', who: '奶小蓝', sid: '2024591831', time: '6 小时前', text: '吉他课的三和弦谱子能发一份电子版吗？', replied: false },
			{ id: 'm4', who: '奶小皇', sid: '2024591830', time: '昨天 20:14', text: '宿舍楼的热水今天不太热，报修单已经提交了。', replied: true }
		],
		notes: {}
	};

	function clone(value) {
		return JSON.parse(JSON.stringify(value));
	}

	function firstMatch(list, predicate) {
		for (var i = 0; i < list.length; i++) {
			if (predicate(list[i])) return list[i];
		}
		return null;
	}

	/** 把存下来的数据合并到当前种子结构上，加减字段都不会炸 */
	function normalize(raw) {
		var data = clone(SEED);
		if (!raw || typeof raw !== 'object') return data;

		if (Array.isArray(raw.courses) && raw.courses.length > 0) {
			data.courses = raw.courses;
		}

		if (Array.isArray(raw.students)) {
			// 以保存的名单为准：新增的会加进来，删掉的会消失，改过的字段会覆盖。
			data.students = raw.students.map(function (row) {
				if (!row || typeof row.sid !== 'string') return null;
				var seedStudent = firstMatch(SEED.students, function (item) { return item.sid === row.sid; });
				var student = clone(seedStudent || { sid: row.sid, name: '', cls: '', status: 'ok', last: '—', scores: {} });

				if (typeof row.name === 'string') student.name = row.name;
				if (typeof row.cls === 'string') student.cls = row.cls;
				if (typeof row.last === 'string') student.last = row.last;
				if (row.status === 'warn' || row.status === 'ok') student.status = row.status;
				if (row.scores && typeof row.scores === 'object') {
					Object.keys(row.scores).forEach(function (key) {
						student.scores[key] = row.scores[key];
					});
				}
				return student;
			}).filter(Boolean);
		}

		if (Array.isArray(raw.messages)) {
			// 同样以保存的名单为准：学生新提交的留言会保留，删掉的会消失。
			data.messages = raw.messages.map(function (row) {
				if (!row || typeof row.id !== 'string') return null;
				var seedMessage = firstMatch(SEED.messages, function (item) { return item.id === row.id; });
				var message = clone(seedMessage || { id: row.id, who: '匿名同学', sid: '', time: '刚刚', text: '', replied: false });

				if (typeof row.who === 'string') message.who = row.who;
				if (typeof row.sid === 'string') message.sid = row.sid;
				if (typeof row.time === 'string') message.time = row.time;
				if (typeof row.text === 'string') message.text = row.text;
				if (typeof row.createdAt === 'string') message.createdAt = row.createdAt;
				if (typeof row.reply === 'string') message.reply = row.reply;
				if (typeof row.replied === 'boolean') message.replied = row.replied;

				return message;
			}).filter(Boolean);
		}

		if (raw.notes && typeof raw.notes === 'object') {
			Object.keys(raw.notes).forEach(function (key) { data.notes[key] = raw.notes[key]; });
		}

		if (typeof raw.updatedAt === 'string') data.updatedAt = raw.updatedAt;

		return data;
	}

	function readLocal() {
		var raw = null;
		try {
			raw = JSON.parse(localStorage.getItem(CONFIG.storeKey) || 'null');
		} catch (error) {
			raw = null;
		}
		return normalize(raw);
	}

	function writeLocal(data) {
		try {
			localStorage.setItem(CONFIG.storeKey, JSON.stringify(data));
		} catch (error) {
			/* 隐私模式 / 空间不足：忽略 */
		}
	}

	function isApi() {
		return CONFIG.mode === 'api' && CONFIG.apiBase !== '';
	}

	/** 统一请求入口：有 NailongAuth 时走带令牌的 authFetch（自动加 Authorization + 处理 401），否则退回普通 fetch */
	function request(url, options) {
		var fetcher = (global.NailongAuth && typeof global.NailongAuth.authFetch === 'function')
			? global.NailongAuth.authFetch
			: global.fetch;
		return fetcher(url, options);
	}

	/* ---------------- 对外接口 ---------------- */

	/** 读整份数据（Promise） */
	function load() {
		if (isApi()) {
			return request(CONFIG.apiBase + CONFIG.endpoints.load, { credentials: 'include' })
				.then(function (response) { return response.json(); })
				.then(function (payload) { return normalize(payload); });
		}
		return Promise.resolve(readLocal());
	}

	/** 写整份数据（Promise） */
	function persist(data) {
		data.updatedAt = new Date().toISOString().slice(0, 16).replace('T', ' ');
		if (isApi()) {
			return request(CONFIG.apiBase + CONFIG.endpoints.load, {
				method: 'PUT',
				credentials: 'include',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(data)
			}).then(function () { return data; });
		}
		writeLocal(data);
		return Promise.resolve(data);
	}

	/** 录一门课的成绩；score 传 null 表示清空 */
	function saveScore(sid, courseId, score, note) {
		return load().then(function (data) {
			var student = firstMatch(data.students, function (row) { return row.sid === sid; });
			if (!student) return data;

			student.scores[courseId] = (score === null || score === '') ? null : score;

			var key = sid + ':' + courseId;
			if (typeof note === 'string') {
				if (note === '') {
					delete data.notes[key];
				} else {
					data.notes[key] = note;
				}
			}

			return persist(data);
		});
	}

	/** 留言标记已回复 / 恢复 */
	function toggleReply(messageId) {
		return load().then(function (data) {
			var message = firstMatch(data.messages, function (row) { return row.id === messageId; });
			if (message) message.replied = !message.replied;
			return persist(data);
		});
	}

	/** 学生提交留言（学生页「联系我们」表单走这里），新留言排在最前面 */
	function addMessage(input) {
		var content = String((input && input.content) || '').trim();
		if (content === '') {
			return Promise.reject(new Error('EMPTY'));
		}

		return load().then(function (data) {
			data.messages.unshift({
				id: 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
				who: String((input && input.name) || '').trim() || '匿名同学',
				sid: String((input && input.sid) || '').trim(),
				time: '刚刚',
				text: content,
				replied: false,
				createdAt: new Date().toISOString()
			});
			return persist(data);
		});
	}

	/** 某个学生的平均分（只算已出分的） */
	function averageOf(student) {
		var values = [];
		Object.keys(student.scores || {}).forEach(function (key) {
			var value = student.scores[key];
			if (typeof value === 'number' && !isNaN(value)) values.push(value);
		});
		if (values.length === 0) return null;
		var sum = values.reduce(function (total, value) { return total + value; }, 0);
		return Math.round((sum / values.length) * 10) / 10;
	}

	/** 已出分科目数 / 总科目数 */
	function progressOf(student, courses) {
		var total = courses.length;
		var done = courses.filter(function (course) {
			var value = (student.scores || {})[course.id];
			return typeof value === 'number' && !isNaN(value);
		}).length;
		return { done: done, total: total };
	}

	/** 某门课的班级平均（演示数据里就是这台机器上的所有学生） */
	function classAverage(data, courseId) {
		var values = [];
		data.students.forEach(function (student) {
			var value = (student.scores || {})[courseId];
			if (typeof value === 'number' && !isNaN(value)) values.push(value);
		});
		if (values.length === 0) return null;
		var sum = values.reduce(function (total, value) { return total + value; }, 0);
		return Math.round((sum / values.length) * 10) / 10;
	}

	/** 新增一个学生（学号重复会抛 Error('DUPLICATE')） */
	function addStudent(student) {
		return load().then(function (data) {
			if (firstMatch(data.students, function (row) { return row.sid === student.sid; })) {
				throw new Error('DUPLICATE');
			}
			data.students.push({
				sid: student.sid,
				name: student.name || '',
				cls: student.cls || '',
				status: student.status === 'warn' ? 'warn' : 'ok',
				last: student.last || '—',
				scores: {}
			});
			return persist(data);
		});
	}

	/** 编辑学生资料（学号不改，其余字段可改） */
	function updateStudent(sid, fields) {
		return load().then(function (data) {
			var student = firstMatch(data.students, function (row) { return row.sid === sid; });
			if (!student) return data;

			if (typeof fields.name === 'string') student.name = fields.name;
			if (typeof fields.cls === 'string') student.cls = fields.cls;
			if (typeof fields.last === 'string') student.last = fields.last;
			if (fields.status === 'warn' || fields.status === 'ok') student.status = fields.status;

			return persist(data);
		});
	}

	/** 删除学生（连同该生的成绩备注一起清掉，并解绑他留下的留言） */
	function removeStudent(sid) {
		return load().then(function (data) {
			data.students = data.students.filter(function (row) { return row.sid !== sid; });
			// 该生留下的留言要解绑 sid（置空），否则整份 PUT 时留言会指向已删学生、撞外键导致删除失败
			(data.messages || []).forEach(function (message) {
				if (message.sid === sid) message.sid = '';
			});
			Object.keys(data.notes || {}).forEach(function (key) {
				if (key.indexOf(sid + ':') === 0) delete data.notes[key];
			});
			return persist(data);
		});
	}


	global.NailongData = {
		CONFIG: CONFIG,
		seed: clone(SEED),
		load: load,
		persist: persist,
		saveScore: saveScore,
		toggleReply: toggleReply,
		addMessage: addMessage,
		addStudent: addStudent,
		updateStudent: updateStudent,
		removeStudent: removeStudent,
		averageOf: averageOf,
		progressOf: progressOf,
		classAverage: classAverage
	};
})(window);
