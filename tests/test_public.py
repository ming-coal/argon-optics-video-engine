#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开仓库的自检：脱敏、语法、脚手架、光学数据一致性。

不依赖 skia / ffmpeg，可在无渲染环境的 CI 里跑。
    python3 tests/test_public.py
"""
import json
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_EXT = {".py", ".md", ".txt", ".json", ".html", ".yml", ".yaml", ".sh", ""}
BAD_PATTERNS = ["/Users/", "/home/", "duanmingxin", "video&content"]


def iter_text_files():
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in {"__pycache__", ".git", "work", "out", "docs", "tests"} for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix not in TEXT_EXT:
            continue
        try:
            yield p, p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


class TestPublicRepo(unittest.TestCase):
    def test_no_local_absolute_paths(self):
        hits = []
        for p, text in iter_text_files():
            for bad in BAD_PATTERNS:
                if bad in text:
                    line = next(i for i, l in enumerate(text.splitlines(), 1) if bad in l)
                    hits.append(f"{p.relative_to(ROOT)}:{line} 含 {bad!r}")
        self.assertEqual(hits, [], "仓库里不能出现本机绝对路径：\n" + "\n".join(hits))

    def test_skill_frontmatter(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---"))
        head = text.split("---")[1]
        self.assertIn("name:", head)
        self.assertIn("description:", head)
        self.assertIn("argon-optics-video-engine", head)

    def test_requirements_present(self):
        text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        for pkg in ("skia-python", "numpy", "scipy", "edge-tts"):
            self.assertIn(pkg, text)

    def test_all_python_compiles(self):
        bad = []
        for p in ROOT.rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            try:
                py_compile.compile(str(p), doraise=True,
                                   cfile=str(Path(tempfile.gettempdir()) / "pycheck_argon.pyc"))
            except py_compile.PyCompileError as e:
                bad.append(f"{p.relative_to(ROOT)}: {e.msg}")
        self.assertEqual(bad, [], "\n".join(bad))

    def test_optics_report_consistent(self):
        report = json.loads((ROOT / "assets" / "example" / "work" / "optics_report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["passed"])
        self.assertEqual(report["tests_run"], 5)
        self.assertEqual(report["grid_sweeps"], 144)
        # 未标定必须全反射，标定后必须过
        self.assertGreater(report["bad_rays"]["458nm"]["sin_t"], 1.0)
        self.assertLess(report["good_rays"]["458nm"]["sin_t"], 1.0)
        self.assertAlmostEqual(report["indices"]["488nm"], 1.756364, places=5)
        self.assertAlmostEqual(report["indices"]["458nm"], 1.780225, places=5)

    def test_grid_sweep_count_matches_docstring(self):
        src = (ROOT / "assets" / "example" / "optics_verify.py").read_text(encoding="utf-8")
        m = re.search(r"网格扫描 (\d+) 组", src)
        self.assertIsNotNone(m, "test_05 docstring 应写明组数")
        self.assertEqual(int(m.group(1)), 144)
        self.assertIn("assertEqual(checked, 144)", src)

    def test_scaffold_copies_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "ep001"
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "scaffold.py"),
                 str(dest), "--slug", "ep001", "--title", "测试片名"],
                capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for name in ("render.py", "optics_verify.py", "tts.py", "audio.py", "build.py", "cover.py"):
                self.assertTrue((dest / name).exists(), f"缺少 {name}")
            self.assertTrue((dest / "work" / "timeline.json").exists())
            self.assertTrue((dest / "work" / "optics_report.json").exists())
            tl = json.loads((dest / "work" / "timeline.json").read_text(encoding="utf-8"))
            self.assertGreater(len(tl["scenes"]), 0)
            cover = (dest / "cover.py").read_text(encoding="utf-8")
            self.assertIn("测试片名", cover)

    def test_audio_has_no_hardcoded_scene_ids(self):
        src = (ROOT / "assets" / "example" / "audio.py").read_text(encoding="utf-8")
        hard = re.findall(r"SC\[['\"][a-z_]+['\"]\]", src)
        self.assertEqual(hard, [], f"audio.py 不应直接索引场景 id：{hard}")
        self.assertIn("def S(", src)

    def test_install_dry_run(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "install.py"), "--dry-run"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("文件：", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
