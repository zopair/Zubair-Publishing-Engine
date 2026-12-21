import json
from playwright.sync_api import sync_playwright

JS = """
async () => {
  const out = {hasVideoEncoder: typeof VideoEncoder !== 'undefined', hasAudioEncoder: typeof AudioEncoder !== 'undefined', video: {}, audio: {}, recorder: {}};
  const tryv = async (codec) => {
    try { const s = await VideoEncoder.isConfigSupported({codec, width:720, height:1280, bitrate:2000000, framerate:30}); return !!s.supported; } catch(e){ return 'err'; }
  };
  out.video.avc_baseline = await tryv('avc1.42001E');
  out.video.avc_main = await tryv('avc1.4D401F');
  out.video.avc_high = await tryv('avc1.640028');
  out.video.vp8 = await tryv('vp8');
  out.video.vp09 = await tryv('vp09.00.10.08');
  const trya = async (codec) => {
    try { const s = await AudioEncoder.isConfigSupported({codec, sampleRate:48000, numberOfChannels:2, bitrate:128000}); return !!s.supported; } catch(e){ return 'err'; }
  };
  out.audio.aac = await trya('mp4a.40.2');
  out.audio.opus = await trya('opus');
  ['video/mp4;codecs=avc1.42001E','video/mp4','video/webm;codecs=vp8','video/webm;codecs=vp9','video/webm;codecs=vp8,opus'].forEach(t => {
    try { out.recorder[t] = MediaRecorder.isTypeSupported(t); } catch(e) { out.recorder[t] = 'err'; }
  });
  out.ua = navigator.userAgent.slice(0, 100);
  return out;
}
"""

with sync_playwright() as p:
    for name, kw in [('chrome', {'channel': 'chrome'}), ('chromium-headless', {})]:
        try:
            b = p.chromium.launch(**kw)
        except Exception as e:
            print(name, 'launch failed:', str(e)[:160])
            continue
        pg = b.new_page()
        pg.goto('about:blank')
        print('===', name, json.dumps(pg.evaluate(JS), ensure_ascii=False))
        b.close()
