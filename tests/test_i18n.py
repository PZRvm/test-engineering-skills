#!/usr/bin/env python3
"""Regression tests for the English/Chinese skill packs: structure parity, doc-script consistency, end-to-end runs.

Run from the repository root:
    python3 -m unittest discover -s tests -v

Uses the standard library plus openpyxl (workbook checks are skipped when it is missing).
"""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

try:
    import openpyxl  # noqa: F401
except ImportError:  # workbook checks are skipped; everything else still runs
    openpyxl = None

ROOT = Path(__file__).resolve().parents[1]
EN, ZH = "en", "zh-CN"
REVIEW = "requirement-reviewer"
SKILLS = (REVIEW, "test-point-analyzer", "test-case-creator", "main-path-test")
SCRIPTS = {
    REVIEW: ("scripts/verify_review.py",),
    "test-point-analyzer": ("scripts/build_xmind.py", "scripts/verify_deliverables.py"),
    "test-case-creator": ("scripts/build_test_case_xlsx.py",),
    "main-path-test": ("scripts/build_main_path_xlsx.py",),
}
# (English file, Chinese file) pairs that must stay in step.
DOC_PAIRS = {
    REVIEW: (("SKILL.md", "SKILL.zh-CN.md"),
             ("references/review-checklist.md", "references/review-checklist.zh-CN.md"),
             ("assets/requirement-baseline.md", "assets/requirement-baseline.zh-CN.md"),
             ("assets/review-issues.md", "assets/review-issues.zh-CN.md"),
             ("references/evidence-images.md", "references/evidence-images.zh-CN.md")),
    "test-point-analyzer": (("SKILL.md", "SKILL.zh-CN.md"),
                            ("references/analysis-methods.md", "references/analysis-methods.zh-CN.md")),
    "test-case-creator": (("SKILL.md", "SKILL.zh-CN.md"),
                          ("references/design-rules.md", "references/design-rules.zh-CN.md")),
    "main-path-test": (("SKILL.md", "SKILL.zh-CN.md"),
                       ("references/output-spec.md", "references/output-spec.zh-CN.md")),
}
ASSET_PAIRS = {
    "test-point-analyzer": ("assets/example-tree.json", "assets/example-tree.zh-CN.json"),
    "test-case-creator": ("assets/example-cases.json", "assets/example-cases.zh-CN.json"),
    "main-path-test": ("assets/main-path-example.json", "assets/main-path-example.zh-CN.json"),
}
# Locale values that the English documents must spell exactly the way the scripts expect them.
DOC_TOKENS = {
    (REVIEW, "scripts/verify_review.py"):
        ["baseline_filename", "issues_filename", "issues_no_items_text", "reply_placeholder",
         "not_applicable_text", "result_values", "severity_values", "type_values"],
    ("test-point-analyzer", "scripts/verify_deliverables.py"):
        ["todo_filename", "todo_no_items_text", "todo_reply_placeholder"],
    ("test-case-creator", "scripts/build_test_case_xlsx.py"):
        ["sheet_names", "cat_values", "auto_values", "smoke_values", "review_values"],
    ("main-path-test", "scripts/build_main_path_xlsx.py"): ["cat_values", "auto_values", "filename_suffix"],
}
# Identity fields that must not change between the English and Chinese sample data.
SAME_IN_BOTH_LANGUAGES = ("id", "code", "priority")
NEEDS_OPENPYXL = ("scripts/build_test_case_xlsx.py", "scripts/build_main_path_xlsx.py")
# A valid 1x1 PNG, enough for the review gate to find an image file where a deliverable says one is.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000"
    "000d4944415478da636460f85f0f0002870180eb47ba920000000049454e44ae426082")

