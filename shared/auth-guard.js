/*
 * 登录守卫 + 令牌管理（前端演示版，配合后端 /api/user/* 接口）
 * - 登录页调 NailongAuth.apiLogin / apiRegister：调后端登录/注册接口，成功后把 token 存进 localStorage；
 * - 受保护页调 NailongAuth.requireRole(['teacher'])：没登录（缺身份或令牌）就跳回登录页；
 * - 后续请求统一走 NailongAuth.authFetch：自动带上 Authorization: <token>，遇 401 自动清登录态并回登录页；
 * - 退出：清身份 + 令牌，回登录页。
 * 注意：令牌是否有效由后端接口确认，前端只负责携带与失效处理。
 */
(function (global) {
	'use strict';

	var ROLE_KEY = 'nailong-role';
	var ACCOUNT_KEY = 'nailong-account';
	var TOKEN_KEY = 'nailong-token';
	var USER_KEY = 'nailong-user';

	var LOGIN_PAGE = '/login/login.html';

	// 后端地址：与 shared/nailong-data.js 的 apiBase 保持一致（Python 后端 app/main.py）
	var API_BASE = 'http://127.0.0.1:8787';
	var ENDPOINTS = {
		login: '/api/user/login',
		register: '/api/user/register',
		info: '/api/user/info'
	};

	// 离线演示兜底：后端尚未提供认证接口或未启动时，用内置演示账号放行，保证静态页面仍能演示。
	// 后端接口就绪后把这里改为 false 即可彻底关闭。
	var DEMO_FALLBACK = true;
	var DEMO_ACCOUNTS = {
		student: { account: '2024591827', password: '123456' },
		teacher: { account: 'admin', password: 'admin' }
	};

	function read(key) {
		try { return global.localStorage.getItem(key); } catch (error) { return null; }
	}
	function write(key, value) {
		try { global.localStorage.setItem(key, value); } catch (error) { /* 隐私模式忽略 */ }
	}
	function remove(key) {
		try { global.localStorage.removeItem(key); } catch (error) { /* 忽略 */ }
	}

	function parseUser() {
		try { return JSON.parse(read(USER_KEY) || 'null'); } catch (error) { return null; }
	}

	/** 当前登录信息：{ role, account, token, user }；未登录时字段为 null */
	function current() {
		return { role: read(ROLE_KEY), account: read(ACCOUNT_KEY), token: read(TOKEN_KEY), user: parseUser() };
	}

	function getToken() { return read(TOKEN_KEY); }
	function getUser() { return parseUser(); }
	function isLoggedIn() { return !!read(TOKEN_KEY); }

	/** 当前登录者的学号：优先 userInfo.username（后端登录返回），退回本地记录的账号 */
	function currentSid() {
		var user = parseUser();
		if (user) {
			var sid = user.username || user.sid || user.account;
			if (sid) return String(sid);
		}
		var account = read(ACCOUNT_KEY);
		return account ? String(account) : null;
	}

	/** 当前登录者的显示名：昵称优先 */
	function currentName() {
		var user = parseUser();
		return (user && (user.nickname || user.name || user.username)) || null;
	}

	/** 登录成功：记下身份 + 令牌 + 用户信息 */
	function login(role, account, token, userInfo) {
		write(ROLE_KEY, role);
		write(ACCOUNT_KEY, account);
		if (token) write(TOKEN_KEY, token);
		if (userInfo) { try { write(USER_KEY, JSON.stringify(userInfo)); } catch (error) { /* 忽略 */ } }
	}

	function clearAuth() {
		remove(ROLE_KEY); remove(ACCOUNT_KEY); remove(TOKEN_KEY); remove(USER_KEY);
	}

	/** 退出：清身份和令牌后回登录页 */
	function logout() {
		clearAuth();
		global.location.href = LOGIN_PAGE;
	}

	/** 令牌校验失败：清登录态并带 reason 回登录页 */
	function redirectToLogin(reason) {
		clearAuth();
		var from = global.location.pathname + global.location.search;
		var suffix = '?from=' + encodeURIComponent(from);
		if (reason) suffix += '&reason=' + encodeURIComponent(reason);
		global.location.replace(LOGIN_PAGE + suffix);
	}

	/** 构造带 Authorization 的请求头（后端 get_current_user 兼容裸 token 与 Bearer 前缀） */
	function authHeaders(extra) {
		var headers = {};
		if (extra) { for (var k in extra) { if (Object.prototype.hasOwnProperty.call(extra, k)) headers[k] = extra[k]; } }
		var token = getToken();
		if (token) headers['Authorization'] = token;
		return headers;
	}

	/**
	 * 带令牌的 fetch：后续所有需要鉴权的请求都走这里。
	 * 401 → 令牌失效：清登录态、跳登录页，并抛出可识别错误。
	 */
	function authFetch(url, options) {
		options = options || {};
		options.headers = authHeaders(options.headers);
		if (!options.credentials) options.credentials = 'include';
		return global.fetch(url, options).then(function (response) {
			if (response.status === 401) {
				redirectToLogin('expired');
				var err = new Error('UNAUTHORIZED');
				err.status = 401;
				err.unauthorized = true;
				throw err;
			}
			return response;
		});
	}

	function parseJsonSafe(response) {
		return response.text().then(function (text) {
			try { return text ? JSON.parse(text) : null; } catch (error) { return null; }
		});
	}

	function postJson(pathname, body) {
		return global.fetch(API_BASE + pathname, {
			method: 'POST',
			credentials: 'include',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body)
		}).then(function (response) {
			return parseJsonSafe(response).then(function (payload) {
				return { status: response.status, ok: response.ok, payload: payload };
			});
		});
	}

	/** 从后端响应里取出 token / userInfo，兼容 {code,message,data} 与直接结构 */
	function extractAuth(payload) {
		if (!payload || typeof payload !== 'object') {
			return { token: '', userInfo: null, codeOk: false, message: '' };
		}
		var data = (payload.data && typeof payload.data === 'object') ? payload.data : payload;
		var token = data.token || data.access_token || '';
		var userInfo = data.userInfo || data.user_info || data.user || null;
		var message = payload.message || payload.msg || '';
		var codeOk = (payload.code === undefined) || payload.code === 200 || payload.code === 0;
		return { token: token, userInfo: userInfo, codeOk: codeOk, message: message };
	}

	function messageOf(result) {
		var payload = result.payload;
		if (payload && typeof payload === 'object') {
			return payload.message || payload.msg || payload.detail || '';
		}
		return '';
	}

	function demoFallback(kind, role, account, password) {
		if (!DEMO_FALLBACK) return Promise.resolve(null);
		var demo = DEMO_ACCOUNTS[role];
		if (!demo) return Promise.resolve(null);
		if (kind === 'register') {
			return Promise.resolve({ ok: false, message: '当前为离线演示模式（后端未启动），暂不能注册新账号，请先启动后端服务', demo: true, network: true });
		}
		if (account !== demo.account || password !== demo.password) {
			return Promise.resolve({ ok: false, message: '连不上后端服务；离线演示模式只支持演示账号（' + demo.account + '）', demo: true, network: true });
		}
		var token = 'demo-' + role + '-' + Date.now().toString(36);
		login(role, account, token, { username: account, role: role, demo: true });
		return Promise.resolve({ ok: true, message: '登录成功（离线演示模式）', token: token, demo: true });
	}

	/** 登录：调后端 /api/user/login；成功后保存 token（+ userInfo） */
	function apiLogin(account, password, role) {
		return postJson(ENDPOINTS.login, { username: account, password: password, role: role })
			.then(function (result) {
				if (result.status === 404 || result.status === 502 || result.status === 0) {
					return demoFallback('login', role, account, password).then(function (demo) {
						return demo || { ok: false, message: '后端还没有可用的登录接口（HTTP ' + result.status + '）', network: true };
					});
				}
				var auth = extractAuth(result.payload);
				if (result.ok && auth.codeOk && auth.token) {
					login(role, account, auth.token, auth.userInfo);
					return { ok: true, message: auth.message || '登录成功', token: auth.token, userInfo: auth.userInfo };
				}
				return { ok: false, message: messageOf(result) || (result.status === 400 ? '账号或密码不对哦' : '登录失败（HTTP ' + result.status + '）') };
			})
			.catch(function () {
				return demoFallback('login', role, account, password).then(function (demo) {
					return demo || { ok: false, message: '连不上后端服务（' + API_BASE + '），请确认后端已启动后重试', network: true };
				});
			});
	}

	/** 注册：调后端 /api/user/register；若后端返回 token 则视为注册即登录 */
	function apiRegister(account, password, role) {
		return postJson(ENDPOINTS.register, { username: account, password: password, role: role })
			.then(function (result) {
				if (result.status === 404 || result.status === 502 || result.status === 0) {
					return demoFallback('register', role, account, password).then(function (demo) {
						return demo || { ok: false, message: '后端还没有可用的注册接口（HTTP ' + result.status + '）', network: true };
					});
				}
				var auth = extractAuth(result.payload);
				if (result.ok && auth.codeOk) {
					if (auth.token) login(role, account, auth.token, auth.userInfo);
					return { ok: true, message: auth.message || '注册成功', token: auth.token || '', userInfo: auth.userInfo };
				}
				return { ok: false, message: messageOf(result) || ('注册失败（HTTP ' + result.status + '）') };
			})
			.catch(function () {
				return demoFallback('register', role, account, password).then(function (demo) {
					return demo || { ok: false, message: '连不上后端服务（' + API_BASE + '），请确认后端已启动后重试', network: true };
				});
			});
	}

	/** 主动校验当前令牌是否有效（可选）：GET /api/user/info，401 由 authFetch 处理 */
	function verifyToken() {
		if (!getToken()) return Promise.resolve(false);
		return authFetch(API_BASE + ENDPOINTS.info, { method: 'GET' })
			.then(function (response) {
				if (!response.ok) return false;
				return parseJsonSafe(response).then(function (payload) {
					var auth = extractAuth(payload);
					if (auth.userInfo) { try { write(USER_KEY, JSON.stringify(auth.userInfo)); } catch (error) { /* 忽略 */ } }
					return true;
				});
			})
			.catch(function () { return false; });
	}

	/**
	 * 受保护页面调用：身份不在 allowed（如 ['teacher']）里、或没有令牌，就跳回登录页。
	 * 返回 true 表示放行，false 表示已经在跳转。
	 */
	function requireRole(allowed) {
		var role = read(ROLE_KEY);
		var token = read(TOKEN_KEY);
		if (role && token && allowed.indexOf(role) !== -1) {
			return true;
		}
		var from = global.location.pathname + global.location.search;
		global.location.replace(LOGIN_PAGE + '?from=' + encodeURIComponent(from));
		return false;
	}

	// ---------- 退出：清身份 + 跳登录页 ----------
	function onDocumentClick(event) {
		var handled = global.__nailongHandledExit === true;
		var canceled = global.__nailongCanceledExit === true;

		if (handled || canceled) {
			clearExitFlags();
			if (handled) { clearAuth(); }
			return;
		}

		var node = event.target;
		while (node && node !== global.document) {
			if (node.getAttribute && node.getAttribute('data-exit') !== null) {
				clearAuth();
				global.location.replace(LOGIN_PAGE);
				return;
			}
			node = node.parentNode;
		}
	}

	function clearExitFlags() {
		global.__nailongHandledExit = false;
		global.__nailongCanceledExit = false;
	}

	global.document.addEventListener('click', onDocumentClick, false);

	function markExitHandled() { global.__nailongHandledExit = true; }
	function markExitCanceled() { global.__nailongCanceledExit = true; }

	global.NailongAuth = {
		LOGIN_PAGE: LOGIN_PAGE,
		API_BASE: API_BASE,
		ENDPOINTS: ENDPOINTS,
		current: current,
		getToken: getToken,
		getUser: getUser,
		isLoggedIn: isLoggedIn,
		currentSid: currentSid,
		currentName: currentName,
		login: login,
		logout: logout,
		authHeaders: authHeaders,
		authFetch: authFetch,
		apiLogin: apiLogin,
		apiRegister: apiRegister,
		verifyToken: verifyToken,
		requireRole: requireRole,
		markExitHandled: markExitHandled,
		markExitCanceled: markExitCanceled
	};
})(window);
