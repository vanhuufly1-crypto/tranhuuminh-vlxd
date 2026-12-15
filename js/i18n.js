/* ============================================================
   i18n.js — Bộ chuyển đổi 3 ngôn ngữ (VI / EN / ZH) cho website
   Trần Hữu Minh VLXD. Tự thêm nút chuyển ngôn ngữ nổi, tự dịch
   mọi phần tử có class "i18n" (data-en / data-zh), ghi nhớ lựa
   chọn của khách bằng localStorage.
   Thêm <script src="/js/i18n.js" defer></script> trước </body>
   là dùng được ngay, không cần sửa gì thêm.
   ============================================================ */
(function () {
  'use strict';

  var LANGS = {
    vi: { flag: '🇻🇳', label: 'VI' },
    en: { flag: '🇬🇧', label: 'EN' },
    zh: { flag: '🇨🇳', label: '中文' }
  };
  var STORAGE_KEY = 'thm_lang';

  function getLang() {
    try {
      var saved = localStorage.getItem(STORAGE_KEY);
      if (saved && LANGS[saved]) return saved;
    } catch (e) {}
    return 'vi';
  }

  function saveLang(lang) {
    try { localStorage.setItem(STORAGE_KEY, lang); } catch (e) {}
  }

  function applyLang(lang) {
    if (!LANGS[lang]) lang = 'vi';
    var nodes = document.querySelectorAll('.i18n');
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (!el.dataset.vi) {
        // Lưu bản gốc tiếng Việt lần đầu tiên để có thể quay lại
        el.dataset.vi = el.innerHTML;
      }
      if (lang === 'vi') {
        el.innerHTML = el.dataset.vi;
      } else if (el.dataset[lang]) {
        el.innerHTML = el.dataset[lang];
      } else {
        el.innerHTML = el.dataset.vi;
      }
    }
    document.documentElement.setAttribute('lang', lang === 'zh' ? 'zh-CN' : lang);
    var btns = document.querySelectorAll('.i18n-switch-btn');
    for (var j = 0; j < btns.length; j++) {
      var b = btns[j];
      if (b.getAttribute('data-lang') === lang) b.classList.add('active');
      else b.classList.remove('active');
    }
    saveLang(lang);
  }

  function buildSwitcher() {
    if (document.getElementById('i18n-switcher')) return;
    var wrap = document.createElement('div');
    wrap.id = 'i18n-switcher';
    wrap.setAttribute('style',
      'position:fixed;top:10px;right:10px;z-index:99999;display:flex;' +
      'gap:4px;background:rgba(255,255,255,.96);border:1px solid #ddd;' +
      'border-radius:20px;padding:4px;box-shadow:0 2px 10px rgba(0,0,0,.15);' +
      'font-family:Arial,sans-serif;');
    Object.keys(LANGS).forEach(function (code) {
      var b = document.createElement('button');
      b.className = 'i18n-switch-btn';
      b.setAttribute('data-lang', code);
      b.type = 'button';
      b.textContent = LANGS[code].flag + ' ' + LANGS[code].label;
      b.setAttribute('style',
        'border:none;background:transparent;padding:5px 9px;border-radius:16px;' +
        'font-size:12px;font-weight:700;cursor:pointer;color:#333;white-space:nowrap;');
      b.addEventListener('click', function () {
        applyLang(this.getAttribute('data-lang'));
      });
      wrap.appendChild(b);
    });
    var style = document.createElement('style');
    style.textContent = '.i18n-switch-btn.active{background:#e74c3c;color:#fff !important}' +
      '@media (max-width:480px){#i18n-switcher{top:auto;bottom:80px;right:8px}' +
      '.i18n-switch-btn{font-size:11px;padding:4px 7px}}';
    document.head.appendChild(style);
    document.body.appendChild(wrap);
  }

  function init() {
    buildSwitcher();
    applyLang(getLang());
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Cho phép gọi lại thủ công nếu trang có nội dung nạp động (AJAX...)
  window.THM_I18N = { applyLang: applyLang, getLang: getLang };
})();
