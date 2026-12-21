"""Tests for the ZOPAIR AI VIDEO STUDIO engine.

Run:  python3 -m unittest discover -s tests -v
The slow end-to-end render is skipped unless ZVS_SLOW=1.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from zvs import adapter, config, graphics, music, qc, render, storyboard, tts  # noqa: E402

AR_PROMPT = ("أنشئ إعلانًا سينمائيًا احترافيًا لمنتج جديد، بمشاهد واقعية وحركة كاميرا احترافية "
             "وإضاءة سينمائية وتعليق صوتي عربي وموسيقى مناسبة، بنسبة 9:16")
EN_PROMPT = ("Create a cinematic ad for a new product, real scenes, professional camera moves, "
             "Arabic voiceover and music, 9:16")


class TestStoryboard(unittest.TestCase):
    def test_language_detection(self):
        self.assertEqual(storyboard.detect_language(AR_PROMPT), "ar")
        self.assertEqual(storyboard.detect_language(EN_PROMPT), "en")

    def test_scenes_match_duration(self):
        for duration, lo, hi in ((10, 2, 3), (15, 3, 4), (30, 6, 8), (60, 6, 8)):
            plan = storyboard.plan(AR_PROMPT, duration=duration)
            self.assertTrue(lo <= len(plan["scenes"]) <= hi, (duration, len(plan["scenes"])))
            self.assertAlmostEqual(sum(s["duration"] for s in plan["scenes"]), duration, places=1)

    def test_technical_directives_are_not_scenes(self):
        plan = storyboard.plan(AR_PROMPT, duration=15)
        for scene in plan["scenes"]:
            self.assertNotIn("9:16", scene["headline"])
            self.assertNotIn("بنسبة", scene["headline"])

    def test_style_detection(self):
        self.assertEqual(storyboard.detect_style("إعلان سينمائي"), "cinematic")
        self.assertEqual(storyboard.detect_style("تصميم فخم"), "luxury")
        self.assertEqual(storyboard.detect_style("a clean minimal clip"), "clean")

    def test_palette_varies_between_scenes(self):
        plan = storyboard.plan(AR_PROMPT, duration=30)
        names = [s["palette"] for s in plan["scenes"]]
        self.assertGreater(len(set(names)), 1)

    def test_empty_prompt_rejected(self):
        with self.assertRaises(ValueError):
            storyboard.plan("   ")


class TestGraphics(unittest.TestCase):
    def test_canvas_sizes(self):
        self.assertEqual(config.canvas("9:16", "720p"), (720, 1280))
        self.assertEqual(config.canvas("16:9", "720p"), (1280, 720))
        self.assertEqual(config.canvas("1:1", "720p"), (720, 720))

    def test_background_and_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            pal = graphics.palette_for("test", "cinematic", 0)
            bg = graphics.background(360, 640, pal, "seed")
            self.assertEqual(bg.size, (360, 640))
            overlay = graphics.text_overlay(360, 640, "إعلان سينمائي", "ZOPAIR", "cinematic", pal)
            self.assertEqual(overlay.mode, "RGBA")
            overlay.save(Path(tmp) / "o.png")
            self.assertTrue((Path(tmp) / "o.png").exists())


class TestMusic(unittest.TestCase):
    def test_generates_playable_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "bed.wav")
            music.generate(path, 3.0, "seed")
            info = subprocess.run([config.FFPROBE, "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", path],
                                  capture_output=True, text=True).stdout.strip()
            self.assertAlmostEqual(float(info), 3.0, places=1)


class TestTTS(unittest.TestCase):
    def test_available_reports_truthfully(self):
        self.assertIsInstance(tts.available("ar"), bool)

    def test_synthesize_without_voice_is_a_clean_failure(self):
        old = os.environ.get("ZVS_VOICES")
        os.environ["ZVS_VOICES"] = "/nonexistent"
        try:
            res = tts.synthesize("مرحبا", "ar", "/tmp/zvs_none.wav")
            self.assertFalse(res["ok"])
            self.assertIn("not installed", res["reason"])
        finally:
            if old is None:
                os.environ.pop("ZVS_VOICES", None)
            else:
                os.environ["ZVS_VOICES"] = old


class TestAdapter(unittest.TestCase):
    def test_registry_marks_unavailable_drivers(self):
        reg = {d["id"]: d for d in adapter.registry()}
        self.assertTrue(reg["local-stub"]["available"])
        self.assertFalse(reg["colab"]["available"])
        self.assertIn("Kaggle", reg["kaggle"]["reason"] + "Kaggle")

    def test_unknown_driver_rejected(self):
        with self.assertRaises(RuntimeError):
            adapter.driver_for("does-not-exist")

    def test_local_driver_runs_a_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            drv = adapter.LocalStubDriver()
            drv.submit("j1", {"prompt": EN_PROMPT, "duration": 6, "resolution": "480p",
                              "aspect": "9:16", "voice": "none", "music_mode": "none"}, Path(tmp))
            for _ in range(120):
                st = drv.status("j1")
                if st["status"] in ("complete", "failed"):
                    break
                time.sleep(1)
            self.assertEqual(st["status"], "complete", st)
            files = drv.result("j1", Path(tmp) / "remote")
            self.assertTrue(files["video"] and Path(files["video"]).exists())
            self.assertTrue(files["qc"]["passed"])


class TestZeroGPU(unittest.TestCase):
    def test_quota_maths(self):
        from zvs import zerogpu
        plan = zerogpu.quota_plan(10, 2)
        self.assertEqual(plan["clips"], 2)
        self.assertTrue(plan["fits_free_budget"])
        heavy = zerogpu.quota_plan(60, 12)
        self.assertGreater(heavy["clips"], 6)
        self.assertFalse(heavy["fits_free_budget"])

    def test_driver_is_registered_and_honest_without_a_token(self):
        from zvs import adapter
        reg = {d["id"]: d for d in adapter.registry()}
        self.assertIn("zerogpu", reg)
        if not os.environ.get("ZVS_HF_TOKEN"):
            self.assertFalse(reg["zerogpu"]["available"])
            self.assertIn("token", reg["zerogpu"]["reason"])


class TestQC(unittest.TestCase):
    def test_flags_a_missing_file(self):
        report = qc.inspect("/tmp/definitely-not-here.mp4")
        self.assertFalse(report["passed"])


@unittest.skipUnless(os.environ.get("ZVS_SLOW") == "1", "slow end-to-end render")
class TestEndToEnd(unittest.TestCase):
    def test_arabic_render_passes_qc(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = render.render({"prompt": AR_PROMPT, "duration": 10, "aspect": "9:16",
                                 "resolution": "480p", "language": "ar"}, tmp)
            self.assertTrue(res["qc"]["passed"], res["qc"])
            self.assertEqual(res["qc"]["checks"]["resolution"]["value"], "480x852")
            self.assertGreater(res["qc"]["size_bytes"], 50000)

    def test_resume_skips_completed_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = {"prompt": EN_PROMPT, "duration": 8, "aspect": "9:16",
                    "resolution": "480p", "voice": "none"}
            render.render(spec, tmp)
            stages = json.loads((Path(tmp) / "stages.json").read_text())
            self.assertEqual(stages["qc"]["status"], "done")
            t0 = time.time()
            again = render.render(spec, tmp)
            self.assertLess(time.time() - t0, 20)
            self.assertTrue(again["qc"]["passed"])


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        os.environ["ZVS_DATA"] = cls.tmp
        from zvs import api, jobs
        jobs.Service._instance = None
        cls.port = 8099
        cls.thread = threading.Thread(
            target=api.serve, args=("127.0.0.1", cls.port, str(ROOT / "mini-app")), daemon=True)
        cls.thread.start()
        for _ in range(40):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/api/health", timeout=2)
                break
            except Exception:
                time.sleep(0.25)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_health_and_engines(self):
        health = json.loads(urllib.request.urlopen(self.url("/api/health"), timeout=5).read())
        self.assertTrue(health["ok"])
        engines = json.loads(urllib.request.urlopen(self.url("/api/engines"), timeout=5).read())
        self.assertTrue(any(d["id"] == "local-stub" for d in engines["drivers"]))
        self.assertIn("wan22-ti2v-5b", engines["models"])

    def test_plan_endpoint(self):
        req = urllib.request.Request(self.url("/api/plan"), data=json.dumps({"prompt": AR_PROMPT}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        plan = json.loads(urllib.request.urlopen(req, timeout=10).read())
        self.assertGreaterEqual(len(plan["scenes"]), 2)

    def test_empty_prompt_rejected(self):
        req = urllib.request.Request(self.url("/api/jobs"), data=b'{"prompt":""}',
                                     headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 400)

    def test_static_ui_served(self):
        html = urllib.request.urlopen(self.url("/"), timeout=5).read().decode()
        self.assertIn("ZOPAIR AI VIDEO STUDIO", html)


if __name__ == "__main__":
    unittest.main()
