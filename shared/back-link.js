/* 「返回」按钮：看用户从哪进来，就返回哪去。
   从首页进来 → 返回首页；从学生页进来或直接输网址 → 返回学生页。 */
(function () {
  'use strict';

  var link = document.getElementById('back-link');
  if (!link) return;

  // ---- 配置：入口页文件名 → 返回目标 ----
  var ENTRIES = {
    'next.html': { href: '../next/next.html', label: '返 回 首 页' },
    'index.html': { href: 'index.html', label: '返 回 学 生 页' }
  };

  var FALLBACK = ENTRIES['index.html'];
  var STORE_KEY = 'nailong-back-entry';

  function fileName(href) {
    if (!href) return '';
    try {
      return new URL(href, location.href).pathname.split('/').pop();
    } catch (error) {
      return '';
    }
  }

  function isSameSite(href) {
    if (!href) return false;
    try {
      return new URL(href, location.href).origin === location.origin;
    } catch (error) {
      return false;
    }
  }

  // ---- 1. 先看 referrer（上一个页面的网址）：这次是从哪个入口进来的 ----
  var referrer = document.referrer || '';
  var referrerPage = fileName(referrer);
  var entry = null;

  if (isSameSite(referrer) && ENTRIES[referrerPage]) {
    entry = referrerPage;
    try { sessionStorage.setItem(STORE_KEY, entry); } catch (error) { /* 忽略 */ }
  }

  // ---- 2. referrer 没有（站内二次跳转、或被浏览器省略）时，用记下的来路 ----
  if (!entry) {
    try {
      var saved = sessionStorage.getItem(STORE_KEY);
      if (saved && ENTRIES[saved]) entry = saved;
    } catch (error) { /* 忽略 */ }
  }

  // ---- 3. 应用结果 ----
  var target = ENTRIES[entry] || FALLBACK;
  link.href = target.href;
  link.textContent = target.label;
})();