EN_STEPS_REJECTED = (
    "Observe the login result",
    "Observed: the list is updated",
    "Verify that the record is displayed",
    "Verifying that the home page is shown",
    "Check that the required-field prompt appears",
)
EN_STEPS_ALLOWED = (
    'Click "Login"',
    'Check the "Remember me" checkbox',
    "Confirm the order",
    "Enter a registered phone number and the matching password",
    'Select "Enterprise user" and fill in the credit code',
)
EN_PLACEHOLDERS_REJECTED = (
    "Enter the test data defined above",
    "Use the test data from the table",
    "Adjust to the test data of group 1",
    "Log in per the test data",
    "Enter the phone number from the Test Data column",
)
ZH_STEPS_REJECTED = {
    "scripts/verify_deliverables.py": ("观察登录结果", "查看页面响应"),
    "scripts/build_test_case_xlsx.py": ("观察登录结果", "查看页面响应"),
    "scripts/build_main_path_xlsx.py": ("观察登录结果", "核对列表总数", "查看接口返回响应", "查看展示内容"),
}
ZH_STEPS_ALLOWED = ("点击「登录」", "勾选「记住我」复选框", "确认订单", "输入已注册手机号与对应密码")
# Empty-shell phrases each Chinese gate must catch (the regexes themselves are pinned in another test).
ZH_SHELL_PHRASES = {
    "scripts/verify_deliverables.py": ("观察", "查看页面响应"),
    "scripts/build_test_case_xlsx.py": ("观察", "查看页面响应"),
    "scripts/build_main_path_xlsx.py": ("观察", "查看页面响应", "查看接口返回响应", "查看展示内容", "核对"),
}
ZH_PLACEHOLDERS_REJECTED = {
    "scripts/verify_deliverables.py": ("按测试数据设定的", "输入测试数据设定的", "调整至测试数据设定的", "按组合设定的"),
    "scripts/build_test_case_xlsx.py": ("按测试数据设定的", "输入测试数据设定的值", "调整至测试数据设定的"),
    "scripts/build_main_path_xlsx.py": ("按测试数据设定的", "输入测试数据设定的值", "调整至测试数据设定的",
                                     "使用测试数据中给定的", "填写测试数据"),
}


def load_script(test, skill, script):
    if script in NEEDS_OPENPYXL and openpyxl is None:
        test.skipTest("openpyxl is not installed")
    spec = importlib.util.spec_from_file_location(Path(script).stem, ROOT / skill / script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(skill, script, *args):
    return subprocess.run([sys.executable, str(ROOT / skill / script), *map(str, args)],
                          capture_output=True, text=True)


def read(skill, rel):
    return (ROOT / skill / rel).read_text(encoding="utf-8")


def english_docs(skill):
    return ["SKILL.md"] + [en for en, _ in DOC_PAIRS[skill]]


def all_docs(skill):
    return [rel for pair in DOC_PAIRS[skill] for rel in pair]


def headings(text):
    """Heading levels in document order, ignoring lines inside code fences."""
    levels, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,6} ", line):
            levels.append(len(line) - len(line.lstrip("#")))
    return levels


