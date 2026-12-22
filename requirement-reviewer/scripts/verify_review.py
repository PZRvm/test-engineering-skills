#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_review.py — 校验需求评审交付目录的确定性约束（零第三方依赖）。

校验走查覆盖、双向对应、取值与格式；问题清单里的证据图须是存在的相对路径、图后紧跟图注，
缺陷类问题至少配一张图（确实无图可配时在卡片里写明「无配图原因」）。

用法：
    python3 scripts/verify_review.py <output_dir>
    python3 scripts/verify_review.py <产物目录> --lang zh-CN

多语言：
    --lang 选择交付物的语言（en | zh-CN，默认 en），决定产物文件名、表头、取值与提示信息；
    新增语言时在 LOCALES 中补一份同 key 的文案即可。
"""

import argparse
import posixpath
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "zh-CN")

# 未带 --lang 却存在其他语言的交付物时输出；两种语言都写，保证读的人能看懂。
LANG_HINT = ("Hint: {file} exists in this directory. Rerun with --lang {lang} to check deliverables in that language. "
             "/ 提示：目录中存在 {file}，校验该语言产物请加 --lang {lang}。")

# 以 `_pattern` 结尾的 key 在加载时预编译为同名 `_re` 属性。
PATTERN_KEYS = (
    "points_header", "fields_header", "states_header", "rules_header", "issues_header",
    "point_id", "issue_id", "product_id", "product_banned_labels", "html_banned_labels",
    "product_leaked_id", "uncertain_heading", "cjk_punctuation",
)

# Markdown 表格表头下方的分隔行单元格，如 `---`、`:---:`。
SEPARATOR_CELL = re.compile(r":?-{3,}:?")

# Markdown 图片行：![替代文字](相对路径)；带协议头或以斜杠开头的路径不是产物目录下的相对路径。
IMAGE_LINE = re.compile(r"^!\[[^\]]*\]\(([^)\s]+)\)\s*$")
IMAGE_INLINE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
HTML_IMG_TAG = re.compile(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)
NON_RELATIVE = re.compile(r"^(?:[A-Za-z][\w+.-]*:|/|\\)")
MD_LINK_TARGET = re.compile(r"(!?\[[^\]]*\])\([^)]+\)")
HTML_TAG = re.compile(r"<[^>]+>")
HTML_SKIP_TAGS = frozenset({"script", "style", "head", "nav"})
HTML_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
HTML_CONTAINER_TAGS = frozenset({"article", "section", "div"})
PRODUCT_ITEM_HEADING = re.compile(r"^#{2,6}\s+(P\d+)(?![A-Za-z0-9])(.*)$")
PRODUCT_ID_EXACT = re.compile(r"^P\d+$")
PRODUCT_ID_PREFIX = re.compile(r"^(P\d+)(?![A-Za-z0-9])")

# 需求点清单固定列：编号 | 功能点 | 角色 | 端 | PRD 位置 | 原型页面 | 评审结果 | 关联问题
POINT_ID, RESULT, POINT_ISSUES = 0, 6, 7
POINT_REQUIRED = (1, 2, 3, 4, 5)
# 问题清单固定列：编号 | 级别 | 类型 | 关联需求点 | 位置 | 原文引用 | 问题 | 影响 | 建议 | 回复
ISSUE_ID, SEVERITY, KIND, ISSUE_POINTS, IMPACT, SUGGESTION, REPLY = 0, 1, 2, 3, 7, 8, 9
ISSUE_EVIDENCE = (4, 5, 6)

LOCALES = {
    "en": {
        "baseline_filename": "requirement-baseline.md",
        "issues_filename": "review-issues.md",
        "product_filename": "product-decision-list.md",
        "list_separator": ", ",
        # 交付物中的固定写法与取值
        "points_header_pattern": (
            r"(?:^|\|\s*)ID\s*\|\s*Feature\s*\|\s*Role\s*\|\s*Platform\s*\|\s*PRD Location"
            r"\s*\|\s*Prototype Page\s*\|\s*Result\s*\|\s*Issues(?:\s*\||$)"
        ),
        "fields_header_pattern": (
            r"(?:^|\|\s*)Point\s*\|\s*Field\s*\|\s*Required\s*\|\s*Type & Limits\s*\|\s*Default\s*\|\s*Source(?:\s*\||$)"
        ),
        "states_header_pattern": (
            r"(?:^|\|\s*)Point\s*\|\s*State\s*\|\s*Available Actions\s*\|\s*Next State\s*\|\s*Trigger\s*\|\s*Source(?:\s*\||$)"
        ),
        "rules_header_pattern": r"(?:^|\|\s*)Point\s*\|\s*Rule\s*\|\s*Definition\s*\|\s*Source(?:\s*\||$)",
        "issues_header_pattern": (
            r"(?:^|\|\s*)ID\s*\|\s*Severity\s*\|\s*Type\s*\|\s*Requirement Point\s*\|\s*Location"
            r"\s*\|\s*Source Text\s*\|\s*Issue\s*\|\s*Impact\s*\|\s*Suggestion\s*\|\s*Reply(?:\s*\||$)"
        ),
        "point_id_pattern": r"(?<![A-Za-z0-9])F\d+",
        "issue_id_pattern": r"(?<![A-Za-z0-9])R\d+",
        "product_id_pattern": r"(?<![A-Za-z0-9])P\d+(?![A-Za-z0-9])",
        "product_severity_values": ["Blocker", "Major"],
        "product_banned_labels_pattern": (
            r"(?:^\s*>\s*Caption\s*:|\*\*(?:Affected points(?:\s*/\s*Location)?|Location|"
            r"Source(?: Text| and Prototype State)?|Linked internal issues|R\d+\s+evidence)\*\*)"
        ),
        "html_banned_labels_pattern": (
            r"(?:Caption\s*:|Affected points(?:\s*/\s*Location)?\s*:|Source and Prototype State\s*:|"
            r"Linked internal issues\s*:|R\d+\s+evidence)"
        ),
        "product_leaked_id_pattern": r"(?<![A-Za-z0-9_-])(?:R\d+|F\d+)(?![A-Za-z0-9_-])",
        "uncertain_heading_pattern": r"(?i)uncertain\s+items",
        "cjk_punctuation_pattern": r"[，。、；：？！（）「」『』《》【】]",
        "pattern_flags": 0,
        "issues_no_items_text": "No functional requirement issues found in this review.",
        "reply_placeholder": "(Pending reply)",
        "not_applicable_text": "Not involved in this requirement.",
        "no_issue_mark": "-",
        "result_values": ["Pass", "Issues found"],
        "severity_values": ["Blocker", "Major", "Minor", "Suggestion"],
        "type_values": ["Missing", "Conflict", "Ambiguous", "Untestable", "Suggestion"],
        "issues_column": "Issues",
        "label_fields": "field rule table",
        "label_states": "state and action table",
        "label_rules": "business rule table",
        # 命令行
        "cli_description": "Check a requirement review output directory for walk-through coverage, evidence, and format compliance.",
        "cli_output_dir": "Path to the output directory.",
        "cli_lang": "Deliverable language: file names, table headers, allowed values, and messages (default: {default}).",
        # 提示信息
        "err_not_dir": "Output directory does not exist or is not a directory: {out_dir}",
        "err_file_missing": "Deliverable file is missing: {name}",
        "err_file_unreadable": "{name} could not be read ({exc})",
        "err_points_table": (
            "{name} is missing the requirement point table: it must contain the header "
            "'ID | Feature | Role | Platform | PRD Location | Prototype Page | Result | Issues'"
        ),
        "err_points_empty": "{name}: the requirement point table has no rows",
        "err_row_columns": "{name}:{lineno}: column count mismatch: the header has {expected} columns, this row has {actual}",
        "err_cell_empty": "{name}:{lineno}: '{column}' must not be empty",
        "err_value": "{name}:{lineno}: '{column}' must be one of {allowed} (current: {value})",
        "err_point_id": "{name}:{lineno}: a requirement point ID must be F followed by a number (e.g. F01): {value}",
        "err_point_duplicate": "{name}:{lineno}: duplicate requirement point ID: {id}",
        "err_point_numbering": "{name}: requirement point IDs must start at F1 and increase without gaps: {ids}",
        "err_point_missing_issues": "{name}:{lineno}: a point with Result '{result}' must list issue IDs in '{column}': {id}",
        "err_point_pass_with_issues": "{name}:{lineno}: a point with Result '{result}' must keep '{column}' as '{mark}': {id}",
        "err_rule_table_missing": "{name} is missing the {table}: add a table with its header, or state '{text}'",
        "err_point_reference": "{name}:{lineno}: '{column}' refers to a requirement point that does not exist: {ref}",
        "err_issues_table": (
            "{name} is missing the issue table: it must contain the header 'ID | Severity | Type | Requirement Point | "
            "Location | Source Text | Issue | Impact | Suggestion | Reply', or state '{text}' in the body"
        ),
        "err_issues_empty": "{name}: the issue table has no rows",
        "err_issue_id": "{name}:{lineno}: an issue ID must be R followed by a number (e.g. R1): {value}",
        "err_issue_duplicate": "{name}:{lineno}: duplicate issue ID: {id}",
        "err_issue_numbering": "{name}: issue IDs must start at R1 and increase without gaps: {ids}",
        "err_severity_type_mismatch": "{name}:{lineno}: the Severity of a '{kind}' issue must be one of {allowed} (current: {value})",
        "err_reply_empty": "{name}:{lineno}: '{column}' must hold a reply; write '{placeholder}' until the reply arrives",
        "err_issue_reference_missing": "{name}:{lineno}: '{column}' refers to an issue that does not exist: {ref}",
        "err_issue_unreferenced": "{name}: issue {id} is not listed in '{column}' of any requirement point",
        "err_issue_point_mismatch": "{name}: issue {id} lists points ({forward}) but the requirement point table refers to it from ({back})",
        "err_declared_but_referenced": "{name} states '{text}' but the requirement baseline still refers to issues: {refs}",
        "err_cjk_punctuation": "{name}:{lineno}: Chinese punctuation '{match}' in English deliverables: {line}",
        # 证据图
        "no_image_field": "No image reason",
        # 卡片式问题条目的字段标签与列名
        "card": {
            "header": ["ID", "Severity", "Type", "Requirement Point", "Location", "Source Text",
                       "Issue", "Impact", "Suggestion", "Reply"],
            "severity": "Severity", "kind": "Type", "location": "Location",
            "state": "Source and Prototype State", "source_text": "Source Text",
            "issue": "Issue", "impact": "Impact", "suggestion": "Suggestion", "reply": "Reply",
        },
        "err_image_not_relative": "{name}:{lineno}: image paths must be relative to the deliverable directory: {path}",
        "err_image_missing": "{name}:{lineno}: image not found: {path}",
        "err_image_caption": "{name}:{lineno}: an image must be followed by a caption line starting with '>'",
        "err_card_no_image": (
            "{name}:{lineno}: issue {id} has no evidence image: add annotated evidence or state '{field}: <reason>'"
        ),
        # 产品精简决策问题清单
        "err_product_md_missing": "{html_name} exists, but companion Markdown file is missing: {md_name}",
        "err_product_empty": "{name}: product decision list has no P items (or state '{text}')",
        "err_product_duplicate": "{name}:{lineno}: duplicate product item ID: {id}",
        "err_product_numbering": "{name}: product item IDs must start at P1 and increase without gaps: {ids}",
        "err_product_no_severity": "{name}:{lineno}: item {id} must include severity ({allowed})",
        "err_product_no_image": (
            "{name}:{lineno}: item {id} has no screenshot: add a relative image or state '{field}: <reason>'"
        ),
        "err_product_banned_label": "{name}:{lineno}: product list must not contain internal trace/caption label '{match}': {line}",
        "err_product_leaked_id": "{name}:{lineno}: product list must not expose internal ID '{match}': {line}",
        "err_product_html_ids_mismatch": "{html_name}: HTML item IDs ({html_ids}) do not match Markdown item IDs ({md_ids})",
        "err_product_html_title_mismatch": "{html_name}: item {id} title mismatch; Markdown expects '{title}'",
        "err_product_html_severity_mismatch": "{html_name}: item {id} severity mismatch; Markdown expects '{severity}'",
        "err_product_html_images_mismatch": "{html_name}: item {id} images ({html_imgs}) do not match Markdown ({md_imgs})",
        "err_product_html_banned_label": "{html_name}: HTML visible text contains banned trace/caption label '{match}'",
        "err_product_html_leaked_id": "{html_name}: HTML visible text exposes internal ID '{match}'",
    },
    "zh-CN": {
        "baseline_filename": "需求基线.md",
        "issues_filename": "需求评审问题清单.md",
        "product_filename": "产品评审精简问题清单.md",
        "list_separator": "、",
        # 交付物中的固定表头、编号与禁用表达
        "points_header_pattern": (
            r"(?:^|\|\s*)需求点\s*\|\s*功能点\s*\|\s*角色\s*\|\s*端\s*\|\s*PRD 位置"
            r"\s*\|\s*原型页面\s*\|\s*评审结果\s*\|\s*关联问题(?:\s*\||$)"
        ),
        "fields_header_pattern": (
            r"(?:^|\|\s*)所属需求点\s*\|\s*字段\s*\|\s*必填\s*\|\s*类型与限制\s*\|\s*默认值\s*\|\s*来源(?:\s*\||$)"
        ),
        "states_header_pattern": (
            r"(?:^|\|\s*)所属需求点\s*\|\s*状态\s*\|\s*可执行操作\s*\|\s*迁移到\s*\|\s*触发动作\s*\|\s*来源(?:\s*\||$)"
        ),
        "rules_header_pattern": r"(?:^|\|\s*)所属需求点\s*\|\s*规则\s*\|\s*口径\s*\|\s*来源(?:\s*\||$)",
        "issues_header_pattern": (
            r"(?:^|\|\s*)编号\s*\|\s*级别\s*\|\s*类型\s*\|\s*关联需求点\s*\|\s*位置\s*\|\s*原文引用"
            r"\s*\|\s*问题\s*\|\s*影响\s*\|\s*建议\s*\|\s*回复(?:\s*\||$)"
        ),
        "point_id_pattern": r"(?<![A-Za-z0-9])F\d+",
        "issue_id_pattern": r"(?<![A-Za-z0-9])R\d+",
        "product_id_pattern": r"(?<![A-Za-z0-9])P\d+(?![A-Za-z0-9])",
        "product_severity_values": ["阻塞", "严重"],
        "product_banned_labels_pattern": (
            r"(?:^\s*>\s*图注\s*[：:]|\*\*(?:涉及需求点(?:[／/]位置)?|位置|"
            r"原文(?:引用|与原型现状)?|对应全量问题|R\d+\s*证据)\*\*)"
        ),
        "html_banned_labels_pattern": (
            r"(?:图注\s*[：:]|涉及需求点(?:[／/]位置)?\s*[：:]|原文与原型现状\s*[：:]|"
            r"对应全量问题\s*[：:]|R\d+\s*证据)"
        ),
        "product_leaked_id_pattern": r"(?<![A-Za-z0-9_-])(?:R\d+|F\d+)(?![A-Za-z0-9_-])",
        "uncertain_heading_pattern": r"拿不准",
        "cjk_punctuation_pattern": None,
        "pattern_flags": 0,
        "issues_no_items_text": "本次评审未发现功能需求问题",
        "reply_placeholder": "（待回复）",
        "not_applicable_text": "本次需求不涉及",
        "no_issue_mark": "—",
        "result_values": ["通过", "有问题"],
        "severity_values": ["阻塞", "严重", "一般", "建议"],
        "type_values": ["缺失", "矛盾", "歧义", "不可测", "建议"],
        "issues_column": "关联问题",
        "label_fields": "字段规则表",
        "label_states": "状态与操作表",
        "label_rules": "业务口径表",
        # 命令行
        "cli_description": "校验需求评审产物目录的走查覆盖、证据与格式规范。",
        "cli_output_dir": "产物输出目录路径",
        "cli_lang": "交付物语言：产物文件名、表头、取值与提示信息（默认：{default}）",
        # 提示信息
        "err_not_dir": "产物目录不存在或不是目录：{out_dir}",
        "err_file_missing": "缺少交付文件：{name}",
        "err_file_unreadable": "{name} 读取失败（{exc}）",
        "err_points_table": "{name} 缺少需求点清单表：须含表头「需求点 | 功能点 | 角色 | 端 | PRD 位置 | 原型页面 | 评审结果 | 关联问题」",
        "err_points_empty": "{name} 需求点清单表没有任何需求点",
        "err_row_columns": "{name}:{lineno} 列数不符：表头 {expected} 列，该行 {actual} 列",
        "err_cell_empty": "{name}:{lineno}「{column}」不得为空",
        "err_value": "{name}:{lineno}「{column}」取值须为 {allowed}（当前：{value}）",
        "err_point_id": "{name}:{lineno} 需求点编号须为 F 加数字（如 F01）：{value}",
        "err_point_duplicate": "{name}:{lineno} 需求点编号重复：{id}",
        "err_point_numbering": "{name} 需求点编号须从 F1 起连续递增：{ids}",
        "err_point_missing_issues": "{name}:{lineno} 评审结果为「{result}」的需求点须在「{column}」填写问题编号：{id}",
        "err_point_pass_with_issues": "{name}:{lineno} 评审结果为「{result}」的需求点「{column}」须为「{mark}」：{id}",
        "err_rule_table_missing": "{name} 缺少{table}：须含对应表头，或写明「{text}」",
        "err_point_reference": "{name}:{lineno}「{column}」引用的需求点不存在：{ref}",
        "err_issues_table": (
            "{name} 缺少问题清单表：须含表头「编号 | 级别 | 类型 | 关联需求点 | 位置 | 原文引用 | 问题 | 影响 | 建议 | 回复」，"
            "或正文写明「{text}」"
        ),
        "err_issues_empty": "{name} 问题清单表没有任何问题",
        "err_issue_id": "{name}:{lineno} 问题编号须为 R 加数字（如 R1）：{value}",
        "err_issue_duplicate": "{name}:{lineno} 问题编号重复：{id}",
        "err_issue_numbering": "{name} 问题编号须从 R1 起连续递增：{ids}",
        "err_severity_type_mismatch": "{name}:{lineno} 类型「{kind}」的问题级别须为 {allowed}（当前：{value}）",
        "err_reply_empty": "{name}:{lineno}「{column}」须填写回复，暂无回复时填「{placeholder}」",
        "err_issue_reference_missing": "{name}:{lineno}「{column}」引用的问题不存在：{ref}",
        "err_issue_unreferenced": "{name} 问题 {id} 未被任何需求点的「{column}」引用",
        "err_issue_point_mismatch": "{name} 问题 {id} 的关联需求点为（{forward}），需求点清单的反向引用为（{back}）",
        "err_declared_but_referenced": "{name} 已写明「{text}」，但需求基线仍引用了问题：{refs}",
        "err_cjk_punctuation": "{name}:{lineno} 英文交付物包含中文标点「{match}」：{line}",
        # 证据图
        "no_image_field": "无配图原因",
        # 卡片式问题条目的字段标签与列名
        "card": {
            "header": ["编号", "级别", "类型", "关联需求点", "位置", "原文引用", "问题", "影响", "建议", "回复"],
            "severity": "级别", "kind": "类型", "location": "位置",
            "state": "原文与原型现状", "source_text": "原文引用",
            "issue": "问题", "impact": "影响", "suggestion": "建议", "reply": "回复",
        },
        "err_image_not_relative": "{name}:{lineno} 图片路径须为产物目录下的相对路径：{path}",
        "err_image_missing": "{name}:{lineno} 图片不存在：{path}",
        "err_image_caption": "{name}:{lineno} 图片下一行须紧跟引用块图注（> 图注：…）",
        "err_card_no_image": "{name}:{lineno} 问题 {id} 没有证据图：补红框标注图，或写明「{field}：<原因>」",
        # 产品精简决策问题清单
        "err_product_md_missing": "存在 {html_name}，但缺少对应的 Markdown 文件：{md_name}",
        "err_product_empty": "{name} 没有任何 P 条目（或正文写明「{text}」）",
        "err_product_duplicate": "{name}:{lineno} 产品问题编号重复：{id}",
        "err_product_numbering": "{name} 产品问题编号须从 P1 起连续递增：{ids}",
        "err_product_no_severity": "{name}:{lineno} 条目 {id} 缺少严重度标记（{allowed}）",
        "err_product_no_image": "{name}:{lineno} 条目 {id} 没有证据截图：补相对路径图片，或写明「{field}：<原因>」",
        "err_product_banned_label": "{name}:{lineno} 产品清单不得包含内部追溯/图注字段「{match}」：{line}",
        "err_product_leaked_id": "{name}:{lineno} 产品清单不得泄露内部编号「{match}」：{line}",
        "err_product_html_ids_mismatch": "{html_name} 的条目编号（{html_ids}）与 Markdown（{md_ids}）不一致",
        "err_product_html_title_mismatch": "{html_name} 条目 {id} 标题不一致；Markdown 期望包含「{title}」",
        "err_product_html_severity_mismatch": "{html_name} 条目 {id} 严重度不一致；Markdown 期望包含「{severity}」",
        "err_product_html_images_mismatch": "{html_name} 条目 {id} 图片（{html_imgs}）与 Markdown（{md_imgs}）不一致",
        "err_product_html_banned_label": "{html_name} 可见正文包含禁用追溯/图注字段「{match}」",
        "err_product_html_leaked_id": "{html_name} 可见正文泄露内部编号「{match}」",
    },
}


def t(loc, key, **kwargs):
    """取当前语言的文案模板并填充占位符。"""
    return getattr(loc, key).format(**kwargs)


def sort_ids(ids):
    """按编号中的数字排序，F2 排在 F10 前。"""
    return sorted(ids, key=lambda item: int(item[1:]))


def load_locale(lang):
    """把某语言的文案表展开为运行时对象，正则预编译；缺失的检查项对应 None。"""
    data = LOCALES[lang]
    loc = SimpleNamespace(lang=lang, **data)
    for key in PATTERN_KEYS:
        pattern = data.get(key + "_pattern")
        setattr(loc, key + "_re", re.compile(pattern, data.get("pattern_flags", 0)) if pattern else None)
    return loc


def split_cells(line):
    """把 Markdown 表格行拆成单元格列表，去掉首尾竖线。"""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_tables(text):
    """解析 Markdown 表格，返回 [(表头原文, 表头单元格, [(行号, 单元格)])]，分隔行跳过。"""
    tables, header, cells, rows = [], "", [], []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line.startswith("|"):
            if header:
                tables.append((header, cells, rows))
                header, cells, rows = "", [], []
            continue
        row = split_cells(line)
        if not header:
            header, cells = line, row
        elif not rows and all(SEPARATOR_CELL.fullmatch(cell) for cell in row):
            continue
        else:
            rows.append((lineno, row))
    if header:
        tables.append((header, cells, rows))
    return tables


def find_tables(text, pattern):
    """取出表头匹配指定正则的表格。"""
    return [table for table in parse_tables(text) if pattern.search(table[0])]


def check_row_width(name, lineno, header, row, loc, errors):
    """列数与表头一致时返回 True，否则记录错误。"""
    if len(row) == len(header):
        return True
    errors.append(t(loc, "err_row_columns", name=name, lineno=lineno, expected=len(header), actual=len(row)))
    return False


def check_baseline(text, loc, errors):
    """校验需求基线：需求点清单合法，三张规则表齐全或声明不涉及。

    返回 (需求点 → 关联问题编号列表, [(行号, 被引用的问题编号)])；需求点清单缺失时返回 (None, [])。
    """
    name = loc.baseline_filename
    tables = find_tables(text, loc.points_header_re)
    if len(tables) != 1:
        errors.append(t(loc, "err_points_table", name=name))
        return None, []

    points, refs = {}, []
    _, header, rows = tables[0]
    pass_result, issue_result = loc.result_values
    for lineno, row in rows:
        if not check_row_width(name, lineno, header, row, loc, errors):
            continue
        point_id, result, issue_cell = row[POINT_ID], row[RESULT], row[POINT_ISSUES]
        if not loc.point_id_re.fullmatch(point_id):
            errors.append(t(loc, "err_point_id", name=name, lineno=lineno, value=point_id))
            continue
        if point_id in points:
            errors.append(t(loc, "err_point_duplicate", name=name, lineno=lineno, id=point_id))
            continue
        for index in POINT_REQUIRED:
            if not row[index]:
                errors.append(t(loc, "err_cell_empty", name=name, lineno=lineno, column=header[index]))
        if result not in loc.result_values:
            errors.append(t(loc, "err_value", name=name, lineno=lineno, column=header[RESULT],
                            allowed=loc.list_separator.join(loc.result_values), value=result))
        issue_ids = loc.issue_id_re.findall(issue_cell)
        if result == issue_result and not issue_ids:
            errors.append(t(loc, "err_point_missing_issues", name=name, lineno=lineno, id=point_id,
                            result=result, column=header[POINT_ISSUES]))
        if result == pass_result and issue_cell not in ("", loc.no_issue_mark):
            errors.append(t(loc, "err_point_pass_with_issues", name=name, lineno=lineno, id=point_id,
                            result=result, column=header[POINT_ISSUES], mark=loc.no_issue_mark))
        points[point_id] = issue_ids
        refs.extend((lineno, issue_id) for issue_id in issue_ids)

    if not rows:
        errors.append(t(loc, "err_points_empty", name=name))
    numbers = sorted(int(point_id[1:]) for point_id in points)
    if numbers != list(range(1, len(points) + 1)):
        errors.append(t(loc, "err_point_numbering", name=name,
                            ids=loc.list_separator.join(sort_ids(points))))

    rule_tables = ((loc.fields_header_re, loc.label_fields), (loc.states_header_re, loc.label_states),
                   (loc.rules_header_re, loc.label_rules))
    for pattern, label in rule_tables:
        matched = find_tables(text, pattern)
        if not matched:
            if loc.not_applicable_text not in text:
                errors.append(t(loc, "err_rule_table_missing", name=name, table=label, text=loc.not_applicable_text))
            continue
        for _, rule_header, rule_rows in matched:
            for lineno, row in rule_rows:
                if not check_row_width(name, lineno, rule_header, row, loc, errors):
                    continue
                referenced = loc.point_id_re.findall(row[0])
                if not referenced:
                    errors.append(t(loc, "err_cell_empty", name=name, lineno=lineno, column=rule_header[0]))
                for ref in referenced:
                    if ref not in points:
                        errors.append(t(loc, "err_point_reference", name=name, lineno=lineno,
                                        column=rule_header[0], ref=ref))
    return points, refs


def parse_issue_cards(text):
    """解析按章节书写的卡片式问题条目（## R1 标题 + **字段**：内容 + 证据图）。"""
    cards, cur, last_label = [], None, None
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        m = re.match(r"^#{2,6}\s+(R\d+)\b", line)
        if m:
            if cur:
                cards.append(cur)
            cur = {"id": m.group(1), "lineno": lineno, "fields": {}, "images": []}
            last_label = None
            continue
        if cur is None:
            continue
        if re.match(r"^#{1,2}\s+", line):
            cards.append(cur)
            cur, last_label = None, None
            continue
        image = IMAGE_LINE.match(line)
        if image:
            cur["images"].append(image.group(1))
            continue
        lm = re.match(r"^\*\*(.+?)\*\*\s*[：:]\s*(.*)$", line)
        if lm:
            label = lm.group(1).strip()
            cur["fields"][label] = lm.group(2).strip()
            last_label = label
        elif line and last_label and not line.startswith(("---", "|", "!", ">")):
            cur["fields"][last_label] += " " + line
    if cur:
        cards.append(cur)
    return cards


