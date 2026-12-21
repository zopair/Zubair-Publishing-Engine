import os, subprocess, sys, time, json
from playwright.sync_api import sync_playwright

ROOT = '/workspace/ft'
BASE = 'http://127.0.0.1:8767/'
OUT = '/tmp/bt'
os.makedirs(OUT, exist_ok=True)

# --- test assets -----------------------------------------------------------
from PIL import Image, ImageDraw
import math, struct, wave

img = Image.new('RGB', (1080, 1920), (24, 40, 60))
d = ImageDraw.Draw(img)
for i in range(0, 1920, 40):
    d.line([(0, i), (1080, i)], fill=(30 + i // 40, 60, 90), width=2)
d.ellipse([200, 500, 880, 1180], fill=(45, 212, 191))
img.save(OUT + '/bg.jpg', quality=90)

with wave.open(OUT + '/music.wav', 'w') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(44100)
    frames = bytearray()
    for i in range(44100 * 12):
        v = int(8000 * math.sin(2 * math.pi * 220 * i / 44100))
        frames += struct.pack('<h', v)
    w.writeframes(bytes(frames))
print('assets ready')

results = []
def check(name, cond, extra=''):
    results.append((name, bool(cond), extra))
    print(('  PASS  ' if cond else '  FAIL  ') + name + (('  -> ' + str(extra)) if extra and not cond else ''))

def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', '-show_streams', path],
                         capture_output=True, text=True).stdout
    return json.loads(out)

srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8767', '--bind', '127.0.0.1'],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome')
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
        pg = ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE + 'tools/shorts.html', wait_until='load')
        time.sleep(1.0)
        caps = pg.evaluate("window.__t.getCaps()")
        print('caps:', json.dumps(caps))
        check('caps detected', caps and (caps['webcodecs'] or caps['recorder']), caps)
        check('badge shown', pg.inner_text('#cap') != '', pg.inner_text('#cap'))

        # silent 10s export (the deliverable case)
        pg.set_input_files('#bg', OUT + '/bg.jpg')
        time.sleep(0.6)
        pg.fill('#dur', '10')
        with pg.expect_download(timeout=180000) as dl:
            pg.eval_on_selector('#go', 'el => el.click()')
        d1 = dl.value
        p1 = OUT + '/short-silent.' + ('mp4' if d1.suggested_filename.endswith('mp4') else 'webm')
        d1.save_as(p1)
        info = probe(p1)
        v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
        dur = float(info['format']['duration'])
        check('silent export is 720x1280', v['width'] == 720 and v['height'] == 1280, (v['width'], v['height']))
        check('silent export ~10s', abs(dur - 10) < 1.2, dur)
        check('silent export h264', v['codec_name'] in ('h264', 'vp8', 'vp9'), v['codec_name'])
        print('   silent file:', p1, os.path.getsize(p1), 'bytes', info['format']['format_name'], v['codec_name'], dur, 's')

        # with music
        pg.set_input_files('#mus', OUT + '/music.wav')
        time.sleep(1.5)
        with pg.expect_download(timeout=180000) as dl:
            pg.eval_on_selector('#go', 'el => el.click()')
        d2 = dl.value
        p2 = OUT + '/short-music.' + ('mp4' if d2.suggested_filename.endswith('mp4') else 'webm')
        d2.save_as(p2)
        info2 = probe(p2)
        aud = [s for s in info2['streams'] if s['codec_type'] == 'audio']
        dur2 = float(info2['format']['duration'])
        check('music export ~10s', abs(dur2 - 10) < 1.5, dur2)
        print('   music file:', p2, os.path.getsize(p2), 'bytes', info2['format']['format_name'],
              [s['codec_name'] for s in info2['streams']], dur2, 's')
        print('   audio streams:', len(aud), 'msg:', pg.inner_text('#msg'))
        pg.screenshot(path=ROOT + '/shots/tool-shorts.png', full_page=True)
        check('no page errors', not errs, errs[:3])
        b.close()
finally:
    srv.terminate()

bad = [r for r in results if not r[1]]
print('\n%d passed, %d failed' % (len(results) - len(bad), len(bad)))
sys.exit(1 if bad else 0)
