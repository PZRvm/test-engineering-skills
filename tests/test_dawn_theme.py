#!/usr/bin/env python3
"""Unit tests for the native XMind Dawn palette in test-point-analyzer."""

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "test-point-analyzer/scripts/build_xmind.py"
VERIFY_SCRIPT = ROOT / "test-point-analyzer/scripts/verify_deliverables.py"

EXPECTED_PALETTE = (
    "#FF6B6B",
    "#FF9F69",
    "#97D3B6",
    "#88E2D7",
    "#6FD0F9",
    "#E18BEE",
)


def make_eight_branch_tree():
    return {
        "root": "Dawn Palette Verification",
        "children": [
            {
                "title": f"Branch {i + 1}",
                "children": [
                    {
                        "title": f"Sub {i + 1}.1",
                        "children": [{"title": f"Leaf {i + 1}.1.1"}],
                    }
                ],
            }
            for i in range(8)
        ],
    }


def rewrite_xmind_sheet(xmind_path, mutator):
    with zipfile.ZipFile(xmind_path, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}
    sheets = json.loads(entries["content.json"].decode("utf-8"))
    mutator(sheets[0])
    entries["content.json"] = json.dumps(sheets, ensure_ascii=False).encode("utf-8")
    with zipfile.ZipFile(xmind_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)


class NativeDawnThemeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="dawn-theme-")
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def build_sample_dir(self, name):
        out_dir = self.work / name
        out_dir.mkdir()
        tree_path = self.work / f"{name}.json"
        tree_path.write_text(json.dumps(make_eight_branch_tree(), ensure_ascii=False), encoding="utf-8")
        xmind_path = out_dir / "sample.xmind"
        res = subprocess.run(
            [sys.executable, str(BUILD_SCRIPT), str(tree_path), "-o", str(xmind_path)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        (out_dir / "open-questions.md").write_text("No open questions from this analysis.\n", encoding="utf-8")
        return out_dir, xmind_path

    def verify(self, out_dir, *extra_args):
        return subprocess.run(
            [sys.executable, str(VERIFY_SCRIPT), str(out_dir), *extra_args],
            capture_output=True,
            text=True,
        )

    def test_build_writes_native_dawn_palette_and_cycles_six_colors(self):
        out_dir, xmind_path = self.build_sample_dir("valid")
        with zipfile.ZipFile(xmind_path) as zf:
            sheet = json.loads(zf.read("content.json").decode("utf-8"))[0]

        theme = sheet["theme"]
        map_props = theme["map"]["properties"]
        self.assertEqual(map_props["svg:fill"].lower(), "#ffffff")
        self.assertEqual(map_props["multi-line-colors"].split(), list(EXPECTED_PALETTE))

        root = sheet["rootTopic"]
        self.assertEqual(root["structureClass"], "org.xmind.ui.logic.right")
        root_props = root["style"]["properties"]
        self.assertEqual(root_props["svg:fill"].upper(), "#000000")
        self.assertEqual(root_props["fo:color"].upper(), "#FFFFFF")
        self.assertEqual(root_props["line-color"].upper(), "#000000")
        self.assertEqual(root_props["border-line-color"].upper(), "#000000")

        branches = root["children"]["attached"]
        self.assertEqual(len(branches), 8)
        for idx, branch in enumerate(branches):
            expected_color = EXPECTED_PALETTE[idx % 6]
            expected_tint = f"{expected_color}33"
            b_props = branch["style"]["properties"]
            self.assertEqual(b_props["svg:fill"].upper(), expected_color)
            self.assertEqual(b_props["fo:color"].upper(), "#000000")
            self.assertEqual(b_props["line-color"].upper(), expected_color)
            self.assertEqual(b_props["border-line-color"].upper(), expected_color)

            sub = branch["children"]["attached"][0]
            leaf = sub["children"]["attached"][0]
            for desc in (sub, leaf):
                d_props = desc["style"]["properties"]
                self.assertEqual(d_props["svg:fill"].upper(), expected_tint)
                self.assertEqual(d_props["fo:color"].upper(), "#000000")
                self.assertEqual(d_props["line-color"].upper(), expected_color)
                self.assertEqual(d_props["border-line-color"].upper(), expected_color)

        res = self.verify(out_dir)
        self.assertEqual(res.returncode, 0, res.stdout)

    def test_verify_rejects_missing_palette_color_in_theme(self):
        out_dir, xmind_path = self.build_sample_dir("missing-theme-color")

        def mutate(sheet):
            # Drop the 6th color (#E18BEE) from theme
            five = " ".join(EXPECTED_PALETTE[:5])
            sheet["theme"]["map"]["properties"]["multi-line-colors"] = five
            sheet["theme"]["map"]["properties"]["color-list"] = five

        rewrite_xmind_sheet(xmind_path, mutate)
        res = self.verify(out_dir)
        self.assertEqual(res.returncode, 1)
        self.assertIn("#E18BEE", res.stdout)

    def test_verify_rejects_invalid_level1_branch_color(self):
        out_dir, xmind_path = self.build_sample_dir("bad-branch-color")

        def mutate(sheet):
            sheet["rootTopic"]["children"]["attached"][0]["style"]["properties"]["svg:fill"] = "#F2975A"

        rewrite_xmind_sheet(xmind_path, mutate)
        res = self.verify(out_dir)
        self.assertEqual(res.returncode, 1)
        self.assertIn("#F2975A", res.stdout)

    def test_verify_rejects_wrong_subtopic_tint(self):
        out_dir, xmind_path = self.build_sample_dir("bad-subtopic-tint")

        def mutate(sheet):
            sub = sheet["rootTopic"]["children"]["attached"][0]["children"]["attached"][0]
            sub["style"]["properties"]["svg:fill"] = "#FF9F6933"  # wrong branch tint

        rewrite_xmind_sheet(xmind_path, mutate)
        res = self.verify(out_dir)
        self.assertEqual(res.returncode, 1)
        self.assertIn("#FF6B6B33", res.stdout)

    def test_no_legacy_warm_orange_dawn_colors_remain(self):
        for rel in (
            "test-point-analyzer/scripts/build_xmind.py",
            "test-point-analyzer/scripts/verify_deliverables.py",
            "test-point-analyzer/SKILL.md",
            "test-point-analyzer/SKILL.zh-CN.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for legacy in ("#E86452", "#F2975A", "#F7C05C", "#FBE7B9"):
                self.assertNotIn(legacy, text, f"legacy color {legacy} still in {rel}")


if __name__ == "__main__":
    unittest.main()