def check_issues(text, loc, errors, points, refs, sources):
    """校验问题清单：取值合法、证据齐全、编号连续，并与需求点双向对应；points 为 None 时跳过关联校验。

    sources 为各问题清单文件的 (文件名, 在拼接文本中的起始行)，用于把报错定位回真实文件与行号。
    """
    name = loc.issues_filename

    def locate(lineno):
        filename, start = max((item for item in sources if item[1] <= lineno), key=lambda item: item[1],
                             default=(name, 1))
        return filename, lineno - start + 1

    if loc.issues_no_items_text in text:
        if refs:
            errors.append(t(loc, "err_declared_but_referenced", name=name, text=loc.issues_no_items_text,
                            refs=loc.list_separator.join(sort_ids({ref for _, ref in refs}))))
        return

    tables = find_tables(text, loc.issues_header_re)
    cards = [] if tables else parse_issue_cards(text)
    if not tables and not cards:
        errors.append(t(loc, "err_issues_table", name=name, text=loc.issues_no_items_text))
        return

    records = []
    total_rows = 0
    if tables:
        for _, header, rows in tables:
            total_rows += len(rows)
            for lineno, row in rows:
                if not check_row_width(name, lineno, header, row, loc, errors):
                    continue
                records.append((lineno, row[ISSUE_ID], row[SEVERITY], row[KIND], row[ISSUE_POINTS],
                                row[4], row[5], row[6], row[IMPACT], row[SUGGESTION], row[REPLY], header, [], ""))
    else:
        label, card_header = loc.card, loc.card["header"]
        for card in cards:
            total_rows += 1
            fields = card["fields"]
            meta = fields.get(label["severity"], "")
            severity = re.split(r"[｜|]", meta)[0].strip()
            kind_match = re.search(re.escape(label["kind"]) + r"\*\*\s*[：:]\s*([^｜|]+)", meta)
            kind = kind_match.group(1).strip() if kind_match else ""
            point_ids = loc.point_id_re.findall(meta)
            evidence = fields.get(label["state"], fields.get(label["source_text"], ""))
            records.append((card["lineno"], card["id"], severity, kind,
                            loc.list_separator.join(point_ids), fields.get(label["location"], ""), evidence,
                            fields.get(label["issue"], ""), fields.get(label["impact"], ""),
                            fields.get(label["suggestion"], ""), fields.get(label["reply"], ""),
                            card_header, card["images"], fields.get(loc.no_image_field, "")))

    issues = {}
    defect_severities = loc.list_separator.join(loc.severity_values[:-1])
    for (lineno, issue_id, severity, kind, point_cell, location, evidence, problem,
         impact, suggestion, reply, header, images, no_image) in records:
        where, line = locate(lineno)
        if not loc.issue_id_re.fullmatch(issue_id):
            errors.append(t(loc, "err_issue_id", name=where, lineno=line, value=issue_id))
            continue
        if issue_id in issues:
            errors.append(t(loc, "err_issue_duplicate", name=where, lineno=line, id=issue_id))
            continue
        if severity not in loc.severity_values:
            errors.append(t(loc, "err_value", name=where, lineno=line, column=header[SEVERITY],
                            allowed=loc.list_separator.join(loc.severity_values), value=severity))
        if kind not in loc.type_values:
            errors.append(t(loc, "err_value", name=where, lineno=line, column=header[KIND],
                            allowed=loc.list_separator.join(loc.type_values), value=kind))
        point_ids = loc.point_id_re.findall(point_cell)
        if not point_ids:
            errors.append(t(loc, "err_cell_empty", name=where, lineno=line, column=header[ISSUE_POINTS]))
        elif points is not None:
            for ref in point_ids:
                if ref not in points:
                    errors.append(t(loc, "err_point_reference", name=where, lineno=line,
                                    column=header[ISSUE_POINTS], ref=ref))
        for column_name, value in ((header[4], location), (header[5], evidence), (header[6], problem)):
            if not value:
                errors.append(t(loc, "err_cell_empty", name=where, lineno=line, column=column_name))
        # 建议类问题：级别固定为建议且必填建议；缺陷类问题：级别不得为建议且必填影响。
        if kind == loc.type_values[-1]:
            if severity != loc.severity_values[-1]:
                errors.append(t(loc, "err_severity_type_mismatch", name=where, lineno=line, kind=kind,
                                allowed=loc.severity_values[-1], value=severity))
            if not suggestion:
                errors.append(t(loc, "err_cell_empty", name=where, lineno=line, column=header[SUGGESTION]))
        else:
            if severity == loc.severity_values[-1]:
                errors.append(t(loc, "err_severity_type_mismatch", name=where, lineno=line, kind=kind,
                                allowed=defect_severities, value=severity))
            if not impact:
                errors.append(t(loc, "err_cell_empty", name=where, lineno=line, column=header[IMPACT]))
        if not reply:
            errors.append(t(loc, "err_reply_empty", name=where, lineno=line, column=header[REPLY],
                            placeholder=loc.reply_placeholder))
        # 卡片式的缺陷类问题须配证据图（表格格式放不下图，不检查）；确实无图可配时在卡片里写明原因。
        if not tables and kind != loc.type_values[-1] and not images and not no_image:
            errors.append(t(loc, "err_card_no_image", name=where, lineno=line, id=issue_id,
                            field=loc.no_image_field))
        issues[issue_id] = set(point_ids)

    if not total_rows:
        errors.append(t(loc, "err_issues_empty", name=name))
    numbers = sorted(int(issue_id[1:]) for issue_id in issues)
    if numbers != list(range(1, len(issues) + 1)):
        errors.append(t(loc, "err_issue_numbering", name=name,
                        ids=loc.list_separator.join(sort_ids(issues))))

    baseline = loc.baseline_filename
    for lineno, ref in refs:
        if ref not in issues:
            errors.append(t(loc, "err_issue_reference_missing", name=baseline, lineno=lineno,
                            column=loc.issues_column, ref=ref))
    if points is None:
        return issues
    for issue_id, point_ids in issues.items():
        back = {point_id for point_id, issue_ids in points.items() if issue_id in issue_ids}
        if not back:
            errors.append(t(loc, "err_issue_unreferenced", name=baseline, id=issue_id, column=loc.issues_column))
        elif back != point_ids:
            errors.append(t(loc, "err_issue_point_mismatch", name=name, id=issue_id,
                            forward=loc.list_separator.join(sort_ids(point_ids)),
                            back=loc.list_separator.join(sort_ids(back))))
    return issues

