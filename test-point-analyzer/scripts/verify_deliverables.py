#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_deliverables.py — 校验测试点交付目录的确定性约束（零第三方依赖）。

用法：
    python3 scripts/verify_deliverables.py <output_dir>
    python3 scripts/verify_deliverables.py <产物目录> --lang zh-CN

多语言：
    --lang 选择交付物的语言（en | zh-CN，默认 en），决定汇总文件名、引用写法、禁用表达与提示信息；
    新增语言时在 LOCALES 中补一份同 key 的文案即可。
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "zh-CN")

REQUIRED_XMIND_ENTRIES = (
    "content.json",
    "metadata.json",
    "manifest.json",
    "cache.json",
    "content.xml",
)

# 原生晨曦（Dawn）六色集合与中心/画布规格（同时与 build_xmind.py 保持同源）
DAWN_PALETTE = (
    "#FF6B6B",
    "#FF9F69",
    "#97D3B6",
    "#88E2D7",
    "#6FD0F9",
    "#E18BEE",
)
DAWN_MAP_FILL = "#ffffff"
DAWN_CENTRAL_FILL = "#000000"
DAWN_CENTRAL_TEXT = "#FFFFFF"
DAWN_SUBTOPIC_ALPHA = "33"
WHITE_TEXT_VALUES = ("#FFFFFF", "#FFF", "#FFFFFFFF")


