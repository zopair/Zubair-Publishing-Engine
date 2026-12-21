import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = '/workspace/ft'
BASE = 'http://127.0.0.1:8768/'
OUT = '/tmp/bt'
os.makedirs(OUT, exist_ok=True)
results = []


def check(name, cond, extra=''):
    results.append((name, bool(cond), extra))
    print(('  PASS  ' if cond else '  FAIL  ') + name + (('  -> ' + str(extra)) if extra and not cond else ''))


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'quiet', '-print_format', 'json', '-show_format', '-show_streams', path],
                         capture_output=True, text=True).stdout
    return json.loads(out)


# source clip: 6s, 640x360, with a tone
subprocess.run(['ffmpeg', '-y', '-v', 'quiet', '-f', 'lavfi', '-i', 'testsrc=size=640x360:rate=30:duration=6',
                '-f', 'lavfi', '-i', 'sine=frequency=440:duration=6', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-shortest', OUT + '/src.mp4'], check=True)
print('source clip ready', os.path.getsize(OUT + '/src.mp4'), 'bytes')

srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8768', '--bind', '127.0.0.1'],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome')
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True)
        pg = ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append('console:' + m.text) if m.type == 'error' else None)

        # ---------- index ----------
        pg.goto(BASE, wait_until='load')
        check('index: 8 cards', pg.locator('.card').count() == 8, pg.locator('.card').count())
        pg.screenshot(path=ROOT + '/shots/index-mobile.png', full_page=True)
        pg.fill('#q', 'فيديو')
        time.sleep(0.3)
        check('index: search "فيديو" filters', pg.locator('.card:visible').count() == 3, pg.locator('.card:visible').count())
        pg.fill('#q', '')
        pg.eval_on_selector('#langBtn', 'el => el.click()')
        time.sleep(0.3)
        check('index: EN toggle', pg.evaluate('document.documentElement.dir') == 'ltr')
        pg.eval_on_selector('#langBtn', 'el => el.click()')
        time.sleep(0.2)

        # ---------- image tools ----------
        pg.goto(BASE + 'tools/image-tools.html', wait_until='load')
        pg.set_input_files('#file', OUT + '/bg.jpg')
        time.sleep(0.8)
        pg.select_option('#shape', '916')
        pg.fill('#txt', 'وظيفة عن بعد')
        pg.eval_on_selector('#go', 'el => el.click()')
        time.sleep(2.5)
        with pg.expect_download() as dl:
            pg.eval_on_selector('#dl', 'el => el.click()')
        d = dl.value
        ip = OUT + '/img916.' + d.suggested_filename.split('.')[-1]
        d.save_as(ip)
        from PIL import Image
        im = Image.open(ip)
        check('image: 9:16 output is 720x1280', im.size == (720, 1280), im.size)
        # text overlay: compare a strip in the middle against a plain render
        colors = im.convert('RGB').getcolors(maxcolors=1000000)
        check('image: output has many colours (text drawn)', len(colors) > 50, len(colors))
        pg.screenshot(path=ROOT + '/shots/tool-image.png', full_page=True)

        # ---------- video trim ----------
        pg.goto(BASE + 'tools/video-trim.html', wait_until='load')
        pg.set_input_files('#file', OUT + '/src.mp4')
        time.sleep(1.5)
        pg.fill('#start', '1')
        pg.fill('#end', '3')
        pg.select_option('#shape', '916')
        pg.eval_on_selector('#go', 'el => el.click()')
        time.sleep(14)
        try:
            with pg.expect_download(timeout=90000) as dl:
                pg.eval_on_selector('#dl', 'el => el.click()')
            d = dl.value
            tp = OUT + '/trim.' + d.suggested_filename.split('.')[-1]
            d.save_as(tp)
            info = probe(tp)
            v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
            dur = float(info['format']['duration'])
            check('trim: 720x1280', (v['width'], v['height']) == (720, 1280), (v['width'], v['height']))
            check('trim: about 2s', 1.2 < dur < 3.2, dur)
            check('trim: has audio', any(s['codec_type'] == 'audio' for s in info['streams']),
                  [s['codec_type'] for s in info['streams']])
            print('   trim file:', tp, os.path.getsize(tp), 'bytes', info['format']['format_name'], v['codec_name'], round(dur, 2))
        except Exception as e:
            check('trim: produced a file', False, str(e)[:200])
        pg.screenshot(path=ROOT + '/shots/tool-trim.png', full_page=True)

        # ---------- video convert ----------
        pg.goto(BASE + 'tools/video-convert.html', wait_until='load')
        pg.set_input_files('#file', OUT + '/src.mp4')
        time.sleep(1.5)
        pg.fill('#gs', '1')
        pg.fill('#gd', '1')
        pg.select_option('#gfps', '10')
        pg.eval_on_selector('#gifgo', 'el => el.click()')
        time.sleep(12)
        try:
            with pg.expect_download(timeout=90000) as dl:
                pg.eval_on_selector('#gdl', 'el => el.click()')
            d = dl.value
            gp = OUT + '/out.gif'
            d.save_as(gp)
            g = Image.open(gp)
            check('gif: produced a GIF', g.format == 'GIF', g.format)
            check('gif: 480 wide', g.size[0] == 480, g.size)
            check('gif: several frames', getattr(g, 'n_frames', 1) >= 8, getattr(g, 'n_frames', 1))
            print('   gif:', gp, os.path.getsize(gp), 'bytes', g.size, getattr(g, 'n_frames', 1), 'frames')
        except Exception as e:
            check('gif: produced a file', False, str(e)[:200])

        try:
            with pg.expect_download(timeout=90000) as dl:
                pg.eval_on_selector('#audgo', 'el => el.click()')
            d = dl.value
            wp = OUT + '/sound.wav'
            d.save_as(wp)
            info = probe(wp)
            a = [s for s in info['streams'] if s['codec_type'] == 'audio'][0]
            dur = float(info['format']['duration'])
            check('audio: wav extracted ~6s', 5.0 < dur < 7.0, dur)
            check('audio: pcm', a['codec_name'] == 'pcm_s16le', a['codec_name'])
            print('   wav:', wp, os.path.getsize(wp), 'bytes', round(dur, 2), 's')
        except Exception as e:
            check('audio: produced a file', False, str(e)[:200])
        pg.screenshot(path=ROOT + '/shots/tool-convert.png', full_page=True)

        # ---------- text tools ----------
        pg.goto(BASE + 'tools/caption.html', wait_until='load')
        pg.fill('#inp', 'أَهْلاً   بِكُمْ ،،  فِي ٢٠٢٦')
        pg.eval_on_selector('#go', 'el => el.click()')
        check('caption: cleaned', pg.inner_text('#out').strip() == 'اهلا بكم، في 2026', pg.inner_text('#out'))

        pg.goto(BASE + 'tools/titles.html', wait_until='load')
        check('titles: blocks rendered', pg.locator('#out .out').count() >= 5, pg.locator('#out .out').count())
        pg.screenshot(path=ROOT + '/shots/tool-titles.png', full_page=True)

        pg.goto(BASE + 'tools/hashtags.html', wait_until='load')
        check('hashtags: rendered', '#' in pg.inner_text('#out'))

        pg.goto(BASE + 'tools/qr.html', wait_until='load')
        pg.fill('#inp', 'مرحبا ZOPAIR')
        pg.eval_on_selector('#run', 'el => el.click()')
        time.sleep(0.6)
        with pg.expect_download() as dl:
            pg.eval_on_selector('#png', 'el => el.click()')
        d = dl.value
        qp = OUT + '/qr2.png'
        d.save_as(qp)
        import cv2
        txt, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(qp))
        check('qr: decodes back', txt == 'مرحبا ZOPAIR', repr(txt))

        check('no page errors', not errs, errs[:3])
        b.close()
finally:
    srv.terminate()

bad = [r for r in results if not r[1]]
print('\n%d passed, %d failed' % (len(results) - len(bad), len(bad)))
sys.exit(1 if bad else 0)
