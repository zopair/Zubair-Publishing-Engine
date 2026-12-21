const { JSDOM } = require('jsdom');
const path = require('path');

let pass = 0, fail = 0;
function ok(cond, name, extra) {
  if (cond) { pass++; console.log('  PASS  ' + name); }
  else { fail++; console.log('  FAIL  ' + name + (extra !== undefined ? '  -> ' + extra : '')); }
}
async function open(file) {
  const dom = await JSDOM.fromFile(path.join(__dirname, '..', file), {
    runScripts: 'dangerously', resources: 'usable', pretendToBeVisual: true,
  });
  await new Promise(r => dom.window.addEventListener('load', r));
  return dom;
}

(async () => {
  console.log('index.html');
  {
    const dom = await open('index.html');
    const d = dom.window.document;
    const cards = d.querySelectorAll('.card');
    ok(cards.length === 8, '8 tool cards', cards.length);
    const hrefs = [...cards].map(c => c.getAttribute('href'));
    ok(hrefs.includes('tools/shorts.html'), 'shorts is on the index');
    ok(hrefs.every(h => h.startsWith('tools/')), 'cards link to tools, not repos');
    const q = d.getElementById('q');
    q.value = 'قص';
    q.dispatchEvent(new dom.window.Event('input'));
    const vis = [...cards].filter(c => c.style.display !== 'none').map(c => c.getAttribute('href'));
    ok(vis.includes('tools/video-trim.html'), 'arabic search "قص" finds the trim tool', vis.join(','));
    q.value = 'gif';
    q.dispatchEvent(new dom.window.Event('input'));
    ok([...cards].filter(c => c.style.display !== 'none').length === 1, 'search "gif" -> 1');
    q.value = '';
    q.dispatchEvent(new dom.window.Event('input'));
    const chip = [...d.querySelectorAll('.chip')].find(c => c.dataset.cat === 'فيديو');
    chip.click();
    ok([...cards].filter(c => c.style.display !== 'none').length === 3, 'video chip -> 3 tools');
  }

  console.log('caption.html');
  {
    const dom = await open('tools/caption.html');
    const w = dom.window, d = w.document;
    d.getElementById('inp').value = 'أَهْلاً   بِكُمْ ،،  فِي ٢٠٢٦  \n\n\n\nوظيفة عن بعد !!\n';
    d.getElementById('go').click();
    const out = d.getElementById('out').textContent;
    ok(out === 'اهلا بكم، في 2026\n\nوظيفة عن بعد!', 'cleans arabic caption', JSON.stringify(out));
    ok(/حروف/.test(d.getElementById('stat').textContent), 'counts characters');
    const wrapped = w.__t.clean('كلمة '.repeat(40), { tash: false, unify: false, punct: false, lines: false, wrap: true });
    ok(wrapped.split('\n').length > 1, 'wraps long lines');
  }

  console.log('hashtags.html');
  {
    const dom = await open('tools/hashtags.html');
    const w = dom.window, d = w.document;
    const tags = w.__t.build();
    ok(tags.split(' ').length >= 5, 'builds hashtags', tags.split(' ').length);
    ok(/#وظائف/.test(tags), 'has the jobs tag');
    ok(/#سوشيال_ميديا/.test(tags), 'keyword becomes a hashtag with underscore', tags);
    ok(w.__t.tagify('سوشيال ميديا!') === '#سوشيال_ميديا', 'tagify strips punctuation');
    d.getElementById('num').value = '6';
    const few = w.__t.build();
    ok(few.split(' ').length === 6, 'respects the count', few.split(' ').length);
  }

  console.log('titles.html');
  {
    const dom = await open('tools/titles.html');
    const w = dom.window, d = w.document;
    w.__t.build();
    const txt = d.getElementById('out').textContent;
    ok(/مدير سوشيال ميديا/.test(txt), 'titles use the job title');
    ok(/20four7VA/.test(txt), 'titles use the company');
    ok(d.querySelectorAll('#out .out').length >= 5, 'produces several blocks', d.querySelectorAll('#out .out').length);
    const titleBlocks = [...d.querySelectorAll('#out .stat')].slice(0, 5);
    ok(titleBlocks.length >= 3, 'each block has a character count');
  }

  console.log('qr.html');
  {
    const dom = await open('tools/qr.html');
    const w = dom.window;
    ok(typeof w.qrcode === 'function', 'qr library loaded');
    const q = w.qrcode(0, 'M');
    q.addData('مرحبا');
    q.make();
    ok(q.getModuleCount() >= 21, 'qr builds a matrix', q.getModuleCount());
  }

  console.log('shorts.html');
  {
    const dom = await open('tools/shorts.html');
    const w = dom.window;
    ok(typeof w.ENGINE === 'object', 'engine loaded');
    ok(typeof w.ENGINE.exportMp4 === 'function' && typeof w.ENGINE.exportRecorder === 'function', 'both export paths exist');
    const wrapped = w.ENGINE.wrapLines({ measureText: s => ({ width: s.length * 10 }) }, 'كلمة كلمة كلمة كلمة', 100);
    ok(wrapped.length >= 2, 'wrapLines splits text', wrapped.length);
  }

  console.log('\n' + pass + ' passed, ' + fail + ' failed');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('harness error', e); process.exit(2); });