def check_images(path, text, loc, errors):
    """校验问题清单里的证据图：相对路径、文件存在、图片下一行紧跟图注。"""
    lines = text.splitlines()
    for lineno, raw in enumerate(lines, start=1):
        image = IMAGE_LINE.match(raw.strip())
        if not image:
            continue
        target = image.group(1)
        if NON_RELATIVE.match(target):
            errors.append(t(loc, "err_image_not_relative", name=path.name, lineno=lineno, path=target))
        elif not (path.parent / target).is_file():
            errors.append(t(loc, "err_image_missing", name=path.name, lineno=lineno, path=target))
        following = next((later.strip() for later in lines[lineno:] if later.strip()), "")
        if not following.startswith(">"):
            errors.append(t(loc, "err_image_caption", name=path.name, lineno=lineno))


def scan_cjk_punctuation(text, name, loc, errors):
    """英文交付物出现中文标点即报错。"""
    if loc.cjk_punctuation_re is None:
        return
    for lineno, line in enumerate(text.splitlines(), start=1):
        match = loc.cjk_punctuation_re.search(line)
        if match:
            errors.append(t(loc, "err_cjk_punctuation", name=name, lineno=lineno,
                            match=match.group(0), line=line.strip()))


def read_deliverable(path, loc, errors):
    """读取一份交付文件，缺失或不可读时记录错误并返回 None。"""
    if not path.is_file():
        errors.append(t(loc, "err_file_missing", name=path.name))
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(t(loc, "err_file_unreadable", name=path.name, exc=exc))
        return None


