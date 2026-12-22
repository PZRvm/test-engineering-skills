#!/usr/bin/env python3
"""Generate standard 3-sheet functional test case Excel workbooks and run quality gates.

Usage:
    python3 scripts/build_test_case_xlsx.py input.json -o output.xlsx
    python3 scripts/build_test_case_xlsx.py input.json -o output.xlsx --lang zh-CN

Languages:
    `--lang` selects the workbook language (en | zh-CN, default en): sheet names, headers, enum
    values, quality-gate phrases, default labels, and messages. To add a language, add a
    same-keyed entry to LOCALES.
"""

import argparse
import json
import math
import pathlib
import re
import sys
from types import SimpleNamespace

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "zh-CN")

FONT_FAMILY = "PingFang SC"
FONT_HEADER = Font(name=FONT_FAMILY, size=11, bold=True, color="FFFFFF")
FONT_BODY = Font(name=FONT_FAMILY, size=10, color="1F2937")
FONT_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color="1F2937")

FILL_HEADER = PatternFill("solid", fgColor="1E3A5F")
PRIO_FILLS = {
    "P0": PatternFill("solid", fgColor="FEE2E2"),
    "P1": PatternFill("solid", fgColor="FEF3C7"),
    "P2": PatternFill("solid", fgColor="DBEAFE"),
    "P3": PatternFill("solid", fgColor="EDE9FE"),
    "P4": PatternFill("solid", fgColor="F3F4F6"),
}
CAT_FILLS = [PatternFill("solid", fgColor="DCFCE7"), PatternFill("solid", fgColor="FFEDD5")]
SMOKE_FILLS = [PatternFill("solid", fgColor="D1FAE5"), PatternFill("solid", fgColor="F3F4F6")]

THIN = Side(border_style="thin", color="D1D5DB")
BORDER_ALL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Spellings that mean "no linked case" in every language.
PLACEHOLDER_CASE_REFS = {"", "-", "—", "N/A"}

# Printed when the language flag is omitted on input that is written in the other language.
LANG_HINT = ("Hint: the input is written in Chinese. Add --lang zh-CN to generate Chinese deliverables. "
             "/ 提示：输入内容为中文，如需生成中文产物，请加 --lang zh-CN。")

