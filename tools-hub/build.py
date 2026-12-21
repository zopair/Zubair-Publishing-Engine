#!/usr/bin/env python3
"""Builds index.html from tools.json. Run: python3 build.py
Adding a tool = add one entry to tools.json + create tools/<slug>.html, then run this."""
import json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(os.path.join(ROOT, 'tools.json'), encoding='utf-8'))
tools = data['tools']

cats, seen = [], set()
for t in tools:
    if t['cat'] not in seen:
        seen.add(t['cat']); cats.append((t['cat'], t['cat_en']))

def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
             .replace('"', '&quot;'))

cards = []
for t in tools:
    missing = not os.path.exists(os.path.join(ROOT, 'tools', t['slug'] + '.html'))
    if missing:
        print('WARN: tools/%s.html is missing' % t['slug'], file=sys.stderr)
    key = ' '.join([t['ar'], t['en'], t['desc_ar'], t['desc_en'], t['cat'], t['cat_en']]).lower()
    cards.append(
        '    <a class="card" href="tools/{slug}.html" data-cat="{cat}" data-key="{key}">\n'
        '      <span class="ico">{icon}</span>\n'
        '      <span class="t"><span class="nm" data-en="{en}">{ar}</span>'
        '<span class="ds" data-en="{den}">{dar}</span></span>\n'
        '      <span class="cat">{cat}</span>\n'
        '    </a>'.format(
            slug=esc(t['slug']), cat=esc(t['cat']), key=esc(key), icon=t['icon'],
            en=esc(t['en']), ar=esc(t['ar']), den=esc(t['desc_en']), dar=esc(t['desc_ar'])))

chips = ['    <button class="chip on" data-cat="*" data-en="All tools">كل الأدوات</button>']
for ar, en in cats:
    chips.append('    <button class="chip" data-cat="{a}" data-en="{e}">{a}</button>'.format(a=esc(ar), e=esc(en)))

html = '''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0b1014">
<title>أدوات ZOPAIR — تعمل في المتصفح</title>
<meta name="description" content="أدوات مجانية تعمل في المتصفح: تنظيف النص العربي، ضغط الصور، JSON، CSV، QR، دمج PDF. مفيش رفع لأي سيرفر.">
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="top">
  <h1 data-en="ZOPAIR Tools">أدوات ZOPAIR</h1>
  <button class="lang" id="langBtn">EN</button>
</header>
<div class="wrap">
  <div class="hero">
    <h2 data-en="Tools that work right now">أدوات شغّالة على طول</h2>
    <p data-en="Open a tool, paste or upload, take the result. Everything runs on your phone — nothing is uploaded to any server.">افتح الأداة، الصق أو ارفع الملف، وخد النتيجة. كل حاجة بتتنفذ على جهازك، ومفيش أي حاجة بتترفع لأي سيرفر.</p>
  </div>
  <div class="searchbar">
    <input id="q" type="text" autocomplete="off" placeholder="ابحث عن أداة…" data-ph-en="Search a tool…">
  </div>
  <div class="chips" id="chips">
%CHIPS%
  </div>
  <div class="grid" id="grid">
%CARDS%
  </div>
  <p class="note" id="empty" style="display:none" data-en="Nothing matches that search.">مفيش أداة بالبحث ده.</p>
  <footer>
    <span data-en="Free and open source. No account, no tracking, no paid service. Works offline once the page is open.">مجاني ومفتوح المصدر. بدون حساب، بدون تتبّع، بدون أي خدمة مدفوعة. يشتغل أوفلاين بعد ما الصفحة تفتح.</span>
    <br><span data-en="Updated">آخر تحديث</span> %UPDATED%
  </footer>
</div>
<script src="assets/common.js"></script>
<script>
(function(){
  var q = document.getElementById('q'), grid = document.getElementById('grid'),
      chips = document.getElementById('chips'), empty = document.getElementById('empty'),
      cards = [].slice.call(grid.querySelectorAll('.card')), cat = '*';
  function apply(){
    var s = (q.value || '').trim().toLowerCase(), shown = 0;
    cards.forEach(function(c){
      var okCat = (cat === '*' || c.dataset.cat === cat);
      var okQ = !s || c.dataset.key.indexOf(s) !== -1;
      var show = okCat && okQ;
      c.style.display = show ? '' : 'none';
      if (show) shown++;
    });
    empty.style.display = shown ? 'none' : '';
  }
  q.addEventListener('input', apply);
  chips.addEventListener('click', function(e){
    var b = e.target.closest('.chip'); if(!b) return;
    [].forEach.call(chips.querySelectorAll('.chip'), function(x){ x.classList.remove('on'); });
    b.classList.add('on'); cat = b.dataset.cat; apply();
  });
})();
</script>
</body>
</html>
'''
html = (html.replace('%CARDS%', '\n'.join(cards))
            .replace('%CHIPS%', '\n'.join(chips))
            .replace('%UPDATED%', esc(data.get('updated', ''))))
open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf-8').write(html)
print('index.html written: %d tools, %d categories' % (len(tools), len(cats)))