def strip_md_links(line):
    """去掉 Markdown 链接/图片目标路径和 HTML 标签，避免图片文件名里的 R1 误报为泄露编号。"""
    return HTML_TAG.sub("", MD_LINK_TARGET.sub(r"\1", line))


def normalize_match_text(text):
    """归一化中英文空白与大小写，用于 MD 与 HTML 标题/内容比对。"""
    collapsed = re.sub(r"\s+", " ", text).strip().lower()
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", collapsed)


def clean_product_title(raw_title, loc):
    """从产品清单条目标题中剥离严重度标记、圆点 emoji 与分隔符。"""
    title = re.sub(r"^[｜|：:—–\-\s]+", "", raw_title.strip())
    sev_alt = "|".join(re.escape(s) for s in loc.product_severity_values)
    prefix_re = re.compile(
        rf"^(?:[🔴🟠🟡🟢]\s*)+(?:[\[(（]\s*)?(?:{sev_alt})(?:\s*[\])）])?(?:\s*[｜|：:—–\-])?|"
        rf"^[\[(（]\s*(?:{sev_alt})\s*[\])）](?:\s*[｜|：:—–\-])?|"
        rf"^(?:{sev_alt})\s*[｜|：:—–\-]"
    )
    match = prefix_re.match(title)
    if match:
        title = title[match.end():]
    title = re.sub(r"^[🔴🟠🟡🟢｜|：:—–\-\s]+", "", title)
    return re.sub(r"[｜|：:—–\-\s]+$", "", title).strip()