LOCALES = {
    "en": {
        # Sheets, headers, and enum values
        "sheet_names": ["Requirements & Review", "Test Points", "Test Cases"],
        "req_headers": ["Category", "Item", "Details"],
        "tp_headers": [
            "No.", "Test Point ID", "L1 Function", "L2 Function", "Category",
            "Test Type", "Test Point Description", "Requirement Reference", "Review Result", "Linked Case IDs",
        ],
        "tc_headers": [
            "Case ID", "Module", "Case Title", "Priority", "Preconditions", "Test Steps",
            "Test Data", "Expected Result", "Category", "Automation", "Smoke Test", "Case Source",
        ],
        "cat_values": ["Positive", "Negative"],
        "auto_values": ["API", "Browser", "API + Browser", "Manual"],
        "smoke_values": ["Yes", "No"],
        "review_values": ["Keep", "Add", "Merge", "Delete"],
        "placeholder_case_refs": ["n/a", "none", "n/a (deleted)"],
        "case_ref_ignore_case": True,
        # Quality gate: ";" is ordinary English punctuation, so only a leftover Chinese "；" is
        # turned into a line break; English cells use "\n" for line breaks.
        "list_separators": ["；"],
        "forbidden_step_phrases": [],
        "empty_shell_pattern": (
            r"\bobserv(?:e|es|ed|ing)\b"
            r"|\bview(?:s|ed|ing)?\s+(?:the\s+)?page\s+response\b"
            r"|\b(?:check|verif(?:y|ies|ied|ying)|confirm|ensure|validate)(?:s|ed|ing)?\s+(?:that|whether)\b"
        ),
        "data_placeholder_pattern": (
            r"\b(?:enter|input|type|fill(?:\s+in)?|insert|set|adjust(?:ed)?\s+to|select|choose|pick|apply"
            r"|use|using|with)\s+(?:the\s+|your\s+|this\s+)?test\s+data\b"
            r"|(?:(?:as\s+)?per|according\s+to|based\s+on|from)\s+(?:the\s+)?test\s+data\b"
            r"|\btest\s+data\s+(?:column|field|section|table)\b"
        ),
        "cjk_punctuation_pattern": r"[，。、；：？！（）「」『』《》【】]",
        # Default labels
        "default_filename": "test-cases.xlsx",
        "cat_baseline": "Requirements baseline", "item_baseline": "Feature and rule baseline",
        "cat_pending": "Open questions", "item_pending": "Blocking items and items to align",
        "cat_tp_review": "Test point review", "item_tp_review": "Added/Merged/Deleted/Kept summary",
        "cat_dedup": "Case dedup", "item_dedup": "Step-coverage dedup #{idx}",
        "cat_auto": "Automation assessment", "item_auto": "Capability limits and manual scope",
        "dedup_removed": "Removed case: ", "dedup_kept": "Covering case: ",
        "dedup_merged": "Merged content: ", "dedup_repointed": "Repointed test points: ",
        "none": "None",
        # Command line
        "cli_description": "Build standard 3-sheet Excel test cases.",
        "cli_input": "Structured JSON input file.",
        "cli_output": "Output .xlsx file path.",
        "cli_lang": "Workbook language: sheet names, headers, enum values and checks (default: {default}).",
        # Messages
        "err_residual_separator": "{sheet} R{r}C{c} contains residual '；'",
        "err_cjk_punctuation": "{sheet} R{r}C{c} contains Chinese punctuation '{match}'",
        "err_tc_forbidden_phrase": "{tc} R{r} ({tc_id}) {steps} contains forbidden phrase '{phrase}'",
        "err_keep_without_case": "{tp} R{r} ({tp_id}) Review Result is 'Keep' but no valid Case ID is linked",
        "err_case_ref_missing": "{tp} R{r} ({tp_id}) {col} does not exist: {ref}",
        "err_tc_orphan": "Test Case {tc_id} is not linked to any valid test point and has no dedup mapping in 'Requirements & Review'",
        "done": "Quality gate PASSED! Generated {out_path} | Test Points={tp_n} | Test Cases={tc_n}",
    },
    "zh-CN": {
        # 工作表、表头与枚举取值
        "sheet_names": ["需求与评审", "测试点", "测试用例"],
        "req_headers": ["类别", "项目", "详细说明"],
        "tp_headers": [
            "序号", "测试点编号", "一级功能", "二级功能", "分类",
            "测试类型", "测试点描述", "需求依据", "评审结论", "关联用例编号",
        ],
        "tc_headers": [
            "用例编号", "模块", "用例标题", "优先级", "前置条件", "测试步骤",
            "测试数据", "预期结果", "分类", "是否自动化", "是否冒烟", "用例来源",
        ],
        "cat_values": ["正向", "逆向"],
        "auto_values": ["接口", "浏览器", "接口 + 浏览器", "人工"],
        "smoke_values": ["是", "否"],
        "review_values": ["保留", "补充", "合并", "删除"],
        "placeholder_case_refs": ["无", "无（已删除）"],
        "case_ref_ignore_case": False,
        # 质量门禁：并列项分隔符与禁用表达
        "list_separators": ["；"],
        "forbidden_step_phrases": [
            "观察", "查看页面响应", "按测试数据设定的", "输入测试数据设定的", "调整至测试数据设定的",
        ],
        "empty_shell_pattern": None,
        "data_placeholder_pattern": None,
        "cjk_punctuation_pattern": None,
        # 默认文案
        "default_filename": "测试用例.xlsx",
        "cat_baseline": "需求基线", "item_baseline": "功能与规则基线",
        "cat_pending": "待确认项", "item_pending": "阻塞或待对齐项",
        "cat_tp_review": "测试点评审", "item_tp_review": "新增/合并/删除/保留汇总",
        "cat_dedup": "用例去重", "item_dedup": "步骤覆盖去重 #{idx}",
        "cat_auto": "自动化评估", "item_auto": "能力限制与人工范围",
        "dedup_removed": "被去除用例：", "dedup_kept": "覆盖用例：",
        "dedup_merged": "并入内容：", "dedup_repointed": "改指测试点：",
        "none": "无",
        # 命令行
        "cli_description": "Build standard 3-sheet Excel test cases.",
        "cli_input": "Structured JSON input file.",
        "cli_output": "Output .xlsx file path.",
        "cli_lang": "Workbook language: sheet names, headers, enum values and checks (default: {default}).",
        # 提示信息
        "err_residual_separator": "{sheet} R{r}C{c} contains residual '；'",
        "err_cjk_punctuation": "{sheet} R{r}C{c} 包含中文标点 '{match}'",
        "err_tc_forbidden_phrase": "{tc} R{r} ({tc_id}) {steps} contains forbidden phrase '{phrase}'",
        "err_keep_without_case": "{tp} R{r} ({tp_id}) 评审结论为'保留'但未关联有效用例编号",
        "err_case_ref_missing": "{tp} R{r} ({tp_id}) {col}不存在: {ref}",
        "err_tc_orphan": "测试用例 {tc_id} 未关联任何有效测试点，且未在'需求与评审'记录去重映射",
        "done": "Quality gate PASSED! Generated {out_path} | 测试点={tp_n} | 测试用例={tc_n}",
    },
}

