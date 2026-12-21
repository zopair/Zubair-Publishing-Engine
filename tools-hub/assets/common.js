/* ZOPAIR Tools — shared helpers. No external requests. */
(function () {
  var KEY = 'ft_lang';

  function setLang(l) {
    var html = document.documentElement;
    html.lang = l;
    html.dir = l === 'ar' ? 'rtl' : 'ltr';
    var nodes = document.querySelectorAll('[data-en]');
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      if (el.dataset.ar === undefined) el.dataset.ar = el.textContent;
      el.textContent = (l === 'en') ? el.dataset.en : el.dataset.ar;
    }
    var ph = document.querySelectorAll('[data-ph-en]');
    for (var j = 0; j < ph.length; j++) {
      var p = ph[j];
      if (p.dataset.phAr === undefined) p.dataset.phAr = p.getAttribute('placeholder') || '';
      p.setAttribute('placeholder', (l === 'en') ? p.dataset.phEn : p.dataset.phAr);
    }
    var btn = document.getElementById('langBtn');
    if (btn) btn.textContent = (l === 'en') ? 'ع' : 'EN';
    try { localStorage.setItem(KEY, l); } catch (e) {}
  }

  function getLang() {
    try { return localStorage.getItem(KEY) || 'ar'; } catch (e) { return 'ar'; }
  }

  window.T = {
    lang: getLang,
    setLang: setLang,
    toggle: function () { setLang(getLang() === 'ar' ? 'en' : 'ar'); },
    toast: function (msg) {
      var t = document.getElementById('toast');
      if (!t) { t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; document.body.appendChild(t); }
      t.textContent = msg;
      t.classList.add('show');
      clearTimeout(window.__tt);
      window.__tt = setTimeout(function () { t.classList.remove('show'); }, 1600);
    },
    copy: function (text, okMsg, badMsg) {
      function fallback() {
        var ta = document.createElement('textarea');
        ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) {}
        document.body.removeChild(ta);
        window.T.toast(ok ? (okMsg || 'تم النسخ') : (badMsg || 'النسخ مش متاح — حدد النص وانسخه'));
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { window.T.toast(okMsg || 'تم النسخ'); }, fallback);
      } else { fallback(); }
    },
    download: function (blob, name) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = name;
      document.body.appendChild(a); a.click();
      setTimeout(function () { document.body.removeChild(a); URL.revokeObjectURL(url); }, 1200);
    },
    downloadText: function (text, name, mime) {
      window.T.download(new Blob([text], { type: mime || 'text/plain;charset=utf-8' }), name);
    },
    bytes: function (n) {
      if (n < 1024) return n + ' B';
      if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
      return (n / 1048576).toFixed(2) + ' MB';
    },
    readText: function (file, cb) {
      var r = new FileReader();
      r.onload = function () { cb(String(r.result)); };
      r.readAsText(file, 'utf-8');
    },
    readDataURL: function (file, cb) {
      var r = new FileReader();
      r.onload = function () { cb(String(r.result)); };
      r.readAsDataURL(file);
    },
    esc: function (s) {
      return String(s).replace(/[&<>"']/g, function (c) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
      });
    }
  };

  document.addEventListener('DOMContentLoaded', function () {
    var b = document.getElementById('langBtn');
    if (b) b.addEventListener('click', function () { window.T.toggle(); });
    if (getLang() === 'en') setLang('en');
  });
})();
