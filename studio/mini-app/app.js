/* ZOPAIR AI VIDEO STUDIO — Mini App
   One interface, two layers: the AI studio (this file) and the eight browser
   tools in ../tools-hub/. The studio talks to the engine API; it never claims a
   render it did not get back. */
(() => {
  'use strict';

  const I18N = {
    ar: {
      'engine.checking': 'جارٍ فحص المحرك…',
      'engine.offline': 'المحرك غير متصل',
      'engine.online': 'المحرك متصل',
      'home.title': 'استوديو الفيديو',
      'home.sub': 'اكتب الوصف، اختر الإعدادات، واضغط إنشاء. كل حاجة من التليفون.',
      'home.toolsLink': 'أدوات المحتوى الثمانية (تعمل داخل المتصفح) ←',
      'home.recent': 'آخر المشاريع',
      'home.all': 'الكل',
      'studio.auto': 'وضع تلقائي',
      'studio.prompt': 'وصف الفيديو',
      'studio.promptHint': 'اكتب بالعربي أو الإنجليزي — كل جملة تتحول لمشهد.',
      'studio.image': 'صورة مرجعية',
      'studio.audio': 'موسيقى (اختياري)',
      'studio.style': 'النمط',
      'studio.aspect': 'نسبة العرض',
      'studio.resolution': 'الدقة',
      'studio.duration': 'المدة',
      'studio.language': 'اللغة',
      'studio.voice': 'الصوت',
      'studio.advanced': 'إعدادات متقدمة',
      'studio.scenes': 'عدد المشاهد',
      'studio.autoShort': 'تلقائي',
      'studio.brand': 'اسم العلامة (أعلى الشاشة)',
      'studio.engine': 'المحرك',
      'studio.burn': 'حرق الترجمة على الفيديو',
      'studio.preview': 'معاينة تقسيم المشاهد قبل الإنشاء',
      'studio.generate': 'GENERATE VIDEO',
      'studio.generateHint': 'المحرك المتصل هو اللي بينفّذ',
      'style.auto': 'تلقائي', 'style.cinematic': 'سينمائي', 'style.luxury': 'فخم',
      'style.bold': 'جريء', 'style.clean': 'نظيف',
      'lang.auto': 'تلقائي', 'voice.auto': 'تلقائي', 'voice.none': 'بدون تعليق',
      'engine.local': 'Composer محلي (بدون GPU)',
      'engine.kaggle': 'Kaggle GPU (Wan / LTX)',
      'job.title': 'جاري الإنشاء',
      'job.download': 'تنزيل الفيديو',
      'job.srt': 'الترجمة SRT',
      'job.retry': 'إعادة المحاولة',
      'job.new': 'مشروع جديد',
      'history.title': 'سجل المشاريع',
      'settings.title': 'إعدادات المحرك',
      'settings.hint': 'المحرك خدمة صغيرة تشغّل التوليد. عنوانه هنا، والمفتاح لا يُخزَّن في المتصفح.',
      'settings.url': 'عنوان المحرك',
      'settings.test': 'اختبار الاتصال',
      'settings.engines': 'المحركات المتاحة',
      'nav.home': 'الرئيسية', 'nav.studio': 'إنشاء', 'nav.history': 'السجل', 'nav.settings': 'المحرك',
      'stage.plan': 'تحليل الفكرة وتقسيم المشاهد',
      'stage.narration': 'التعليق الصوتي',
      'stage.music': 'الموسيقى',
      'stage.scenes': 'توليد المشاهد',
      'stage.audio': 'المونتاج الصوتي',
      'stage.mux': 'تجميع الفيديو',
      'stage.qc': 'فحص الجودة',
      'stage.done': 'تم',
      'stage.dispatch': 'إرسال المهمة للمحرك',
      'stage.generate': 'توليد المشاهد',
      'stage.assemble': 'تجميع المشاهد',
      'stage.voice': 'التعليق الصوتي',
      'stage.start': 'بدء',
      'stage.queued': 'في الطابور',
      'msg.noengine': 'المحرك مش متصل. افتح تبويب «المحرك» وحط عنوانه، أو شغّله بالأمر الموثّق في الريبو.',
      'msg.emptyPrompt': 'اكتب وصف الفيديو الأول.',
      'msg.planFail': 'تعذّرت المعاينة — المحرك مش متصل.',
      'msg.failed': 'فشل الإنشاء',
      'msg.copy': 'المهمة اتسجلت',
      'badge.ready': 'جاهز',
      'badge.gpu': 'يحتاج GPU',
      'job.done': 'تم الإنشاء',
      'job.failed': 'فشل',
      'job.queued': 'في الطابور',
      'job.running': 'جاري التنفيذ',
      'scene.regen': 'إعادة',
    },
    en: {
      'engine.checking': 'checking engine…',
      'engine.offline': 'engine offline',
      'engine.online': 'engine online',
      'home.title': 'Video Studio',
      'home.sub': 'Describe it, pick the settings, press generate. All from your phone.',
      'home.toolsLink': 'The eight browser tools →',
      'home.recent': 'Recent projects',
      'home.all': 'All',
      'studio.auto': 'Auto mode',
      'studio.prompt': 'Video description',
      'studio.promptHint': 'Arabic or English — every sentence becomes a scene.',
      'studio.image': 'Reference image',
      'studio.audio': 'Music (optional)',
      'studio.style': 'Style',
      'studio.aspect': 'Aspect',
      'studio.resolution': 'Resolution',
      'studio.duration': 'Duration',
      'studio.language': 'Language',
      'studio.voice': 'Voice',
      'studio.advanced': 'Advanced',
      'studio.scenes': 'Scenes',
      'studio.autoShort': 'auto',
      'studio.brand': 'Brand line (top)',
      'studio.engine': 'Engine',
      'studio.burn': 'Burn subtitles',
      'studio.preview': 'Preview the scene split first',
      'studio.generate': 'GENERATE VIDEO',
      'studio.generateHint': 'Runs on the connected engine',
      'style.auto': 'auto', 'style.cinematic': 'cinematic', 'style.luxury': 'luxury',
      'style.bold': 'bold', 'style.clean': 'clean',
      'lang.auto': 'auto', 'voice.auto': 'auto', 'voice.none': 'none',
      'engine.local': 'Local composer (no GPU)',
      'engine.kaggle': 'Kaggle GPU (Wan / LTX)',
      'job.title': 'Generating',
      'job.download': 'Download',
      'job.srt': 'Subtitles SRT',
      'job.retry': 'Retry',
      'job.new': 'New project',
      'history.title': 'Projects',
      'settings.title': 'Engine settings',
      'settings.hint': 'The engine is a small service that renders. Its URL goes here; no key is stored in the browser.',
      'settings.url': 'Engine URL',
      'settings.test': 'Test connection',
      'settings.engines': 'Available engines',
      'nav.home': 'Home', 'nav.studio': 'Create', 'nav.history': 'History', 'nav.settings': 'Engine',
      'stage.plan': 'Analysing and splitting scenes',
      'stage.narration': 'Voiceover',
      'stage.music': 'Music',
      'stage.scenes': 'Rendering scenes',
      'stage.audio': 'Audio mix',
      'stage.mux': 'Muxing',
      'stage.qc': 'Quality check',
      'stage.done': 'Done',
      'stage.dispatch': 'Dispatching to the engine',
      'stage.generate': 'Generating scenes',
      'stage.assemble': 'Assembling',
      'stage.voice': 'Voiceover',
      'stage.start': 'start',
      'stage.queued': 'queued',
      'msg.noengine': 'Engine offline. Open the Engine tab and set its URL, or start it with the documented command.',
      'msg.emptyPrompt': 'Write the video description first.',
      'msg.planFail': 'Preview needs the engine, which is offline.',
      'msg.failed': 'Render failed',
      'msg.copy': 'job created',
      'badge.ready': 'ready',
      'badge.gpu': 'needs GPU',
      'job.done': 'rendered',
      'job.failed': 'failed',
      'job.queued': 'queued',
      'job.running': 'running',
      'scene.regen': 'redo',
    }
  };

  const TOOLS = [
    { id: 'text2video', ic: '🎬', ar: 'إنشاء فيديو من وصف نصي', en: 'Text to video', gpu: false },
    { id: 'image2video', ic: '🖼️', ar: 'تحويل صورة إلى فيديو', en: 'Image to video', gpu: false, needsImage: true },
    { id: 'multiscene', ic: '🎞️', ar: 'فيديو من عدة مشاهد', en: 'Multi-scene video', gpu: false },
    { id: 'animate', ic: '💫', ar: 'تحريك شخصية أو صورة', en: 'Animate a character', gpu: true },
    { id: 'avatar', ic: '🗣️', ar: 'مذيع / Avatar', en: 'Presenter / avatar', gpu: true },
    { id: 'voiceover', ic: '🎙️', ar: 'تعليق صوتي ودبلجة', en: 'Voiceover and dubbing', gpu: false },
    { id: 'smartedit', ic: '✂️', ar: 'المونتاج الذكي', en: 'Smart editing', gpu: false },
    { id: 'subtitles', ic: '💬', ar: 'الترجمة التلقائية', en: 'Auto subtitles', gpu: false },
    { id: 'enhance', ic: '✨', ar: 'تحسين الفيديو', en: 'Enhance video', gpu: true },
    { id: 'quicktools', ic: '⚡', ar: 'أدوات الفيديو السريعة', en: 'Quick video tools', gpu: false },
  ];

  const STAGES = ['plan', 'narration', 'music', 'scenes', 'audio', 'mux', 'qc'];

  const state = {
    lang: localStorage.getItem('zvs.lang') || 'ar',
    engineUrl: localStorage.getItem('zvs.engineUrl') || '',
    online: false,
    mode: 'text2video',
    auto: true,
    jobId: null,
    poll: null,
    history: JSON.parse(localStorage.getItem('zvs.history') || '[]'),
    engines: [],
  };

  const $ = (s) => document.querySelector(s);
  const t = (k) => (I18N[state.lang] && I18N[state.lang][k]) || (I18N.ar[k] || k);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function applyLang() {
    document.documentElement.lang = state.lang;
    document.documentElement.dir = state.lang === 'ar' ? 'rtl' : 'ltr';
    $('#btn-lang').textContent = state.lang === 'ar' ? 'EN' : 'ع';
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const k = el.getAttribute('data-i18n');
      if (I18N[state.lang] && I18N[state.lang][k]) el.textContent = I18N[state.lang][k];
    });
    renderTools();
    renderRecent();
  }

  function screen(name) {
    ['home', 'studio', 'job', 'history', 'settings'].forEach((s) => {
      $('#screen-' + s).hidden = s !== name;
    });
    document.querySelectorAll('.tabbar button').forEach((b) => {
      b.classList.toggle('active', b.dataset.nav === name);
    });
    window.scrollTo({ top: 0 });
  }

  // ---------- engine API
  async function api(path, opts) {
    if (!state.engineUrl) throw new Error(t('msg.noengine'));
    const url = state.engineUrl.replace(/\/$/, '') + path;
    const res = await fetch(url, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts || {}));
    if (!res.ok) {
      let detail = res.status;
      try { detail = (await res.json()).error || detail; } catch (e) {}
      throw new Error(String(detail));
    }
    return res.json();
  }

  async function checkEngine() {
    const pill = $('#engine-pill');
    if (!state.engineUrl) {
      state.online = false;
      pill.classList.remove('on');
      pill.querySelector('span').textContent = t('engine.offline');
      $('#generate-hint').textContent = t('msg.noengine');
      return;
    }
    try {
      const health = await api('/api/health');
      state.online = true;
      pill.classList.add('on');
      pill.querySelector('span').textContent = t('engine.online');
      $('#generate-hint').textContent = `${health.engine} · ${health.env.cpu_count} CPU · ${health.env.mem_total_mb}MB`;
      const engines = await api('/api/engines');
      state.drivers = engines.drivers || [];
      state.models = engines.models || {};
      state.hardware = engines.hardware || {};
      renderEngines(health);
    } catch (e) {
      state.online = false;
      pill.classList.remove('on');
      pill.querySelector('span').textContent = t('engine.offline');
      $('#generate-hint').textContent = t('msg.noengine');
    }
  }

  // ---------- render helpers
  function renderTools() {
    $('#tools').innerHTML = TOOLS.map((tool) => {
      const label = state.lang === 'ar' ? tool.ar : tool.en;
      const sub = state.lang === 'ar' ? tool.en : tool.ar;
      const badge = tool.gpu ? `<span class="badge gpu">${t('badge.gpu')}</span>` : `<span class="badge">${t('badge.ready')}</span>`;
      return `<button class="tool" data-tool="${tool.id}">
        <span class="tool-top"><span class="ic">${tool.ic}</span>${badge}</span>
        <span><b>${esc(label)}</b><small>${esc(sub)}</small></span></button>`;
    }).join('');
    document.querySelectorAll('[data-tool]').forEach((b) => {
      b.onclick = () => openStudio(b.dataset.tool);
    });
  }

  function openStudio(mode) {
    state.mode = mode || 'text2video';
    const tool = TOOLS.find((x) => x.id === state.mode) || TOOLS[0];
    $('#mode-badge').textContent = state.lang === 'ar' ? tool.ar : tool.en;
    screen('studio');
  }

  function jobCard(job) {
    const when = job.created ? new Date(job.created * 1000).toLocaleString(state.lang === 'ar' ? 'ar-EG' : 'en-GB') : '';
    const prompt = (job.spec && job.spec.prompt) || '';
    return `<button class="job-card" data-job="${esc(job.id)}">
      <span class="thumb"></span>
      <span style="flex:1;min-width:0">
        <b>${esc(prompt.slice(0, 60) || job.id)}</b>
        <small>${esc(when)} · ${esc(job.status)}${job.qc && job.qc.passed ? ' · QC ✓' : ''}</small>
      </span></button>`;
  }

  function renderRecent() {
    const list = state.history.slice(0, 4);
    $('#recent-list').innerHTML = list.length
      ? list.map(jobCard).join('')
      : `<p class="hint">${state.lang === 'ar' ? 'لسه مفيش مشاريع.' : 'No projects yet.'}</p>`;
    $('#history-list').innerHTML = state.history.length
      ? state.history.map(jobCard).join('')
      : `<p class="hint">${state.lang === 'ar' ? 'لسه مفيش مشاريع.' : 'No projects yet.'}</p>`;
    document.querySelectorAll('[data-job]').forEach((b) => {
      b.onclick = () => openJob(b.dataset.job);
    });
  }

  function renderEngines(health) {
    const box = $('#engines-list');
    if (!box) return;
    const drivers = state.drivers || [];
    const modelRows = Object.entries(state.models || {}).map(([id, m]) => `
      <div class="engine-row">
        <b>${esc(id)}</b>
        <span class="st ${(m.min_vram_gb || 0) <= ((state.hardware || {}).vram_gb || 0) ? '' : 'off'}">${m.min_vram_gb}GB+</span>
        <small>${esc(m.code_license)} · weights: ${esc(m.weights_license)}</small>
        <small>${esc(m.arabic_prompt || '')} · ${m.max_seconds}s @ ${m.fps}fps</small>
      </div>`).join('');
    box.innerHTML = drivers.map((e) => `
      <div class="engine-row">
        <b>driver: ${esc(e.id)}</b>
        <span class="st ${e.available ? '' : 'off'}">${e.available ? 'available' : 'unavailable'}</span>
        <small>${esc(e.reason || '')}</small>
      </div>`).join('') + modelRows;
    if (health) {
      $('#engine-info').innerHTML = `<span class="ok">engine ${esc(health.engine)}</span>
        <span>${health.env.cpu_count} CPU</span><span>${health.env.mem_total_mb} MB RAM</span>
        <span>GPU: ${health.env.gpu_devices.length ? health.env.gpu_devices.join(',') : 'none'}</span>
        <span>voice ar: ${health.voice_ar ? 'yes' : 'no'}</span>`;
    }
  }

  function renderPlan(plan, target, editable) {
    const box = $(target);
    box.innerHTML = (plan.scenes || []).map((s, i) => `
      <div class="scene-row">
        <span class="n">${i + 1}</span>
        <span class="t"><b>${esc(s.headline)}</b><small>${esc(s.motion)} · ${Number(s.duration).toFixed(1)}s · ${esc(s.palette || '')}</small></span>
        ${editable ? `<button class="link-btn" data-regen="${i}">${t('scene.regen')}</button>` : ''}
      </div>`).join('');
    if (editable) {
      box.querySelectorAll('[data-regen]').forEach((b) => {
        b.onclick = () => regenerate(Number(b.dataset.regen));
      });
    }
  }

  // ---------- job flow
  function specFromForm() {
    return {
      mode: state.mode,
      prompt: $('#prompt').value.trim(),
      style: $('#style').value,
      aspect: $('#aspect').value,
      resolution: $('#resolution').value,
      duration: Number($('#duration').value),
      language: $('#language').value,
      voice: $('#voice').value,
      brand: $('#brand').value,
      burn_subtitles: $('#burn').checked,
      engine: $('#engine').value,
    };
  }

  async function previewPlan() {
    const spec = specFromForm();
    if (!spec.prompt) return;
    try {
      const plan = await api('/api/plan', { method: 'POST', body: JSON.stringify(spec) });
      renderPlan(plan, '#plan-preview', false);
    } catch (e) {
      $('#plan-preview').innerHTML = `<p class="hint">${t('msg.planFail')}</p>`;
    }
  }

  async function generate() {
    const err = $('#studio-error');
    err.hidden = true;
    const spec = specFromForm();
    if (!spec.prompt) {
      err.textContent = t('msg.emptyPrompt');
      err.hidden = false;
      return;
    }
    $('#btn-generate').disabled = true;
    try {
      const res = await api('/api/jobs', { method: 'POST', body: JSON.stringify(spec) });
      state.jobId = res.id;
      const entry = { id: res.id, status: 'queued', spec, created: Date.now() / 1000 };
      state.history.unshift(entry);
      state.history = state.history.slice(0, 50);
      localStorage.setItem('zvs.history', JSON.stringify(state.history));
      renderRecent();
      openJob(res.id);
    } catch (e) {
      err.textContent = String(e.message || e);
      err.hidden = false;
    } finally {
      $('#btn-generate').disabled = false;
    }
  }

  function openJob(id) {
    state.jobId = id;
    screen('job');
    $('#job-result').hidden = true;
    $('#job-plan').innerHTML = '';
    $('#job-stages').innerHTML = STAGES.map((s) => `<li data-stage="${s}"><span class="dot"></span><span>${t('stage.' + s)}</span></li>`).join('');
    $('#job-bar').style.width = '0%';
    $('#job-status').textContent = t('job.queued');
    pollJob();
  }

  async function pollJob() {
    if (state.poll) clearTimeout(state.poll);
    if (!state.jobId) return;
    try {
      const job = await api('/api/jobs/' + state.jobId);
      paintJob(job);
      if (job.status === 'done' || job.status === 'failed') return;
    } catch (e) { /* keep polling through a blip */ }
    state.poll = setTimeout(pollJob, 2000);
  }

  function paintJob(job) {
    const pct = Number(job.progress || 0);
    $('#job-bar').style.width = pct + '%';
    $('#job-status').textContent = job.status === 'done' ? t('job.done')
      : job.status === 'failed' ? t('job.failed')
      : job.status === 'running' ? t('job.running') : t('job.queued');
    $('#job-msg').textContent = job.message || '';
    const active = job.stage;
    document.querySelectorAll('#job-stages li').forEach((li) => {
      const idx = STAGES.indexOf(li.dataset.stage);
      const act = STAGES.indexOf(active);
      li.classList.toggle('done', act > idx || job.status === 'done');
      li.classList.toggle('active', act === idx && job.status === 'running');
    });
    const entry = state.history.find((h) => h.id === job.id);
    if (entry) { entry.status = job.status; localStorage.setItem('zvs.history', JSON.stringify(state.history)); }

    if (job.status === 'done') {
      const base = state.engineUrl.replace(/\/$/, '');
      $('#job-video').src = `${base}/api/jobs/${job.id}/video`;
      $('#btn-download').href = `${base}/api/jobs/${job.id}/video`;
      $('#btn-srt').href = `${base}/api/jobs/${job.id}/subtitles`;
      $('#job-result').hidden = false;
      const qc = job.qc || { checks: {} };
      $('#job-qc').innerHTML = Object.entries(qc.checks || {}).map(([k, v]) =>
        `<span class="${v.ok ? 'ok' : 'bad'}">${esc(k)}: ${esc(Array.isArray(v.value) ? v.value.length : v.value)}</span>`).join('')
        + `<span class="ok">duration: ${Number(qc.duration || 0).toFixed(2)}s</span>`
        + `<span class="ok">size: ${(Number(qc.size_bytes || 0) / 1048576).toFixed(2)}MB</span>`;
      api('/api/jobs/' + job.id + '/plan').then((plan) => renderPlan(plan, '#job-plan', true)).catch(() => {});
    }
    if (job.status === 'failed') {
      $('#job-msg').textContent = `${t('msg.failed')}: ${job.message || ''}`;
    }
  }

  async function regenerate(index) {
    try {
      await api(`/api/jobs/${state.jobId}/scenes/${index}`, { method: 'POST', body: JSON.stringify({}) });
      $('#job-video').src = `${state.engineUrl.replace(/\/$/, '')}/api/jobs/${state.jobId}/video?t=${Date.now()}`;
    } catch (e) { /* surfaced through the job message next poll */ }
  }

  async function retry() {
    try {
      const res = await api(`/api/jobs/${state.jobId}/retry`, { method: 'POST', body: '{}' });
      openJob(res.id);
    } catch (e) {}
  }

  // ---------- wiring
  function wire() {
    $('#btn-lang').onclick = () => {
      state.lang = state.lang === 'ar' ? 'en' : 'ar';
      localStorage.setItem('zvs.lang', state.lang);
      applyLang();
      checkEngine();
    };
    $('#btn-settings').onclick = () => { screen('settings'); $('#engine-url').value = state.engineUrl; };
    $('#btn-history').onclick = () => screen('history');
    document.querySelectorAll('.tabbar button').forEach((b) => {
      b.onclick = () => {
        if (b.dataset.nav === 'studio') return openStudio(state.mode);
        if (b.dataset.nav === 'settings') $('#engine-url').value = state.engineUrl;
        screen(b.dataset.nav);
      };
    });
    $('#btn-auto').onclick = () => {
      state.auto = !state.auto;
      $('#btn-auto').setAttribute('aria-pressed', String(state.auto));
      ['#style', '#aspect', '#resolution', '#duration', '#language'].forEach((sel) => {
        $(sel).disabled = state.auto;
      });
      if (state.auto) { $('#style').value = 'auto'; $('#language').value = 'auto'; $('#aspect').value = '9:16'; $('#resolution').value = '720p'; }
    };
    $('#btn-generate').onclick = generate;
    $('#btn-plan').onclick = previewPlan;
    $('#btn-retry').onclick = retry;
    $('#btn-new').onclick = () => openStudio(state.mode);
    $('#btn-test').onclick = async () => {
      state.engineUrl = $('#engine-url').value.trim().replace(/\/$/, '');
      localStorage.setItem('zvs.engineUrl', state.engineUrl);
      await checkEngine();
      renderEngines(null);
    };
    $('#engine-url').addEventListener('change', () => {
      state.engineUrl = $('#engine-url').value.trim().replace(/\/$/, '');
      localStorage.setItem('zvs.engineUrl', state.engineUrl);
      checkEngine();
    });
  }

  // ---------- boot
  document.addEventListener('DOMContentLoaded', () => {
    wire();
    applyLang();
    $('#engine-url').value = state.engineUrl;
    checkEngine();
    const tg = window.Telegram && window.Telegram.WebApp;
    if (tg) {
      try {
        tg.ready();
        tg.expand();
        tg.setHeaderColor && tg.setHeaderColor('#070b16');
        const start = (tg.initDataUnsafe && tg.initDataUnsafe.start_param) || '';
        if (start && TOOLS.some((x) => x.id === start)) openStudio(start);
      } catch (e) {}
    }
    setInterval(() => { if (!state.jobId) checkEngine(); }, 30000);
  });

  window.ZVS = { state, TOOLS, I18N };
})();