# Keys ending in `_pattern` are precompiled at load time into a `_re` attribute.
PATTERN_KEYS = ("empty_shell", "data_placeholder", "cjk_punctuation")
REQ, TP, TC = 0, 1, 2


def t(loc, key, **kwargs):
    """Look up a message template in the workbook language and fill its placeholders."""
    return getattr(loc, key).format(**kwargs)


def load_locale(lang):
    """Expand one LOCALES entry into a runtime object: compiled patterns, fill maps, header lists."""
    data = LOCALES[lang]
    loc = SimpleNamespace(lang=lang, **data)
    for key in PATTERN_KEYS:
        pattern = data.get(key + "_pattern")
        setattr(loc, key + "_re", re.compile(pattern, re.IGNORECASE) if pattern else None)
    loc.headers = [data["req_headers"], data["tp_headers"], data["tc_headers"]]
    loc.cat_fills = dict(zip(data["cat_values"], CAT_FILLS))
    loc.smoke_fills = dict(zip(data["smoke_values"], SMOKE_FILLS))
    loc.prio_fills = PRIO_FILLS
    return loc


def clean_text(val, loc=None):
    loc = loc or load_locale(DEFAULT_LANG)
    if val is None:
        return ""
    # Enforce newline separation instead of a leftover Chinese semicolon
    text = str(val)
    for sep in loc.list_separators:
        text = text.replace(sep, "\n")
    return text.strip()


def text_units(text):
    """Estimated width in Latin-character units (CJK characters count as 1.85)."""
    return sum(1.85 if ord(ch) > 127 else 1.0 for ch in text)


def count_lines(part, eff_w):
    """Estimate the wrapped line count: CJK text breaks anywhere, Latin text breaks at word boundaries."""
    if CJK_RE.search(part):
        return max(1, math.ceil(text_units(part) / eff_w))
    lines, cur = 1, 0.0
    for word in part.split(" "):
        need = (1.0 if cur > 0 else 0.0) + text_units(word)
        if cur > 0 and cur + need > eff_w:
            lines, cur, need = lines + 1, 0.0, text_units(word)
        if need > eff_w:  # a single token longer than the line is broken by character
            extra = math.ceil(need / eff_w) - 1
            lines, need = lines + extra, need - extra * eff_w
        cur += need
    return lines


def calc_row_height(row_values, col_widths, min_h=24, line_h=16.5) -> float:
    max_lines = 1
    for val, width in zip(row_values, col_widths):
        if val is None:
            continue
        eff_w = max(width - 3, 6)
        lines = sum(count_lines(part, eff_w) for part in str(val).split("\n"))
        if lines > max_lines:
            max_lines = lines
    return max(min_h, max_lines * line_h + 10)


def fit_header_widths(headers, col_widths):
    """Widen a column when its header is longer than the column, so the header stays on one line."""
    return [max(w, text_units(h) + 1.5) for h, w in zip(headers, col_widths)]