def find_product_severity(raw_head, body_lines, loc):
    """优先从标题提取严重度标记；缺失时回退检查条目正文的显式标记。"""
    sev_alt = "|".join(re.escape(s) for s in loc.product_severity_values)
    sev_re = re.compile(rf"(?<![A-Za-z])({sev_alt})(?![A-Za-z])")
    # 标题中若带竖线分隔或 emoji/括号，优先在首个非空前缀段中匹配。
    head_parts = [part.strip() for part in re.split(r"[｜|]", raw_head) if part.strip()]
    if head_parts:
        prefix = head_parts[0]
        if len(head_parts) > 1 or re.search(r"[🔴🟠🟡🟢\[（(]", prefix):
            match = sev_re.search(prefix)
            if match:
                return match.group(1)
    for line in body_lines:
        if re.search(r"[🔴🟠🟡🟢]|^\*\*(?:Priority|Severity|优先级|级别)\*\*", line):
            match = sev_re.search(line)
            if match:
                return match.group(1)
    return ""


def parse_product_md(text, loc):
    """解析产品精简决策问题清单 Markdown（### P01｜🔴 阻塞｜标题 + 卡点 + 确认点 + 图片）。"""
    items, cur, all_images = [], None, []
    no_img_re = re.compile(rf"^\*\*\s*{re.escape(loc.no_image_field)}\s*\*\*\s*[：:]\s*(.*)$")

    def finish(item):
        if item is not None:
            item["severity"] = find_product_severity(item["raw_head"], item["body_lines"], loc)
            items.append(item)

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        for match in IMAGE_INLINE.finditer(line):
            all_images.append((lineno, match.group(2)))
        for match in HTML_IMG_TAG.finditer(line):
            all_images.append((lineno, match.group(1)))

        head = PRODUCT_ITEM_HEADING.match(line)
        if head:
            finish(cur)
            cur = {
                "id": head.group(1),
                "lineno": lineno,
                "raw_head": head.group(2),
                "title": clean_product_title(head.group(2), loc),
                "body_lines": [],
                "images": [],
                "no_image": "",
            }
            continue
        if cur is None:
            continue
        if re.match(r"^#{1,2}\s+", line):
            finish(cur)
            cur = None
            continue
        cur["body_lines"].append(line)
        for match in IMAGE_INLINE.finditer(line):
            cur["images"].append((lineno, match.group(2)))
        for match in HTML_IMG_TAG.finditer(line):
            cur["images"].append((lineno, match.group(1)))
        no_img = no_img_re.match(line)
        if no_img:
            cur["no_image"] = no_img.group(1).strip()

    finish(cur)
    return items, all_images