def dawn_reference():
    """从 build_xmind.py 读取原生晨曦配色常量，校验与生成脚本同源。"""
    import importlib.util
    from pathlib import Path as _Path

    script = _Path(__file__).with_name("build_xmind.py")
    spec = importlib.util.spec_from_file_location("_dawn_build_xmind", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 任何语言都不允许产出的 Markdown：表单测试点只进 XMind。
FORBIDDEN_MD_NAME_PARTS = ("表单分析", "form-analysis")

# 未带 --lang 却出现其他语言的交付物时输出；两种语言都写，保证读的人能看懂。
LANG_HINT = ("Hint: {file} exists in this directory. Rerun with --lang {lang} to check deliverables in that language. "
             "/ 提示：目录中存在 {file}，校验该语言产物请加 --lang {lang}。")

# 以 `_pattern` 结尾的 key 在加载时预编译为同名 `_re` 属性。
PATTERN_KEYS = (
    "reference", "foreign_reference", "shell_phrase", "placeholder_prefix", "todo_header", "cjk_punctuation",
)

LOCALES = {
    "en": {
        "todo_filename": "open-questions.md",
        # Fixed forms and forbidden expressions in deliverables
        "reference_pattern": r"\bsee\b[:\s]*([^\s\n`'\"]+?\.md)",
        "foreign_reference_pattern": r"详见[:：\s]*([^\s\n`'\"]+?\.md)",
        "shell_phrase_pattern": (
            r"\bobserv(?:e|es|ed|ing)\b"
            r"|\bview(?:s|ed|ing)?\s+(?:the\s+)?page\s+response\b"
            r"|\b(?:check|verif(?:y|ies|ied|ying)|confirm|ensure|validate)(?:s|ed|ing)?\s+(?:that|whether)\b"
        ),
        "placeholder_prefix_pattern": (
            r"\b(?:enter|input|type|fill(?:\s+in)?|insert|set|adjust(?:ed)?\s+to|select|choose|pick|apply"
            r"|use|using|with)\s+(?:the\s+|your\s+|this\s+)?test\s+data\b"
            r"|(?:(?:as\s+)?per|according\s+to|based\s+on|from)\s+(?:the\s+)?test\s+data\b"
            r"|\btest\s+data\s+(?:column|field|section|table)\b"
            r"|(?:(?:as\s+)?per|according\s+to|based\s+on|from)\s+(?:the\s+)?combinations?\b"
            r"|\b(?:values?|data)\s+(?:set|defined|given|specified|listed)\s+in\s+the\s+(?:test\s+data|combinations?)\b"
        ),
        "todo_header_pattern": r"(?:^|\|\s*)ID\s*\|\s*Source\s*\|\s*Question\s*\|\s*Reply(?:\s*\||$)",
        "cjk_punctuation_pattern": r"[，。、；：？！（）「」『』《》【】]",
        "pattern_flags": re.IGNORECASE,
        "todo_no_items_text": "No open questions from this analysis.",
        "todo_reply_placeholder": "(Pending reply)",
        "label_shell": "empty-shell verb",
        "label_placeholder": "mechanical data placeholder prefix",
        "label_cjk_punctuation": "Chinese punctuation",
        # Command line
        "cli_description": "Check a PRD test point analysis output directory for completeness and format compliance.",
        "cli_output_dir": "Path to the output directory.",
        "cli_lang": "Deliverable language: summary file name, reference form, and forbidden expressions (default: {default}).",
        # Messages
        "err_no_xmind": "No usable .xmind file found.",
        "err_zip_missing": "{name}: zip is missing {missing}",
        "err_bad_xmind": "{name}: not a valid XMind file ({exc})",
        "err_no_sheet": "{name}: content.json has no valid sheet object",
        "err_no_root": "{name}: rootTopic is missing",
        "err_root_structure": "{name}: root topic structure must be org.xmind.ui.logic.right (current: {current})",
        "err_bad_ids": "{name}: empty or duplicate topic IDs",
        "err_theme_missing": "{name}: the sheet has no embedded Dawn palette (theme object) in content.json",
        "err_theme_palette": "{name}: the embedded Dawn theme does not match the native specification: {detail}",
        "err_root_style": "{name}: central topic '{title}' must use black fill (#000000) and white text (#FFFFFF) (current: {detail})",
        "err_branch_color": "{name}: level-1 branch '{title}' fill {actual!r} is not in the 6 native Dawn colors or uses white text",
        "err_subtopic_fill": "{name}: descendant topic '{title}' fill {actual!r} must be its branch color 20% tint {expected!r} with dark text",
        "err_reference_missing": "{name}: the file referenced by 'See {ref}' does not exist in the output directory",
        "err_foreign_reference": "{name}: '{match}' is the Chinese reference form; English deliverables must use 'See <filename>.md'",
        "err_forbidden_xlsx": "Excel files are forbidden: {rel}",
        "err_forbidden_form_md": "Form-analysis Markdown is forbidden: {rel}",
        "err_todo_missing": "Summary file is missing: {name}",
        "err_todo_unreadable": "{name} could not be read ({exc})",
        "err_todo_format": (
            "{name} does not match the required format: it must contain the header 'ID | Source | Question | Reply' "
            "and '{placeholder}', or state '{no_items}' in the body"
        ),
        "err_xmind_forbidden": "{name} node contains a forbidden expression ({label}) '{match}': {title}",
        "err_md_unreadable": "{rel} could not be read ({exc})",
        "err_md_forbidden": "{rel}:{lineno} contains a forbidden expression ({label}) '{match}': {line}",
        "err_not_dir": "Output directory does not exist or is not a directory: {out_dir}",
    },
    "zh-CN": {
        "todo_filename": "待确认项.md",
        # 交付物中的固定写法与禁用表达
        "reference_pattern": r"详见[:：\s]*([^\s\n`'“”]+?\.md)",
        "foreign_reference_pattern": r"(?i)\bsee\b[:\s]*[^\s\n`'“”]+?\.md",
        "shell_phrase_pattern": r"观察|查看页面响应",
        "placeholder_prefix_pattern": r"按测试数据设定的|输入测试数据设定的|调整至测试数据设定的|按组合设定的",
        "todo_header_pattern": r"(?:^|\|\s*)编号\s*\|\s*来源\s*\|\s*待确认问题\s*\|\s*回复(?:\s*\||$)",
        "cjk_punctuation_pattern": None,
        "pattern_flags": 0,
        "todo_no_items_text": "本次分析无待确认项",
        "todo_reply_placeholder": "（待回复）",
        "label_shell": "空壳词",
        "label_placeholder": "机械数据占位前缀",
        "label_cjk_punctuation": "中文标点",
        # 命令行
        "cli_description": "校验 PRD 测试点分析产物目录的完整性与格式规范。",
        "cli_output_dir": "产物输出目录路径",
        "cli_lang": "交付物语言：汇总文件名、引用写法与禁用表达（默认：{default}）",
        # 提示信息
        "err_no_xmind": "缺少可用的 .xmind 文件。",
        "err_zip_missing": "{name}: zip 内缺少 {missing}",
        "err_bad_xmind": "{name}: 无法解析为有效 XMind 文件（{exc}）",
        "err_no_sheet": "{name}: content.json 缺少有效的画布对象",
        "err_no_root": "{name}: 缺少 rootTopic",
        "err_root_structure": "{name}: 根节点结构必须为 org.xmind.ui.logic.right（当前：{current}）",
        "err_bad_ids": "{name}: 存在空或重复的节点 ID",
        "err_theme_missing": "{name}: content.json 的 sheet 缺少内嵌的晨曦配色（theme 对象）",
        "err_theme_palette": "{name}: 内嵌晨曦主题不符合原生规格（{detail}）",
        "err_root_style": "{name}: 中心主题「{title}」必须为黑底（#000000）白字（#FFFFFF）（当前：{detail}）",
        "err_branch_color": "{name}: 一级分支「{title}」填充色 {actual!r} 不在原生晨曦六色集合中或误用了白字",
        "err_subtopic_fill": "{name}: 子级节点「{title}」填充色 {actual!r} 须为其一级支色 20% 浅底 {expected!r} 且文字深色",
        "err_reference_missing": "{name}: 引用「详见 {ref}」对应的文件在输出目录不存在",
        "err_foreign_reference": "{name}: 引用写法「{match}」不符合中文规范，应写「详见 <文件名>.md」",
        "err_forbidden_xlsx": "禁止生成 Excel 文件：{rel}",
        "err_forbidden_form_md": "禁止生成表单分析 Markdown：{rel}",
        "err_todo_missing": "缺少汇总文件：{name}",
        "err_todo_unreadable": "{name} 读取失败（{exc}）",
        "err_todo_format": (
            "{name} 格式不符合要求：须包含表头「编号 | 来源 | 待确认问题 | 回复」及「{placeholder}」，"
            "或正文写明「{no_items}」"
        ),
        "err_xmind_forbidden": "{name} 节点包含禁用{label}「{match}」：{title}",
        "err_md_unreadable": "{rel} 读取失败（{exc}）",
        "err_md_forbidden": "{rel}:{lineno} 包含禁用{label}「{match}」：{line}",
        "err_not_dir": "产物目录不存在或不是目录：{out_dir}",
    },
}


def t(loc, key, **kwargs):
    """取当前语言的文案模板并填充占位符。"""
    return getattr(loc, key).format(**kwargs)


def load_locale(lang):
    """把某语言的文案表展开为运行时对象，正则预编译；缺失的检查项对应 None。"""
    data = LOCALES[lang]
    loc = SimpleNamespace(lang=lang, **data)
    for key in PATTERN_KEYS:
        pattern = data.get(key + "_pattern")
        setattr(loc, key + "_re", re.compile(pattern, data.get("pattern_flags", 0)) if pattern else None)
    return loc


def text_checks(loc):
    """(错误标签, 正则) 列表：空壳词、机械数据占位前缀，以及英文交付物中的中文标点。"""
    checks = [
        (loc.label_shell, loc.shell_phrase_re),
        (loc.label_placeholder, loc.placeholder_prefix_re),
    ]
    if loc.cjk_punctuation_re is not None:
        checks.append((loc.label_cjk_punctuation, loc.cjk_punctuation_re))
    return checks


def collect_topics(topic):
    """递归提取 XMind 主题节点，返回 (id, title) 列表。"""
    items = [(topic.get("id"), topic.get("title", ""))]
    children = topic.get("children") or {}
    for bucket in children.values():
        if isinstance(bucket, list):
            for child in bucket:
                if isinstance(child, dict):
                    items.extend(collect_topics(child))
    return items


def _walk_descendants(topic):
    """遍历某节点下的全部后代节点（不含该节点自身）。"""
    for bucket in (topic.get("children") or {}).values():
        if isinstance(bucket, list):
            for child in bucket:
                if isinstance(child, dict):
                    yield child
                    yield from _walk_descendants(child)


def _is_white_text(color):
    return isinstance(color, str) and color.strip().upper() in WHITE_TEXT_VALUES


def check_dawn_theme(name, sheet, root, errors, loc):
    """校验 sheet 内嵌的原生晨曦（Dawn）主题、一级分支六色与子级支色 +33 浅底。"""
    theme = sheet.get("theme")
    if not isinstance(theme, dict) or not theme.get("map") or not theme.get("centralTopic"):
        errors.append(t(loc, "err_theme_missing", name=name))
        return

    builder = dawn_reference()
    palette = tuple(c.upper() for c in getattr(builder, "PALETTE", DAWN_PALETTE))
    palette_set = set(palette)
    map_fill_expected = getattr(builder, "MAP_FILL", DAWN_MAP_FILL).lower()
    central_fill_expected = getattr(builder, "CENTRAL_FILL", DAWN_CENTRAL_FILL).upper()
    central_text_expected = getattr(builder, "CENTRAL_TEXT", DAWN_CENTRAL_TEXT).upper()
    alpha_suffix = getattr(builder, "SUBTOPIC_ALPHA", DAWN_SUBTOPIC_ALPHA).upper()

    # 1. 校验六个原色存在于 theme（及白画布、中心主题黑底白字）
    detail = []
    map_props = (theme.get("map") or {}).get("properties") or {}
    actual_map_fill = str(map_props.get("svg:fill", ""))
    if actual_map_fill.lower() != map_fill_expected:
        detail.append(f"map svg:fill {actual_map_fill!r} != {map_fill_expected!r}")

    theme_color_tokens = set()
    for field in ("multi-line-colors", "color-list"):
        raw = map_props.get(field)
        if isinstance(raw, str):
            theme_color_tokens.update(tok.upper() for tok in raw.split())
    missing_palette = [c for c in palette if c not in theme_color_tokens]
    if missing_palette:
        detail.append(f"missing palette colors in theme: {', '.join(missing_palette)}")

    central_props = (theme.get("centralTopic") or {}).get("properties") or {}
    actual_central_fill = str(central_props.get("svg:fill", ""))
    actual_central_text = str(central_props.get("fo:color", ""))
    if actual_central_fill.upper() != central_fill_expected:
        detail.append(f"centralTopic svg:fill {actual_central_fill!r} != {central_fill_expected!r}")
    if actual_central_text.upper() != central_text_expected:
        detail.append(f"centralTopic fo:color {actual_central_text!r} != {central_text_expected!r}")

    if detail:
        errors.append(t(loc, "err_theme_palette", name=name, detail="; ".join(detail)))
        return

    # 2. 校验中心主题节点样式（黑底白字）
    root_props = (root.get("style") or {}).get("properties") or {}
    root_fill = root_props.get("svg:fill")
    effective_root_fill = root_fill if isinstance(root_fill, str) and root_fill and root_fill != "inherited" \
        else actual_central_fill
    root_text = root_props.get("fo:color")
    effective_root_text = root_text if isinstance(root_text, str) and root_text and root_text != "inherited" \
        else actual_central_text
    if effective_root_fill.upper() != central_fill_expected or effective_root_text.upper() != central_text_expected:
        errors.append(t(
            loc,
            "err_root_style",
            name=name,
            title=root.get("title", ""),
            detail=f"svg:fill={effective_root_fill!r}, fo:color={effective_root_text!r}",
        ))
        return

    # 3. 校验每个一级分支色 ∈ 六色集合，及其所有后代节点填充为其支色 +33 浅底（文字深色）
    branches = (root.get("children") or {}).get("attached") or []
    for branch in branches:
        if not isinstance(branch, dict):
            continue
        b_props = (branch.get("style") or {}).get("properties") or {}
        b_fill = b_props.get("svg:fill")
        b_text = b_props.get("fo:color")
        if not isinstance(b_fill, str) or b_fill.upper() not in palette_set or _is_white_text(b_text):
            errors.append(t(
                loc,
                "err_branch_color",
                name=name,
                title=branch.get("title", ""),
                actual=b_fill,
            ))
            return

        expected_sub_fill = f"{b_fill.upper()}{alpha_suffix}"
        for sub in _walk_descendants(branch):
            s_props = (sub.get("style") or {}).get("properties") or {}
            s_fill = s_props.get("svg:fill")
            s_text = s_props.get("fo:color")
            if not isinstance(s_fill, str) or s_fill.upper() != expected_sub_fill or _is_white_text(s_text):
                errors.append(t(
                    loc,
                    "err_subtopic_fill",
                    name=name,
                    title=sub.get("title", ""),
                    actual=s_fill,
                    expected=expected_sub_fill,
                ))
                return


def check_xmind_files(out_dir, loc, errors):
    """校验 .xmind 文件可用性、向右逻辑图结构，返回提取的 (xmind_name, topics) 列表。"""
    xmind_files = sorted(
        p for p in out_dir.iterdir() if p.is_file() and p.suffix.lower() == ".xmind"
    )
    if not xmind_files:
        errors.append(loc.err_no_xmind)
        return []

    parsed = []
    for xp in xmind_files:
        try:
            with zipfile.ZipFile(xp) as zf:
                names = set(zf.namelist())
                missing = [e for e in REQUIRED_XMIND_ENTRIES if e not in names]
                if missing:
                    errors.append(t(loc, "err_zip_missing", name=xp.name, missing=", ".join(missing)))
                    continue
                sheets = json.loads(zf.read("content.json").decode("utf-8"))
        except (zipfile.BadZipFile, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(t(loc, "err_bad_xmind", name=xp.name, exc=exc))
            continue

        if not isinstance(sheets, list) or not sheets or not isinstance(sheets[0], dict):
            errors.append(t(loc, "err_no_sheet", name=xp.name))
            continue

        root = sheets[0].get("rootTopic")
        if not isinstance(root, dict):
            errors.append(t(loc, "err_no_root", name=xp.name))
            continue

        if root.get("structureClass") != "org.xmind.ui.logic.right":
            errors.append(t(loc, "err_root_structure", name=xp.name, current=root.get("structureClass")))

        topics = collect_topics(root)
        ids = [tid for tid, _ in topics]
        if any(not tid for tid in ids) or len(ids) != len(set(ids)):
            errors.append(t(loc, "err_bad_ids", name=xp.name))

        check_dawn_theme(xp.name, sheets[0], root, errors, loc)
        parsed.append((xp.name, topics))
    return parsed


def check_references(out_dir, parsed_xminds, loc, errors):
    """提取 XMind 中 `详见 <filename>.md` 引用并校验文件在输出目录存在，同时拦截其他语言的引用写法。"""
    for xmind_name, topics in parsed_xminds:
        for _, title in topics:
            foreign = loc.foreign_reference_re.search(title)
            if foreign:
                errors.append(t(loc, "err_foreign_reference", name=xmind_name, match=foreign.group(0)))
            for ref in loc.reference_re.findall(title):
                ref_path = out_dir / ref
                if not ref_path.is_file():
                    errors.append(t(loc, "err_reference_missing", name=xmind_name, ref=ref))


def check_forbidden_files(out_dir, loc, errors):
    """校验输出目录不存在 *表单分析*.md 与 .xlsx。"""
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out_dir)
        if path.suffix.lower() == ".xlsx":
            errors.append(t(loc, "err_forbidden_xlsx", rel=rel))
        if path.suffix.lower() == ".md" and any(part in path.name.lower() for part in FORBIDDEN_MD_NAME_PARTS):
            errors.append(t(loc, "err_forbidden_form_md", rel=rel))


def check_todo_summary(out_dir, loc, errors):
    """校验汇总文件存在且符合固定结构或无待确认声明。"""
    todo_path = out_dir / loc.todo_filename
    if not todo_path.is_file():
        errors.append(t(loc, "err_todo_missing", name=loc.todo_filename))
        return

    try:
        text = todo_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(t(loc, "err_todo_unreadable", name=loc.todo_filename, exc=exc))
        return

    if loc.todo_no_items_text in text:
        return

    has_header = bool(loc.todo_header_re.search(text))
    has_placeholder = loc.todo_reply_placeholder in text
    if not (has_header and has_placeholder):
        errors.append(t(loc, "err_todo_format", name=loc.todo_filename,
                        placeholder=loc.todo_reply_placeholder, no_items=loc.todo_no_items_text))


def scan_forbidden_phrases(out_dir, parsed_xminds, loc, errors):
    """正则扫描 XMind 与 .md 文本中的空壳词及机械数据占位前缀。"""
    checks = text_checks(loc)
    for xmind_name, topics in parsed_xminds:
        for _, title in topics:
            for label, pattern in checks:
                match = pattern.search(title)
                if match:
                    errors.append(t(loc, "err_xmind_forbidden", name=xmind_name, label=label,
                                    match=match.group(0), title=title))

    for md_path in sorted(out_dir.rglob("*.md")):
        if not md_path.is_file():
            continue
        rel = md_path.relative_to(out_dir)
        try:
            lines = md_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(t(loc, "err_md_unreadable", rel=rel, exc=exc))
            continue

        for lineno, line in enumerate(lines, start=1):
            for label, pattern in checks:
                match = pattern.search(line)
                if match:
                    errors.append(t(loc, "err_md_forbidden", rel=rel, lineno=lineno, label=label,
                                    match=match.group(0), line=line.strip()))


def verify_directory(out_dir, loc):
    errors = []
    if not out_dir.exists() or not out_dir.is_dir():
        return [t(loc, "err_not_dir", out_dir=out_dir)]

    parsed_xminds = check_xmind_files(out_dir, loc, errors)
    check_references(out_dir, parsed_xminds, loc, errors)
    check_forbidden_files(out_dir, loc, errors)
    check_todo_summary(out_dir, loc, errors)
    scan_forbidden_phrases(out_dir, parsed_xminds, loc, errors)
    return errors


def language_hint(out_dir, lang):
    """未显式指定 --lang、目录里却只有其他语言的汇总文件时，提示补上语言参数。"""
    if lang != DEFAULT_LANG:
        return None
    if (out_dir / LOCALES[lang]["todo_filename"]).is_file():
        return None
    for other in SUPPORTED_LANGS:
        if other != lang and (out_dir / LOCALES[other]["todo_filename"]).is_file():
            return LANG_HINT.format(file=LOCALES[other]["todo_filename"], lang=other)
    return None


def parse_args(argv=None):
    """先取 --lang，再用对应语言构建完整的参数帮助。"""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG)
    known, _ = pre.parse_known_args(argv)
    msg = LOCALES[known.lang]

    parser = argparse.ArgumentParser(description=msg["cli_description"])
    parser.add_argument("output_dir", help=msg["cli_output_dir"])
    parser.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG,
                        help=msg["cli_lang"].format(default=DEFAULT_LANG))
    return parser.parse_args(argv), msg


def main():
    args, msg = parse_args()

    out_dir = Path(args.output_dir).resolve()
    errors = verify_directory(out_dir, load_locale(args.lang))
    if errors:
        print(f"FAILED: {out_dir}")
        for err in errors:
            print(f"  - {err}")
        hint = language_hint(out_dir, args.lang)
        if hint:
            print(f"  {hint}")
        sys.exit(1)

    print(f"PASSED: {out_dir}")


if __name__ == "__main__":
    main()