def style_sheet(
    ws,
    headers,
    rows,
    col_widths,
    loc=None,
    center_cols=None,
    prio_col=None,
    cat_col=None,
    smoke_col=None,
):
    loc = loc or load_locale(DEFAULT_LANG)
    center_cols = set(center_cols or [])
    ws.append(headers)
    for c_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c_idx)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = ALIGN_HEADER
        cell.border = BORDER_ALL
    ws.row_dimensions[1].height = 28

    for r_idx, row in enumerate(rows, start=2):
        ws.append(row)
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = FONT_BODY
            cell.border = BORDER_ALL
            cell.alignment = ALIGN_CENTER if c_idx in center_cols else ALIGN_LEFT
            if c_idx == prio_col and val in loc.prio_fills:
                cell.font = FONT_BOLD
                cell.fill = loc.prio_fills[val]
            elif c_idx == cat_col and val in loc.cat_fills:
                cell.fill = loc.cat_fills[val]
            elif c_idx == smoke_col and val in loc.smoke_fills:
                cell.fill = loc.smoke_fills[val]
        ws.row_dimensions[r_idx].height = calc_row_height(row, col_widths)

    for c_idx, width in enumerate(fit_header_widths(headers, col_widths), start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"


def parse_case_refs(raw_val: str, loc=None) -> list[str]:
    """Split the linked case IDs; placeholder spellings ("无", "N/A", ...) are not case IDs."""
    loc = loc or load_locale(DEFAULT_LANG)
    text = str(raw_val or "").strip()
    fold = str.lower if loc.case_ref_ignore_case else (lambda s: s)
    placeholders = PLACEHOLDER_CASE_REFS | set(loc.placeholder_case_refs)
    if text in placeholders or fold(text) in placeholders:
        return []
    tokens = [t.strip() for t in re.split(r"[\n,，、/;\s]+", text) if t.strip()]
    return [t for t in tokens if t not in placeholders and fold(t) not in placeholders]


def check_sheet_cells(ws, sheet_name: str, expected_headers: list[str], loc, errors: list[str]):
    col_count = len(expected_headers)
    actual_headers = [ws.cell(1, c).value for c in range(1, col_count + 1)]
    if actual_headers != expected_headers:
        errors.append(f"{sheet_name} headers mismatch: {actual_headers}")
    if ws.max_row < 2:
        errors.append(f"{sheet_name} sheet has no data rows")
        return
    for r in range(2, ws.max_row + 1):
        for c in range(1, col_count + 1):
            v = ws.cell(r, c).value
            if v is None or str(v).strip() == "":
                errors.append(f"{sheet_name} R{r}C{c} is empty")
                continue
            if any(sep in str(v) for sep in loc.list_separators):
                errors.append(t(loc, "err_residual_separator", sheet=sheet_name, r=r, c=c))
            elif loc.cjk_punctuation_re:
                match = loc.cjk_punctuation_re.search(str(v))
                if match:
                    errors.append(t(loc, "err_cjk_punctuation", sheet=sheet_name, r=r, c=c, match=match.group(0)))


def verify_workbook(xlsx_path: pathlib.Path, loc=None) -> list[str]:
    loc = loc or load_locale(DEFAULT_LANG)
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    errors: list[str] = []

    if wb.sheetnames != loc.sheet_names:
        errors.append(f"sheetnames mismatch: {wb.sheetnames}")
        wb.close()
        return errors

    req_headers, tp_headers, tc_headers = loc.headers
    req_name, tp_name, tc_name = loc.sheet_names

    ws_req = wb[req_name]
    ws_tp = wb[tp_name]
    ws_tc = wb[tc_name]

    check_sheet_cells(ws_req, req_name, req_headers, loc, errors)
    check_sheet_cells(ws_tp, tp_name, tp_headers, loc, errors)
    check_sheet_cells(ws_tc, tc_name, tc_headers, loc, errors)

    # Collect test case IDs and validate test case columns
    tc_ids: set[str] = set()
    for r in range(2, ws_tc.max_row + 1):
        vals = [ws_tc.cell(r, c).value for c in range(1, len(tc_headers) + 1)]
        tc_id = str(vals[0] or "").strip()
        if tc_id in tc_ids:
            errors.append(f"{tc_name} R{r} duplicate {tc_headers[0]}: {tc_id}")
        elif tc_id:
            tc_ids.add(tc_id)

        if "/" in str(vals[1] or ""):
            errors.append(f"{tc_name} R{r} {tc_headers[1]} contains '/': {vals[1]}")
        if vals[3] not in loc.prio_fills:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[3]}: {vals[3]}")
        if vals[8] not in loc.cat_fills:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[8]}: {vals[8]}")
        if vals[9] not in loc.auto_values:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[9]}: {vals[9]}")
        if vals[10] not in loc.smoke_fills:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[10]}: {vals[10]}")

        steps_text = str(vals[5] or "")
        for phrase in loc.forbidden_step_phrases:
            if phrase in steps_text:
                errors.append(t(loc, "err_tc_forbidden_phrase", tc=tc_name, r=r, tc_id=tc_id,
                                steps=tc_headers[5], phrase=phrase))
        for pattern in (loc.empty_shell_re, loc.data_placeholder_re):
            match = pattern.search(steps_text) if pattern else None
            if match:
                errors.append(t(loc, "err_tc_forbidden_phrase", tc=tc_name, r=r, tc_id=tc_id,
                                steps=tc_headers[5], phrase=match.group(0)))

    # Validate test points and cross-references
    tp_ids: set[str] = set()
    referenced_tc_ids: set[str] = set()
    review_keep, review_add, review_merge, _ = loc.review_values
    for r in range(2, ws_tp.max_row + 1):
        vals = [ws_tp.cell(r, c).value for c in range(1, len(tp_headers) + 1)]
        tp_id = str(vals[1] or "").strip()
        if tp_id in tp_ids:
            errors.append(f"{tp_name} R{r} duplicate {tp_headers[1]}: {tp_id}")
        elif tp_id:
            tp_ids.add(tp_id)

        if vals[4] not in loc.cat_fills:
            errors.append(f"{tp_name} R{r} invalid {tp_headers[4]}: {vals[4]}")
        review = str(vals[8] or "").strip()
        if review not in loc.review_values:
            errors.append(f"{tp_name} R{r} invalid {tp_headers[8]}: {review}")

        refs = parse_case_refs(vals[9], loc)
        if review == review_keep:
            if not refs:
                errors.append(t(loc, "err_keep_without_case", tp=tp_name, r=r, tp_id=tp_id))
            for ref in refs:
                if ref not in tc_ids:
                    errors.append(t(loc, "err_case_ref_missing", tp=tp_name, r=r, tp_id=tp_id,
                                    col=tp_headers[9], ref=ref))
                else:
                    referenced_tc_ids.add(ref)
        elif review in {review_add, review_merge}:
            for ref in refs:
                if ref not in tc_ids:
                    errors.append(t(loc, "err_case_ref_missing", tp=tp_name, r=r, tp_id=tp_id,
                                    col=tp_headers[9], ref=ref))
                else:
                    referenced_tc_ids.add(ref)

    req_full_text = "\n".join(
        str(ws_req.cell(r, c).value or "")
        for r in range(2, ws_req.max_row + 1)
        for c in range(1, len(req_headers) + 1)
    )
    for tc_id in sorted(tc_ids):
        if tc_id not in referenced_tc_ids and tc_id not in req_full_text:
            errors.append(t(loc, "err_tc_orphan", tc_id=tc_id))

    wb.close()
    return errors