def frontmatter(text):
    """Parse the flat `key: value` / folded `key: >-` frontmatter used by these skills."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        raise AssertionError("missing YAML frontmatter")
    fields, key = {}, None
    for line in match.group(1).splitlines():
        if re.match(r"\S", line):
            key, _, value = line.partition(":")
            fields[key] = "" if value.strip() in (">-", "|", ">") else value.strip()
        elif key:
            fields[key] = (fields[key] + " " + line.strip()).strip()
    return fields


def shape_problems(en, zh, path="$"):
    """Differences in keys, list lengths, and identity fields between two JSON documents."""
    if isinstance(en, dict):
        if not isinstance(zh, dict):
            return [f"{path}: expected an object in the Chinese sample"]
        problems = [f"{path}: keys differ ({sorted(set(en) ^ set(zh))})"] if set(en) != set(zh) else []
        for key in en:
            if key in SAME_IN_BOTH_LANGUAGES and not isinstance(en[key], (dict, list)) and en[key] != zh[key]:
                problems.append(f"{path}.{key}: {en[key]!r} != {zh[key]!r}")
            problems += shape_problems(en[key], zh[key], f"{path}.{key}")
        return problems
    if isinstance(en, list):
        if not isinstance(zh, list):
            return [f"{path}: expected an array in the Chinese sample"]
        if len(en) != len(zh):
            return [f"{path}: {len(en)} vs {len(zh)} items"]
        return [problem for i, (a, b) in enumerate(zip(en, zh)) for problem in shape_problems(a, b, f"{path}[{i}]")]
    return []


def sheet_names(path):
    return openpyxl.load_workbook(path).sheetnames


def xmind_sheets(path):
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("content.json").decode("utf-8"))


class LocaleCatalogTests(unittest.TestCase):
    def test_locales_have_identical_keys(self):
        for skill, scripts in SCRIPTS.items():
            for script in scripts:
                module = load_script(self, skill, script)
                with self.subTest(script=script):
                    self.assertEqual(module.DEFAULT_LANG, EN)
                    self.assertEqual(tuple(module.LOCALES), module.SUPPORTED_LANGS)
                    self.assertEqual(set(module.LOCALES[EN]), set(module.LOCALES[ZH]))

    def test_empty_shell_patterns(self):
        empty_shell = {
            ("test-point-analyzer", "scripts/verify_deliverables.py"): lambda m: m.load_locale(EN).shell_phrase_re,
            ("test-case-creator", "scripts/build_test_case_xlsx.py"): lambda m: m.load_locale(EN).empty_shell_re,
            ("main-path-test", "scripts/build_main_path_xlsx.py"): lambda m: m.load_locale(EN).empty_shell_re,
        }
        for (skill, script), pattern_of in empty_shell.items():
            module = load_script(self, skill, script)
            en_pattern = pattern_of(module)
            with self.subTest(script=script):
                for step in EN_STEPS_REJECTED:
                    self.assertRegex(step, en_pattern)
                for step in EN_STEPS_ALLOWED:
                    self.assertNotRegex(step, en_pattern)
                for step in ZH_STEPS_REJECTED[script]:
                    self.assertTrue(any(phrase in step for phrase in ZH_SHELL_PHRASES[script]), step)
                for step in ZH_STEPS_ALLOWED:
                    self.assertFalse(any(phrase in step for phrase in ZH_SHELL_PHRASES[script]), step)

    def test_placeholder_patterns(self):
        placeholder_patterns = {
            ("test-case-creator", "scripts/build_test_case_xlsx.py"): (
                lambda m: [p for p in m.LOCALES[ZH]["forbidden_step_phrases"] if "测试数据" in p],
                lambda m: m.load_locale(EN).data_placeholder_re),
            ("main-path-test", "scripts/build_main_path_xlsx.py"): (
                lambda m: [m.LOCALES[ZH]["data_placeholder_pattern"]],
                lambda m: m.load_locale(EN).data_placeholder_re),
            ("test-point-analyzer", "scripts/verify_deliverables.py"): (
                lambda m: [m.LOCALES[ZH]["placeholder_prefix_pattern"]],
                lambda m: m.load_locale(EN).placeholder_prefix_re),
        }
        for (skill, script), (zh_of, en_of) in placeholder_patterns.items():
            module = load_script(self, skill, script)
            zh_patterns, en_pattern = [re.compile(p) for p in zh_of(module)], en_of(module)
            with self.subTest(script=script):
                for step in EN_PLACEHOLDERS_REJECTED:
                    self.assertRegex(step, en_pattern)
                for step in EN_STEPS_ALLOWED:
                    self.assertNotRegex(step, en_pattern)
                for step in ZH_PLACEHOLDERS_REJECTED[script]:
                    self.assertTrue(any(p.search(step) for p in zh_patterns), step)
                for step in ZH_STEPS_ALLOWED:
                    self.assertFalse(any(p.search(step) for p in zh_patterns), step)

    def test_fixed_expressions_are_pinned(self):
        """The gate expressions of the original Chinese scripts are a contract; keep them byte for byte."""
        verify = load_script(self, "test-point-analyzer", "scripts/verify_deliverables.py").LOCALES
        self.assertEqual(verify[ZH]["shell_phrase_pattern"], r"观察|查看页面响应")
        self.assertEqual(verify[ZH]["placeholder_prefix_pattern"],
                         r"按测试数据设定的|输入测试数据设定的|调整至测试数据设定的|按组合设定的")
        self.assertEqual(verify[ZH]["reference_pattern"], r"详见[:：\s]*([^\s\n`'“”]+?\.md)")
        self.assertEqual(verify[ZH]["todo_filename"], "待确认项.md")
        self.assertEqual(verify[EN]["todo_filename"], "open-questions.md")
        self.assertEqual(verify[EN]["todo_no_items_text"], "No open questions from this analysis.")
        self.assertEqual(verify[EN]["todo_reply_placeholder"], "(Pending reply)")
        main_path = load_script(self, "main-path-test", "scripts/build_main_path_xlsx.py").LOCALES
        self.assertEqual(main_path[ZH]["empty_shell_pattern"], r"观察|查看(?:页面|接口|返回)?响应|查看展示(?:内容)?|核对")
        self.assertEqual(main_path[ZH]["data_placeholder_pattern"],
                         r"(?:按|输入|调整至|填入|填写|选择|使用)测试数据(?:中)?(?:设定的|给定的|指定的|规定的)?")
        self.assertEqual(main_path[ZH]["filename_suffix"], "_主路径测试用例.xlsx")
        self.assertEqual(main_path[EN]["filename_suffix"], "_main-path-test-cases.xlsx")
        cases = load_script(self, "test-case-creator", "scripts/build_test_case_xlsx.py").LOCALES
        self.assertEqual(cases[ZH]["forbidden_step_phrases"],
                         ["观察", "查看页面响应", "按测试数据设定的", "输入测试数据设定的", "调整至测试数据设定的"])
        self.assertEqual(cases[EN]["sheet_names"], ["Requirements & Review", "Test Points", "Test Cases"])
        self.assertEqual(cases[ZH]["sheet_names"], ["需求与评审", "测试点", "测试用例"])


class DocumentParityTests(unittest.TestCase):
    def test_frontmatter_is_valid_and_bilingual(self):
        for skill in SKILLS:
            raw = read(skill, "SKILL.md")
            fields = frontmatter(raw)
            with self.subTest(skill=skill):
                self.assertNotRegex(raw, r"(?m)^description:\s*(?:>-|\||>)\s*$")
                self.assertEqual(fields["name"], skill)
                self.assertEqual(fields["disable-model-invocation"], "true")
                self.assertLessEqual(len(fields["description"]), 1024)
                en, zh = fields["description"].split(" / ", 1)
                self.assertRegex(en, r"^[A-Za-z].*[A-Za-z.]$")
                self.assertNotIn(": ", en)
                self.assertNotRegex(en, r"[\u4e00-\u9fff]")
                self.assertRegex(zh, r"[\u4e00-\u9fff]")
                self.assertIn("[SKILL.zh-CN.md](SKILL.zh-CN.md)", raw)
                self.assertIn("--lang zh-CN", raw)

    def test_chinese_skill_has_valid_frontmatter(self):
        """Both SKILL.md and SKILL.zh-CN.md carry single-line YAML frontmatter for standalone EN/ZH use."""
        for skill in SKILLS:
            raw_zh = read(skill, "SKILL.zh-CN.md")
            fields_zh = frontmatter(raw_zh)
            fields_en = frontmatter(read(skill, "SKILL.md"))
            with self.subTest(skill=skill):
                self.assertNotRegex(raw_zh, r"(?m)^description:\s*(?:>-|\||>)\s*$")
                self.assertEqual(fields_zh["name"], skill)
                self.assertEqual(fields_zh["disable-model-invocation"], "true")
                self.assertLessEqual(len(fields_zh["description"]), 1024)
                self.assertRegex(fields_zh["description"], r"[\u4e00-\u9fff]")
                _, zh_in_en = fields_en["description"].split(" / ", 1)
                self.assertEqual(fields_zh["description"], zh_in_en)

    def test_english_and_chinese_documents_have_the_same_outline(self):
        for skill, pairs in DOC_PAIRS.items():
            for en, zh in pairs:
                en_levels, zh_levels = headings(read(skill, en)), headings(read(skill, zh))
                if en == "SKILL.md":
                    # SKILL.md places `## Language / 语言` right under `# Title`; SKILL.zh-CN.md omits it.
                    self.assertEqual(en_levels[0], 1)
                    self.assertEqual(en_levels[1], 2)
                    en_levels = [en_levels[0]] + en_levels[2:]
                with self.subTest(skill=skill, doc=zh):
                    self.assertEqual(en_levels, zh_levels)

    def test_linked_files_exist(self):
        for skill in SKILLS:
            for rel in all_docs(skill):
                text = read(skill, rel)
                # Image targets point into the deliverable directory, not into the skill, so they are not checked.
                targets = [t for t in re.findall(r"(?<!!)\[[^\]]*\]\(([^)#]+)\)", text) if "*" not in t]
                targets += [t for t in re.findall(r"`((?:scripts|references|assets)/[^`\s]+)`", text) if "*" not in t]
                with self.subTest(skill=skill, doc=rel):
                    for target in targets:
                        candidates = (ROOT / skill / rel).parent / target, ROOT / skill / target
                        self.assertTrue(any(c.exists() for c in candidates), f"broken reference: {target}")

    def test_each_language_only_links_its_own_files(self):
        """Outside the language router, the English body never points at `.zh-CN` files, and vice versa."""
        def body(skill, rel):
            text = read(skill, rel)
            if rel == "SKILL.md":
                text = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.DOTALL)
                text = re.sub(r"\n## Language / 语言\n.*?(?=\n## |\Z)", "\n", text, count=1, flags=re.DOTALL)
            return text

        for skill in SKILLS:
            for rel in english_docs(skill):
                with self.subTest(skill=skill, doc=rel):
                    self.assertNotRegex(body(skill, rel), r"zh-CN")
            for _, rel in DOC_PAIRS[skill]:
                with self.subTest(skill=skill, doc=rel):
                    self.assertNotRegex(body(skill, rel), r"\.en\.(?:md|json)")

    def test_english_documents_name_what_the_scripts_expect(self):
        for (skill, script), keys in DOC_TOKENS.items():
            locale = load_script(self, skill, script).LOCALES[EN]
            docs = "\n".join(read(skill, rel) for rel in english_docs(skill))
            for key in keys:
                for value in locale[key] if isinstance(locale[key], list) else [locale[key]]:
                    with self.subTest(script=script, token=value):
                        self.assertIn(value, docs)

    def test_sample_data_has_the_same_shape_in_both_languages(self):
        for skill, (en, zh) in ASSET_PAIRS.items():
            with self.subTest(skill=skill):
                self.assertEqual(shape_problems(json.loads(read(skill, en)), json.loads(read(skill, zh))), [])
                self.assertNotRegex(read(skill, en), r"[\u4e00-\u9fff]")
                self.assertRegex(read(skill, zh), r"[\u4e00-\u9fff]")

    def test_review_samples_walk_through_the_same_points_and_issues(self):
        """The sample baseline and issue list must carry the same point and issue IDs in the same order."""
        for en, zh in DOC_PAIRS[REVIEW][2:]:
            ids = [re.findall(r"\b[FR]\d+\b", read(REVIEW, rel)) for rel in (en, zh)]
            with self.subTest(doc=zh):
                self.assertEqual(ids[0], ids[1])


class EndToEndTests(unittest.TestCase):
    """Run every script on the bundled sample data in both languages."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="test-skills-")
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def require_openpyxl(self):
        if openpyxl is None:
            self.skipTest("openpyxl is not installed")

    def build(self, skill, script, asset, out, *flags):
        out = self.work / out
        out.parent.mkdir(parents=True, exist_ok=True)  # build_xmind.py does not create parent directories
        return run(skill, script, ROOT / skill / asset, "-o", out, *flags)

    def verify_dir(self, lang, name):
        """An output directory with one .xmind that references an analysis file."""
        zh = lang == ZH
        reference, analysis = ("详见 登录-流程分析.md", "登录-流程分析.md") if zh else ("See login-flow-analysis.md", "login-flow-analysis.md")
        todo_name, declaration = ("待确认项.md", "本次分析无待确认项。\n") if zh else ("open-questions.md", "No open questions from this analysis.\n")
        tree = json.loads(read("test-point-analyzer", "assets/example-tree.zh-CN.json" if zh else "assets/example-tree.json"))
        tree["children"].append({"title": reference})
        src = self.work / f"tree-{name}.json"
        src.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")
        out = self.work / name
        out.mkdir()
        run("test-point-analyzer", "scripts/build_xmind.py", src, "-o", out / "login.xmind", "--lang", lang)
        (out / analysis).write_text("# analysis\n\n```mermaid\nflowchart TD\n  A[Start] --> B[End]\n```\n", encoding="utf-8")
        (out / todo_name).write_text(declaration, encoding="utf-8")
        return out

    def test_english_is_the_default(self):
        self.assertIn("Generated:", self.build("test-point-analyzer", "scripts/build_xmind.py", "assets/example-tree.json",
                                               "en/login.xmind").stdout)
        self.assertEqual(xmind_sheets(self.work / "en/login.xmind")[0]["title"], "Sheet 1")
        self.assertEqual(run("test-point-analyzer", "scripts/verify_deliverables.py", self.verify_dir(EN, "verify-en")).returncode, 0)
        self.require_openpyxl()
        self.assertIn("Quality gate PASSED!", self.build("test-case-creator", "scripts/build_test_case_xlsx.py",
                                                         "assets/example-cases.json", "en/cases.xlsx").stdout)
        self.assertIn("Quality gate PASSED!", self.build("main-path-test", "scripts/build_main_path_xlsx.py",
                                                         "assets/main-path-example.json", "en/main-path").stdout)
        self.assertEqual(sheet_names(self.work / "en/cases.xlsx"), ["Requirements & Review", "Test Points", "Test Cases"])
        self.assertEqual([p.name for p in (self.work / "en/main-path").glob("*.xlsx")],
                         ["M1_Content Production and Review Publishing_main-path-test-cases.xlsx"])

    def test_chinese_runs_end_to_end(self):
        self.assertRegex(self.build("test-point-analyzer", "scripts/build_xmind.py", "assets/example-tree.zh-CN.json",
                                    "zh/login.xmind", "--lang", ZH).stdout, r"生成成功")
        self.assertEqual(xmind_sheets(self.work / "zh/login.xmind")[0]["title"], "画布 1")
        self.assertEqual(run("test-point-analyzer", "scripts/verify_deliverables.py", self.verify_dir(ZH, "verify-zh"),
                             "--lang", ZH).returncode, 0)
        self.require_openpyxl()
        self.assertIn("Quality gate PASSED!", self.build("test-case-creator", "scripts/build_test_case_xlsx.py",
                                                         "assets/example-cases.zh-CN.json", "zh/cases.xlsx", "--lang", ZH).stdout)
        self.assertIn("Quality gate PASSED!", self.build("main-path-test", "scripts/build_main_path_xlsx.py",
                                                         "assets/main-path-example.zh-CN.json", "zh/main-path", "--lang", ZH).stdout)
        self.assertEqual(sheet_names(self.work / "zh/cases.xlsx"), ["需求与评审", "测试点", "测试用例"])
        self.assertEqual([p.name for p in (self.work / "zh/main-path").glob("*.xlsx")],
                         ["M1_内容生产与审核发布_主路径测试用例.xlsx"])

    def test_gate_rejects_language_leaks_in_both_languages(self):
        out = self.verify_dir(EN, "leak-en-shell")
        (out / "notes.md").write_text("Verify that the list shows the record.\n", encoding="utf-8")
        result = run("test-point-analyzer", "scripts/verify_deliverables.py", out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("empty-shell verb) 'Verify that'", result.stdout)

        out = self.verify_dir(EN, "leak-en-punctuation")
        (out / "open-questions.md").write_text("No blocking open questions。\n", encoding="utf-8")
        result = run("test-point-analyzer", "scripts/verify_deliverables.py", out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Chinese punctuation", result.stdout)

        out = self.verify_dir(ZH, "leak-zh-shell")
        (out / "notes.md").write_text("观察登录结果\n", encoding="utf-8")
        result = run("test-point-analyzer", "scripts/verify_deliverables.py", out, "--lang", ZH)
        self.assertEqual(result.returncode, 1)
        self.assertIn("禁用空壳词「观察」", result.stdout)

        self.require_openpyxl()
        data = json.loads(read("test-case-creator", "assets/example-cases.json"))
        data["test_cases"][0]["category"] = "正向"
        src = self.work / "leak.json"
        src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = run("test-case-creator", "scripts/build_test_case_xlsx.py", src, "-o", self.work / "leak.xlsx")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid Category: 正向", result.stderr)

    def test_missing_language_flag_is_hinted(self):
        self.require_openpyxl()
        result = self.build("test-case-creator", "scripts/build_test_case_xlsx.py", "assets/example-cases.zh-CN.json", "hint/cases.xlsx")
        self.assertIn("--lang zh-CN", result.stderr)

    def test_missing_language_flag_is_hinted_by_the_delivery_checker(self):
        result = run("test-point-analyzer", "scripts/verify_deliverables.py", self.verify_dir(ZH, "hint-verify"))
        self.assertIn("--lang zh-CN", result.stdout)

    def test_quoted_chinese_ui_copy_does_not_trigger_the_hint(self):
        self.require_openpyxl()
        data = json.loads(read("test-case-creator", "assets/example-cases.json"))
        data["test_cases"][0]["steps"] = 'Click "保存"'
        src = self.work / "quoted.json"
        src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = run("test-case-creator", "scripts/build_test_case_xlsx.py", src, "-o", self.work / "quoted.xlsx")
        self.assertNotIn("Hint:", result.stderr)
        self.assertEqual(result.returncode, 0)

    def review_dir(self, lang, name, issues_source=None):
        """An output directory holding the sample review deliverables in one language.

        The sample issue list cites evidence images that live in the output directory rather than in the
        skill, so every cited path gets a placeholder image. issues_source swaps in another issue list.
        """
        loc = load_script(self, REVIEW, "scripts/verify_review.py").LOCALES[lang]
        suffix = ".zh-CN" if lang == ZH else ""
        out = self.work / name
        out.mkdir()
        issues = issues_source or ROOT / REVIEW / f"assets/review-issues{suffix}.md"
        shutil.copyfile(ROOT / REVIEW / f"assets/requirement-baseline{suffix}.md", out / loc["baseline_filename"])
        shutil.copyfile(issues, out / loc["issues_filename"])
        for path in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", issues.read_text(encoding="utf-8")):
            target = out / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(PNG)
        return out, loc

    @staticmethod
    def edit_row(path, row_id, column, value):
        """Replace one cell of the table row whose first cell is row_id."""
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            if line.startswith(f"| {row_id} |"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                cells[column] = value
                lines[index] = "| " + " | ".join(cells) + " |"
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return
        raise AssertionError(f"row {row_id} not found in {path.name}")

    @staticmethod
    def edit_card(path, card_id, label, value):
        """Replace the value of the `**label**: value` field inside the issue card with the given ID."""
        lines = path.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith(f"## {card_id} "))
        pattern = re.compile(rf"(\*\*{re.escape(label)}\*\*\s*[：:]\s*)(.*?)(?=\s*[｜|]\s*\*\*|$)")
        for offset in range(index + 1, len(lines)):
            if lines[offset].startswith("## "):
                break
            edited = pattern.sub(lambda match: match.group(1) + value, lines[offset], count=1)
            if edited != lines[offset]:
                lines[offset] = edited
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return
        raise AssertionError(f"field {label} of card {card_id} not found in {path.name}")

    def review(self, out, lang=EN):
        return run(REVIEW, "scripts/verify_review.py", out, *(["--lang", lang] if lang != EN else []))

    def test_review_deliverables_pass_the_gate_in_both_languages(self):
        for lang, name in ((EN, "review-en"), (ZH, "review-zh")):
            out, _ = self.review_dir(lang, name)
            result = self.review(out, lang)
            with self.subTest(lang=lang):
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn("PASSED", result.stdout)

    def test_review_gate_accepts_a_review_without_issues(self):
        out, loc = self.review_dir(EN, "review-clean")
        baseline, issues = out / loc["baseline_filename"], out / loc["issues_filename"]
        for point in ("F01", "F02", "F03"):
            self.edit_row(baseline, point, 6, "Pass")
            self.edit_row(baseline, point, 7, "-")
        issues.write_text(f"# Review Issues\n\n{loc['issues_no_items_text']}\n", encoding="utf-8")
        result = self.review(out)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_review_gate_rejects_missing_evidence_and_out_of_range_values(self):
        out, loc = self.review_dir(EN, "review-bad-en")
        baseline, issues = out / loc["baseline_filename"], out / loc["issues_filename"]
        self.edit_card(issues, "R1", "Location", "")  # Location cleared: no evidence
        self.edit_card(issues, "R2", "Severity", "Critical")  # Severity outside the enum
        self.edit_row(baseline, "F01", 7, "R9")  # Refers to an issue that does not exist
        result = self.review(out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("'Location' must not be empty", result.stdout)
        self.assertIn("'Severity' must be one of Blocker, Major, Minor, Suggestion (current: Critical)", result.stdout)
        self.assertIn("'Issues' refers to an issue that does not exist: R9", result.stdout)
        self.assertIn("issue R1 is not listed in 'Issues' of any requirement point", result.stdout)

    def test_review_gate_rejects_broken_two_way_links(self):
        out, _ = self.review_dir(ZH, "review-bad-zh")
        baseline, issues = out / "需求基线.md", out / "需求评审问题清单.md"
        self.edit_row(baseline, "F03", 6, "通过")  # Marked Pass while R3 still lists it
        self.edit_row(baseline, "F03", 7, "—")
        self.edit_card(issues, "R3", "级别", "建议")  # A defect issue cannot carry the Suggestion severity
        result = self.review(out, ZH)
        self.assertEqual(result.returncode, 1)
        self.assertIn("问题 R3 未被任何需求点的「关联问题」引用", result.stdout)
        self.assertIn("类型「歧义」的问题级别须为 阻塞、严重、一般（当前：建议）", result.stdout)

    def test_review_gate_hints_at_the_missing_language_flag(self):
        out, _ = self.review_dir(ZH, "review-hint")
        result = self.review(out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("--lang zh-CN", result.stdout)

    def test_review_gate_checks_evidence_images(self):
        """Images must be deliverable-relative paths that exist and that are followed by a caption."""
        out, loc = self.review_dir(EN, "review-images-en")
        (out / "shots").mkdir()
        (out / "shots/ok.png").write_bytes(PNG)
        issues = out / loc["issues_filename"]
        first_image = len(issues.read_text(encoding="utf-8").splitlines()) + 2
        issues.write_text(issues.read_text(encoding="utf-8")
                          + f"\n![evidence]({out / 'shots/ok.png'})\n![evidence](shots/missing.png)\n\n> Caption.\n",
                          encoding="utf-8")
        result = self.review(out)
        self.assertEqual(result.returncode, 1)
        name = loc["issues_filename"]
        self.assertIn(f"{name}:{first_image}: image paths must be relative to the deliverable directory", result.stdout)
        self.assertIn(f"{name}:{first_image + 1}: image not found: shots/missing.png", result.stdout)
        self.assertIn(f"{name}:{first_image}: an image must be followed by a caption line", result.stdout)

    def test_card_issues_need_evidence_images(self):
        """Every defect card needs an evidence image, or a stated reason for having none."""
        out, loc = self.review_dir(EN, "review-cards-en")
        issues = out / loc["issues_filename"]
        cards = issues.read_text(encoding="utf-8")
        start = cards.index("## R3 ")
        stripped = re.sub(r"!\[[^\]]*\]\([^)]+\)\n+> [^\n]+\n*", "", cards[start:])
        issues.write_text(cards[:start] + stripped, encoding="utf-8")
        result = self.review(out)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"{issues.name}:{cards[:start].count(chr(10)) + 1}: issue R3 has no evidence image", result.stdout)
        issues.write_text(cards[:start] + stripped.replace("**Issue**:", "**No image reason**: The PRD is plain text only.\n\n**Issue**:", 1),
                         encoding="utf-8")
        result = self.review(out)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_review_gate_still_accepts_the_legacy_table_layout(self):
        """The single-file table layout is no longer the sample, but older deliverables must still pass."""
        for lang, name, suffix in ((EN, "review-table-en", ""), (ZH, "review-table-zh", ".zh-CN")):
            out, _ = self.review_dir(lang, name, ROOT / f"tests/fixtures/review-issues-table{suffix}.md")
            result = self.review(out, lang)
            with self.subTest(lang=lang):
                self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