class _ProductHTMLParser(HTMLParser):
    """提取 HTML 中的可见文本、标题层级、容器标记与 <img> src（忽略 script/style/head/nav）。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.events = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in HTML_SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag == "img":
            src = attr_map.get("src", "").strip()
            if src:
                self.events.append(("img", src))
        elif tag in HTML_HEADING_TAGS:
            self.events.append(("heading_start", tag))
        elif tag in HTML_CONTAINER_TAGS:
            card_id = attr_map.get("id", "").strip() or attr_map.get("data-id", "").strip()
            self.events.append(("container_start", tag, card_id))
        elif tag in ("li", "a"):
            self.events.append(("inline_ctx_start", tag))

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in HTML_SKIP_TAGS:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag in HTML_HEADING_TAGS:
            self.events.append(("heading_end", tag))
        elif tag in HTML_CONTAINER_TAGS:
            self.events.append(("container_end", tag))
        elif tag in ("li", "a"):
            self.events.append(("inline_ctx_end", tag))

    def handle_data(self, data):
        if self.skip_depth:
            return
        text = data.strip()
        if text:
            self.events.append(("text", text))


def parse_product_html(html_text, loc):
    """解析配套 HTML 产品清单，返回 (items, full_visible_text, all_img_srcs)。"""
    parser = _ProductHTMLParser()
    parser.feed(html_text)
    parser.close()
    events = parser.events

    full_text = " ".join(ev[1] for ev in events if ev[0] == "text")
    all_imgs = [ev[1] for ev in events if ev[0] == "img"]

    # 第一层：按 h2-h6 标题以 P<n> 开头切分条目；遇到非 P 的 h1/h2 结束当前条目。
    items, cur = [], None
    in_heading, heading_tag, heading_parts, heading_imgs = False, "", [], []
    for ev in events:
        kind = ev[0]
        if kind == "heading_start":
            in_heading, heading_tag, heading_parts, heading_imgs = True, ev[1], [], []
        elif kind == "heading_end" and in_heading:
            heading_text = " ".join(heading_parts).strip()
            match = PRODUCT_ID_PREFIX.match(heading_text) if heading_tag != "h1" else None
            if match:
                if cur is not None:
                    items.append(cur)
                cur = {"id": match.group(1), "text_parts": [heading_text], "images": list(heading_imgs)}
            elif heading_tag in ("h1", "h2"):
                if cur is not None:
                    items.append(cur)
                    cur = None
            elif cur is not None:
                if heading_text:
                    cur["text_parts"].append(heading_text)
                cur["images"].extend(heading_imgs)
            in_heading, heading_tag, heading_parts, heading_imgs = False, "", [], []
        elif kind == "text":
            if in_heading:
                heading_parts.append(ev[1])
            elif cur is not None:
                cur["text_parts"].append(ev[1])
        elif kind == "img":
            if in_heading:
                heading_imgs.append(ev[1])
            elif cur is not None:
                cur["images"].append(ev[1])
    if cur is not None:
        items.append(cur)

    # 第二层回退（仅在第一层为 0 条时启用）：卡片容器 id/data-id=P<n> 或独立文本 P<n>。
    if not items:
        container_stack = []
        active_card = None
        stop_for_uncertain = False
        in_heading, heading_parts = False, []
        for ev in events:
            kind = ev[0]
            if kind == "heading_start":
                in_heading, heading_parts = True, []
            elif kind == "heading_end" and in_heading:
                heading_text = " ".join(heading_parts).strip()
                if loc.uncertain_heading_re.search(heading_text):
                    stop_for_uncertain = True
                    active_card = None
                in_heading, heading_parts = False, []
            elif kind == "container_start":
                tag, card_id = ev[1], ev[2]
                is_card = not stop_for_uncertain and bool(PRODUCT_ID_EXACT.fullmatch(card_id))
                container_stack.append((tag, is_card))
                if is_card:
                    active_card = {"id": card_id, "text_parts": [], "images": []}
                    items.append(active_card)
            elif kind == "container_end":
                if container_stack:
                    _, was_card = container_stack.pop()
                    if was_card:
                        active_card = None
            elif kind == "text":
                if in_heading:
                    heading_parts.append(ev[1])
                if active_card is not None:
                    active_card["text_parts"].append(ev[1])
            elif kind == "img" and active_card is not None:
                active_card["images"].append(ev[1])

    if not items:
        inline_depth = 0
        in_heading, heading_parts = False, []
        cur = None
        for ev in events:
            kind = ev[0]
            if kind == "inline_ctx_start":
                inline_depth += 1
            elif kind == "inline_ctx_end" and inline_depth:
                inline_depth -= 1
            elif kind == "heading_start":
                in_heading, heading_parts = True, []
            elif kind == "heading_end" and in_heading:
                heading_text = " ".join(heading_parts).strip()
                if loc.uncertain_heading_re.search(heading_text):
                    if cur is not None:
                        items.append(cur)
                        cur = None
                    break
                in_heading, heading_parts = False, []
            elif kind == "text":
                if in_heading:
                    heading_parts.append(ev[1])
                if inline_depth == 0 and PRODUCT_ID_EXACT.fullmatch(ev[1]):
                    if cur is not None:
                        items.append(cur)
                    cur = {"id": ev[1], "text_parts": [ev[1]], "images": []}
                elif cur is not None:
                    cur["text_parts"].append(ev[1])
            elif kind == "img" and cur is not None:
                cur["images"].append(ev[1])
        if cur is not None:
            items.append(cur)

    normalized = [
        {"id": item["id"], "text": " ".join(item["text_parts"]), "images": item["images"]}
        for item in items
    ]
    return normalized, full_text, all_imgs


def check_product_list(out_dir, loc, errors):
    """校验产品精简决策问题清单（及可选的同名 .html）：编号连续、零内部追溯/图注泄露、图片存在、MD/HTML 一致。"""
    md_path = out_dir / loc.product_filename
    html_path = md_path.with_suffix(".html")
    has_md = md_path.is_file()
    has_html = html_path.is_file()
    if not has_md and not has_html:
        return
    if has_html and not has_md:
        errors.append(t(loc, "err_product_md_missing", html_name=html_path.name, md_name=md_path.name))
        return

    md_text = read_deliverable(md_path, loc, errors)
    if md_text is None:
        return

    md_items, all_md_images = parse_product_md(md_text, loc)
    if not md_items and loc.issues_no_items_text not in md_text:
        errors.append(t(loc, "err_product_empty", name=md_path.name, text=loc.issues_no_items_text))

    seen = set()
    allowed_sev = loc.list_separator.join(loc.product_severity_values)
    for item in md_items:
        pid = item["id"]
        if pid in seen:
            errors.append(t(loc, "err_product_duplicate", name=md_path.name, lineno=item["lineno"], id=pid))
            continue
        seen.add(pid)
        if not item["severity"]:
            errors.append(t(loc, "err_product_no_severity", name=md_path.name, lineno=item["lineno"],
                            id=pid, allowed=allowed_sev))
        if not item["images"] and not item["no_image"]:
            errors.append(t(loc, "err_product_no_image", name=md_path.name, lineno=item["lineno"],
                            id=pid, field=loc.no_image_field))

    if seen:
        numbers = sorted(int(pid[1:]) for pid in seen)
        if numbers != list(range(1, len(seen) + 1)):
            errors.append(t(loc, "err_product_numbering", name=md_path.name,
                            ids=loc.list_separator.join(sort_ids(seen))))

    # 产品清单图片：必须为存在且相对 output_dir 的路径，不要求图注。
    for lineno, target in all_md_images:
        if target.startswith("data:"):
            continue
        if NON_RELATIVE.match(target):
            errors.append(t(loc, "err_image_not_relative", name=md_path.name, lineno=lineno, path=target))
        elif not (out_dir / target).is_file():
            errors.append(t(loc, "err_image_missing", name=md_path.name, lineno=lineno, path=target))

    for lineno, raw in enumerate(md_text.splitlines(), start=1):
        banned = loc.product_banned_labels_re.search(raw)
        if banned:
            errors.append(t(loc, "err_product_banned_label", name=md_path.name, lineno=lineno,
                            match=banned.group(0).strip(), line=raw.strip()))
        visible = strip_md_links(raw)
        leaked = loc.product_leaked_id_re.search(visible)
        if leaked:
            errors.append(t(loc, "err_product_leaked_id", name=md_path.name, lineno=lineno,
                            match=leaked.group(0), line=raw.strip()))
    scan_cjk_punctuation(md_text, md_path.name, loc, errors)

    if not has_html:
        return
    html_text = read_deliverable(html_path, loc, errors)
    if html_text is None:
        return

    html_items, full_visible, all_html_imgs = parse_product_html(html_text, loc)
    for src in all_html_imgs:
        if src.startswith("data:"):
            continue
        if NON_RELATIVE.match(src):
            errors.append(t(loc, "err_image_not_relative", name=html_path.name, lineno=1, path=src))
        elif not (out_dir / src).is_file():
            errors.append(t(loc, "err_image_missing", name=html_path.name, lineno=1, path=src))

    md_ids = [item["id"] for item in md_items]
    html_ids = [item["id"] for item in html_items]
    if md_ids != html_ids:
        errors.append(t(loc, "err_product_html_ids_mismatch", html_name=html_path.name,
                        html_ids=loc.list_separator.join(html_ids) or "-",
                        md_ids=loc.list_separator.join(md_ids) or "-"))
    else:
        for md_item, html_item in zip(md_items, html_items):
            norm_html = normalize_match_text(html_item["text"])
            if md_item["title"] and normalize_match_text(md_item["title"]) not in norm_html:
                errors.append(t(loc, "err_product_html_title_mismatch", html_name=html_path.name,
                                id=md_item["id"], title=md_item["title"]))
            if md_item["severity"] and md_item["severity"] not in html_item["text"]:
                errors.append(t(loc, "err_product_html_severity_mismatch", html_name=html_path.name,
                                id=md_item["id"], severity=md_item["severity"]))
            md_imgs = [src for _, src in md_item["images"]]
            html_imgs = html_item["images"]
            if any(src.startswith("data:") for src in html_imgs):
                if len(html_imgs) != len(md_imgs):
                    errors.append(t(loc, "err_product_html_images_mismatch", html_name=html_path.name,
                                    id=md_item["id"], html_imgs=str(len(html_imgs)), md_imgs=str(len(md_imgs))))
            else:
                norm_html_imgs = [posixpath.normpath(src) for src in html_imgs]
                norm_md_imgs = [posixpath.normpath(src) for src in md_imgs]
                if norm_html_imgs != norm_md_imgs:
                    errors.append(t(loc, "err_product_html_images_mismatch", html_name=html_path.name,
                                    id=md_item["id"],
                                    html_imgs=loc.list_separator.join(norm_html_imgs) or "-",
                                    md_imgs=loc.list_separator.join(norm_md_imgs) or "-"))

    banned_html = loc.html_banned_labels_re.search(full_visible)
    if banned_html:
        errors.append(t(loc, "err_product_html_banned_label", html_name=html_path.name,
                        match=banned_html.group(0).strip()))
    leaked_html = loc.product_leaked_id_re.search(full_visible)
    if leaked_html:
        errors.append(t(loc, "err_product_html_leaked_id", html_name=html_path.name,
                        match=leaked_html.group(0)))
    scan_cjk_punctuation(full_visible, html_path.name, loc, errors)


def verify_directory(out_dir, loc):
    errors = []
    if not out_dir.exists() or not out_dir.is_dir():
        return [t(loc, "err_not_dir", out_dir=out_dir)]

    baseline = read_deliverable(out_dir / loc.baseline_filename, loc, errors)
    issues_name = Path(loc.issues_filename)
    split_paths = sorted(
        p for p in out_dir.iterdir()
        if p.is_file()
        and p.suffix == issues_name.suffix
        and issues_name.stem in p.stem
        and p.name != loc.product_filename
    )
    issue_paths = split_paths if split_paths else [out_dir / loc.issues_filename]
    issue_files, sources, start = [], [], 1
    for path in issue_paths:
        text = read_deliverable(path, loc, errors)
        if text is not None:
            issue_files.append((path.name, text))
            sources.append((path.name, start))
            start += len(text.splitlines()) + 2
            check_images(path, text, loc, errors)
    issues = "\n\n".join(text for _, text in issue_files) if issue_files else None

    points, refs = None, []
    if baseline is not None:
        points, refs = check_baseline(baseline, loc, errors)
        scan_cjk_punctuation(baseline, loc.baseline_filename, loc, errors)
    if issues is not None:
        check_issues(issues, loc, errors, points, refs, sources)
        for fname, text in issue_files:
            scan_cjk_punctuation(text, fname, loc, errors)
    check_product_list(out_dir, loc, errors)
    return errors


def language_hint(out_dir, lang):
    """未显式指定 --lang、目录里却只有其他语言的交付物时，提示补上语言参数。"""
    if lang != DEFAULT_LANG:
        return None
    if (out_dir / LOCALES[lang]["baseline_filename"]).is_file():
        return None
    for other in SUPPORTED_LANGS:
        if other != lang and (out_dir / LOCALES[other]["baseline_filename"]).is_file():
            return LANG_HINT.format(file=LOCALES[other]["baseline_filename"], lang=other)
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