def build_req_rows(data: dict, loc=None) -> list[list[str]]:
    loc = loc or load_locale(DEFAULT_LANG)
    rows: list[list[str]] = []
    if data.get("review_rows"):
        for item in data["review_rows"]:
            if isinstance(item, dict):
                rows.append([
                    clean_text(item.get("category", ""), loc),
                    clean_text(item.get("item", ""), loc),
                    clean_text(item.get("detail", ""), loc),
                ])
            else:
                rows.append([clean_text(item[0], loc), clean_text(item[1], loc), clean_text(item[2], loc)])

    if data.get("baseline"):
        rows.append([loc.cat_baseline, loc.item_baseline, clean_text(data["baseline"], loc)])
    if data.get("pending_items"):
        rows.append([loc.cat_pending, loc.item_pending, clean_text(data["pending_items"], loc)])
    if data.get("tp_review_summary"):
        rows.append([loc.cat_tp_review, loc.item_tp_review, clean_text(data["tp_review_summary"], loc)])
    for idx, dedup in enumerate(data.get("dedup_records", []), start=1):
        detail = (
            f"{loc.dedup_removed}{clean_text(dedup['removed_case'], loc)}\n"
            f"{loc.dedup_kept}{clean_text(dedup['kept_case'], loc)}\n"
            f"{loc.dedup_merged}{clean_text(dedup['merged_content'], loc)}\n"
            f"{loc.dedup_repointed}{clean_text(dedup.get('repointed_tps', loc.none), loc)}"
        )
        rows.append([loc.cat_dedup, loc.item_dedup.format(idx=idx), detail])
    if data.get("auto_notes"):
        rows.append([loc.cat_auto, loc.item_auto, clean_text(data["auto_notes"], loc)])

    if not rows:
        raise ValueError("JSON must provide 'review_rows' or structured baseline/review fields.")
    return rows


def build_workbook(data: dict, out_path: pathlib.Path, loc=None) -> tuple[pathlib.Path, int, int]:
    loc = loc or load_locale(DEFAULT_LANG)
    if out_path.is_dir():
        out_path = out_path / loc.default_filename
    out_path.parent.mkdir(parents=True, exist_ok=True)

    req_headers, tp_headers, tc_headers = loc.headers

    wb = openpyxl.Workbook()

    # Sheet 1: requirements & review
    ws_req = wb.active
    ws_req.title = loc.sheet_names[REQ]
    req_rows = build_req_rows(data, loc)
    style_sheet(ws_req, req_headers, req_rows, [16, 24, 92], loc=loc, center_cols=[1])

    # Sheet 2: test points
    ws_tp = wb.create_sheet(loc.sheet_names[TP])
    tp_rows = []
    for idx, tp in enumerate(data.get("test_points", []), start=1):
        tp_rows.append([
            idx,
            clean_text(tp["id"], loc),
            clean_text(tp["level1"], loc),
            clean_text(tp["level2"], loc),
            clean_text(tp["category"], loc),
            clean_text(tp["type"], loc),
            clean_text(tp["description"], loc),
            clean_text(tp["prd_ref"], loc),
            clean_text(tp["review"], loc),
            clean_text(tp["case_id"], loc),
        ])
    style_sheet(
        ws_tp,
        tp_headers,
        tp_rows,
        [7, 14, 18, 22, 8, 12, 46, 28, 10, 16],
        loc=loc,
        center_cols=[1, 2, 5, 6, 9, 10],
        cat_col=5,
    )

    # Sheet 3: test cases
    ws_tc = wb.create_sheet(loc.sheet_names[TC])
    tc_rows = []
    for tc in data.get("test_cases", []):
        mod = clean_text(tc["module"], loc).split("/")[-1].strip()
        tc_rows.append([
            clean_text(tc["id"], loc),
            mod,
            clean_text(tc["title"], loc),
            clean_text(tc["priority"], loc),
            clean_text(tc["precondition"], loc),
            clean_text(tc["steps"], loc),
            clean_text(tc["data"], loc),
            clean_text(tc["expected"], loc),
            clean_text(tc["category"], loc),
            clean_text(tc["automation"], loc),
            clean_text(tc["smoke"], loc),
            clean_text(tc["source"], loc),
        ])
    style_sheet(
        ws_tc,
        tc_headers,
        tc_rows,
        [13, 18, 32, 8, 30, 42, 34, 40, 8, 15, 10, 38],
        loc=loc,
        center_cols=[1, 4, 9, 10, 11],
        prio_col=4,
        cat_col=9,
        smoke_col=11,
    )

    wb.save(out_path)

    errs = verify_workbook(out_path, loc)
    if errs:
        raise RuntimeError(f"Quality gate FAILED for {out_path}:\n  - " + "\n  - ".join(errs))

    return out_path, len(tp_rows), len(tc_rows)


def parse_args(argv=None):
    """Read --lang first, then build the full help text in that language."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG)
    known, _ = pre.parse_known_args(argv)
    msg = LOCALES[known.lang]

    parser = argparse.ArgumentParser(description=msg["cli_description"])
    parser.add_argument("input_json", type=pathlib.Path, help=msg["cli_input"])
    parser.add_argument("-o", "--output", type=pathlib.Path, required=True, help=msg["cli_output"])
    parser.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG,
                        help=msg["cli_lang"].format(default=DEFAULT_LANG))
    return parser.parse_args(argv), msg


def string_values(node):
    """Every string value in a JSON document; keys are skipped because they are always ASCII."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [text for value in node.values() for text in string_values(value)]
    if isinstance(node, list):
        return [text for value in node for text in string_values(value)]
    return []


def language_hint(lang, data):
    """Without an explicit --lang, input written mostly in Chinese most likely wants the Chinese workbook."""
    if lang != DEFAULT_LANG:
        return None
    values = "\n".join(string_values(data))
    chinese, latin = len(CJK_RE.findall(values)), len(re.findall(r"[A-Za-z]", values))
    return LANG_HINT if chinese > latin else None


def main():
    args, msg = parse_args()

    data = json.loads(args.input_json.read_text(encoding="utf-8"))
    hint = language_hint(args.lang, data)
    if hint:
        print(hint, file=sys.stderr)
    out_path, tp_n, tc_n = build_workbook(data, args.output, load_locale(args.lang))
    print(msg["done"].format(out_path=out_path, tp_n=tp_n, tc_n=tc_n))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
