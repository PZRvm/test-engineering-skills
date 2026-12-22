#!/usr/bin/env python3
"""Generate per-flowchart standalone main-path Excel test case workbooks and run quality gates.

Usage:
    python3 build_main_path_xlsx.py input.json -o /path/to/output_dir
    python3 build_main_path_xlsx.py input.json -o /path/to/output_dir --lang zh-CN

Languages:
    `--lang` selects the workbook language (en | zh-CN, default en): sheet names, headers, enum
    values, file name suffix, default labels, quality-gate phrases, and messages. To add a
    language, add a same-keyed entry to LOCALES.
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
}
CAT_FILLS = [PatternFill("solid", fgColor="DCFCE7"), PatternFill("solid", fgColor="FFEDD5")]

THIN = Side(border_style="thin", color="D1D5DB")
BORDER_ALL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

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
            "Test Data", "Expected Result", "Category", "Automation", "Case Source",
        ],
        "cat_values": ["Positive", "Negative"],
        "auto_values": ["API", "Browser", "API + Browser", "Manual"],
        "review_keep": "Keep",
        # ";" is ordinary English punctuation, so only a leftover Chinese "；" is turned into a
        # line break; English cells use "\n" for line breaks.
        "list_separators": ["；"],
        # Quality gate: empty-shell verbs and mechanical data placeholder prefixes
        "empty_shell_pattern": (
            r"\bobserv(?:e|es|ed|ing)\b"
            r"|\bview(?:s|ed|ing)?\s+(?:the\s+)?(?:page\s+|api\s+)?response\b"
            r"|\bview(?:s|ed|ing)?\s+the\s+displayed(?:\s+content)?\b"
            r"|\b(?:check|verif(?:y|ies|ied|ying)|cross-check)(?:s|ed|ing)?\b[^.;\n]{0,40}?\bagainst\b"
            r"|\b(?:check|verif(?:y|ies|ied|ying)|confirm|ensure|validate)(?:s|ed|ing)?\s+(?:that|whether)\b"
        ),
        "data_placeholder_pattern": (
            r"\b(?:enter|input|type|fill(?:\s+in)?|insert|set|adjust(?:ed)?\s+to|select|choose|pick|apply"
            r"|use|using|with)\s+(?:the\s+|your\s+|this\s+)?test\s+data\b"
            r"|(?:(?:as\s+)?per|according\s+to|based\s+on|from)\s+(?:the\s+)?test\s+data\b"
            r"|\btest\s+data\s+(?:column|field|section|table)\b"
        ),
        "pattern_flags": re.IGNORECASE,
        "cjk_punctuation_pattern": r"[，。、；：？！（）「」『』《》【】]",
        # Default labels
        "source_md": "main-path-test-points.md",
        "filename_suffix": "_main-path-test-cases.xlsx",
        "cat_baseline": "Requirements baseline", "item_baseline": "Main path flowchart",
        "baseline_detail": "{title}\nUpstream flowchart document: {source_md} (section {code})",
        "cat_strategy": "Test strategy", "item_strategy": "Pre-release acceptance scope",
        "strategy_detail": "Pre-release main path and gate acceptance: this workbook covers one end-to-end business main path flowchart and can be assigned and executed on its own or traced along the flow",
        "cat_upstream": "Upstream dependency", "item_upstream": "Upstream prerequisite",
        "cat_scope": "Coverage scope", "item_scope": "Must-pass content of this path",
        "cat_defer": "Deferred scope", "item_defer": "Phase 2 refinement after release",
        "defer_detail": "Single-field boundary values/equivalence classes, complex filter combinations, non-blocking UI interaction details",
        "cat_auto": "Automation assessment", "item_auto": "Execution method notes",
        "auto_note": "Fill in based on the feasibility of each case's preconditions and steps",
        "cat_pending": "Open questions", "item_pending": "To align before release",
        "pending_detail": "No blocking open questions",
        "type_closed_loop": "Main path closed loop", "type_gate": "Release gate",
        "none": "None",
        # Command line
        "cli_description": "Build standalone per-flowchart main-path Excel test cases.",
        "cli_input": "Structured JSON describing main paths.",
        "cli_output": "Directory for output .xlsx files.",
        "cli_lang": "Workbook language: sheet names, headers, enum values, file name suffix and checks (default: {default}).",
        # Messages
        "err_residual_separator": "{sheet} R{r}C{c} contains residual '；'",
        "err_cjk_punctuation": "{sheet} R{r}C{c} contains Chinese punctuation '{match}'",
        "err_refs_missing": "{tp}.{col} reference missing case IDs: {ids}",
        "err_orphans": "{tc}.{case_id} not covered by {tp}.{col}: {ids}",
        "err_no_paths": "JSON must contain a non-empty 'paths' array.",
        "done_line": "  - {path} | Test Points={tp_n} | Test Cases={tc_n}",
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
            "测试数据", "预期结果", "分类", "是否自动化", "用例来源",
        ],
        "cat_values": ["正向", "逆向"],
        "auto_values": ["接口", "浏览器", "接口 + 浏览器", "人工"],
        "review_keep": "保留",
        "list_separators": ["；"],
        # 质量门禁：空壳动词与机械数据占位前缀
        "empty_shell_pattern": r"观察|查看(?:页面|接口|返回)?响应|查看展示(?:内容)?|核对",
        "data_placeholder_pattern": r"(?:按|输入|调整至|填入|填写|选择|使用)测试数据(?:中)?(?:设定的|给定的|指定的|规定的)?",
        "pattern_flags": 0,
        "cjk_punctuation_pattern": None,
        # 默认文案
        "source_md": "主路径测试点.md",
        "filename_suffix": "_主路径测试用例.xlsx",
        "cat_baseline": "需求基线", "item_baseline": "所属主路径流程图",
        "baseline_detail": "{title}\n上游流程图文档：{source_md}（第 {code} 节）",
        "cat_strategy": "测试策略", "item_strategy": "上线前验收定位",
        "strategy_detail": "上线前主路径与门禁验收：本工作簿对应单条业务主路径流程图，可独立分派执行或按流程追踪",
        "cat_upstream": "串联依赖", "item_upstream": "上游前置衔接",
        "cat_scope": "覆盖范围", "item_scope": "本路径必保内容",
        "cat_defer": "暂缓范围", "item_defer": "上线后二期细化",
        "defer_detail": "单字段边界值/等价类、复杂筛选组合、非阻断 UI 交互细节",
        "cat_auto": "自动化评估", "item_auto": "执行方式说明",
        "auto_note": "按单条用例前置条件与步骤可行性评估填写",
        "cat_pending": "待确认项", "item_pending": "上线前需对齐",
        "pending_detail": "无阻塞性待确认项",
        "type_closed_loop": "主路径闭环", "type_gate": "上线门禁",
        "none": "无",
        # 命令行
        "cli_description": "Build standalone per-flowchart main-path Excel test cases.",
        "cli_input": "Structured JSON describing main paths.",
        "cli_output": "Directory for output .xlsx files.",
        "cli_lang": "Workbook language: sheet names, headers, enum values, file name suffix and checks (default: {default}).",
        # 提示信息
        "err_residual_separator": "{sheet} R{r}C{c} contains residual '；'",
        "err_cjk_punctuation": "{sheet} R{r}C{c} 包含中文标点 '{match}'",
        "err_refs_missing": "{tp}.{col} references missing {case_id}: {ids}",
        "err_orphans": "{tc}.{case_id} not covered by {tp}.{col}: {ids}",
        "err_no_paths": "JSON must contain a non-empty 'paths' array.",
        "done_line": "  - {path} | 测试点={tp_n} | 测试用例={tc_n}",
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
        setattr(loc, key + "_re", re.compile(pattern, data.get("pattern_flags", 0)) if pattern else None)
    loc.headers = [data["req_headers"], data["tp_headers"], data["tc_headers"]]
    loc.cat_fills = dict(zip(data["cat_values"], CAT_FILLS))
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


def calc_row_height(row_values, col_widths, min_h=24, line_h=16.5):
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


def style_sheet(ws, headers, rows, col_widths, loc=None, center_cols=None, prio_col=None, cat_col=None):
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
        ws.row_dimensions[r_idx].height = calc_row_height(row, col_widths)

    for c_idx, width in enumerate(fit_header_widths(headers, col_widths), start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"


def check_cjk_punctuation(ws, sheet_name, loc, errors):
    """Scan every cell for Chinese punctuation (English workbooks only; a no-op in Chinese)."""
    if not loc.cjk_punctuation_re:
        return
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if cell.value is None:
                continue
            match = loc.cjk_punctuation_re.search(str(cell.value))
            if match:
                errors.append(t(loc, "err_cjk_punctuation", sheet=sheet_name, r=cell.row, c=cell.column,
                                match=match.group(0)))


def verify_workbook(xlsx_path: pathlib.Path, loc=None):
    loc = loc or load_locale(DEFAULT_LANG)
    req_headers, tp_headers, tc_headers = loc.headers
    req_name, tp_name, tc_name = loc.sheet_names
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    errors = []
    if wb.sheetnames != loc.sheet_names:
        errors.append(f"sheetnames mismatch: {wb.sheetnames}")
        wb.close()
        return errors

    ws_tp = wb[tp_name]
    if [ws_tp.cell(1, c).value for c in range(1, len(tp_headers) + 1)] != tp_headers:
        errors.append(f"{tp_name} headers mismatch")

    ws_tc = wb[tc_name]
    if [ws_tc.cell(1, c).value for c in range(1, len(tc_headers) + 1)] != tc_headers:
        errors.append(f"{tc_name} headers mismatch")

    if ws_tp.max_row < 2:
        errors.append(f"{tp_name} sheet has no data rows")

    if ws_tc.max_row < 2:
        errors.append(f"{tc_name} sheet has no data rows")

    tp_case_ids = set()
    for r in range(2, ws_tp.max_row + 1):
        case_ref = ws_tp.cell(r, 10).value
        if case_ref is None or str(case_ref).strip() == "":
            errors.append(f"{tp_name} R{r} {tp_headers[9]} is empty")
        else:
            for cid in re.split(r"[\n,，、\s]+", str(case_ref).strip()):
                if cid:
                    tp_case_ids.add(cid)

    tc_case_ids = set()
    for r in range(2, ws_tc.max_row + 1):
        vals = [ws_tc.cell(r, c).value for c in range(1, len(tc_headers) + 1)]
        for c_i, v in enumerate(vals, start=1):
            if v is None or str(v).strip() == "":
                errors.append(f"{tc_name} R{r}C{c_i} is empty")
            elif any(sep in str(v) for sep in loc.list_separators):
                errors.append(t(loc, "err_residual_separator", sheet=tc_name, r=r, c=c_i))
        tc_id = str(vals[0] or "").strip()
        if tc_id:
            tc_case_ids.add(tc_id)
        if "/" in str(vals[1]):
            errors.append(f"{tc_name} R{r} {tc_headers[1]} contains '/': {vals[1]}")
        if vals[3] not in loc.prio_fills:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[3]} (must be P0/P1): {vals[3]}")
        steps_text = str(vals[5] or "")
        shell_match = loc.empty_shell_re.search(steps_text)
        if shell_match:
            errors.append(
                f"{tc_name} R{r} {tc_headers[5]} contains forbidden empty-shell verb: '{shell_match.group(0)}'"
            )
        placeholder_match = loc.data_placeholder_re.search(steps_text)
        if placeholder_match:
            errors.append(
                f"{tc_name} R{r} {tc_headers[5]} contains forbidden data placeholder prefix: "
                f"'{placeholder_match.group(0)}'"
            )
        if vals[8] not in loc.cat_fills:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[8]}: {vals[8]}")
        if vals[9] not in loc.auto_values:
            errors.append(f"{tc_name} R{r} invalid {tc_headers[9]}: {vals[9]}")

    for ws, name in zip((wb[req_name], ws_tp, ws_tc), loc.sheet_names):
        check_cjk_punctuation(ws, name, loc, errors)

    missing_in_tc = sorted(tp_case_ids - tc_case_ids)
    if missing_in_tc:
        errors.append(t(loc, "err_refs_missing", tp=tp_name, col=tp_headers[9], case_id=tc_headers[0],
                        ids=", ".join(missing_in_tc)))
    orphan_in_tc = sorted(tc_case_ids - tp_case_ids)
    if orphan_in_tc:
        errors.append(t(loc, "err_orphans", tc=tc_name, case_id=tc_headers[0], tp=tp_name, col=tp_headers[9],
                        ids=", ".join(orphan_in_tc)))

    wb.close()
    return errors


def build_all(data: dict, out_dir: pathlib.Path, loc=None):
    loc = loc or load_locale(DEFAULT_LANG)
    out_dir.mkdir(parents=True, exist_ok=True)
    source_md = data.get("source_md", loc.source_md)
    paths = data.get("paths", [])
    if not paths:
        raise ValueError(loc.err_no_paths)

    req_headers, tp_headers, tc_headers = loc.headers
    results = []
    for p in paths:
        code = clean_text(p["code"], loc)
        short_name = clean_text(p["short_name"], loc)
        title = clean_text(p.get("title", f"{code} {short_name}"), loc)
        filename = p.get("filename") or f"{code}_{short_name}{loc.filename_suffix}"

        wb = openpyxl.Workbook()

        # Sheet 1: requirements & review
        ws_req = wb.active
        ws_req.title = loc.sheet_names[REQ]
        req_rows = [
            [loc.cat_baseline, loc.item_baseline,
             loc.baseline_detail.format(title=title, source_md=source_md, code=code)],
            [loc.cat_strategy, loc.item_strategy, loc.strategy_detail],
            [loc.cat_upstream, loc.item_upstream, clean_text(p.get("upstream", loc.none), loc)],
            [loc.cat_scope, loc.item_scope, clean_text(p.get("scope", ""), loc)],
            [loc.cat_defer, loc.item_defer, clean_text(p.get("defer", loc.defer_detail), loc)],
            [loc.cat_auto, loc.item_auto, clean_text(p.get("auto_note", loc.auto_note), loc)],
            [loc.cat_pending, loc.item_pending, clean_text(p.get("pending", loc.pending_detail), loc)],
        ]
        style_sheet(ws_req, req_headers, req_rows, [18, 22, 90], loc=loc, center_cols=[1])

        # Sheet 2: test points
        ws_tp = wb.create_sheet(loc.sheet_names[TP])
        tp_rows = []
        for idx, tp in enumerate(p.get("test_points", []), start=1):
            default_type = loc.type_closed_loop if tp["category"] == loc.cat_values[0] else loc.type_gate
            tp_rows.append([
                idx,
                clean_text(tp["id"], loc),
                clean_text(tp.get("level1", f"{code} {short_name}"), loc),
                clean_text(tp["level2"], loc),
                clean_text(tp["category"], loc),
                clean_text(tp.get("type", default_type), loc),
                clean_text(tp["description"], loc),
                clean_text(tp["prd_ref"], loc),
                clean_text(tp.get("review", loc.review_keep), loc),
                clean_text(tp["case_id"], loc),
            ])
        style_sheet(
            ws_tp,
            tp_headers,
            tp_rows,
            [7, 14, 18, 22, 8, 12, 48, 28, 10, 14],
            loc=loc,
            center_cols=[1, 2, 5, 6, 9, 10],
            cat_col=5,
        )

        # Sheet 3: test cases
        ws_tc = wb.create_sheet(loc.sheet_names[TC])
        tc_rows = []
        for tc in p.get("test_cases", []):
            mod = clean_text(tc.get("module", f"{code}-{short_name}"), loc).split("/")[-1]
            src = clean_text(tc.get("source", f"{source_md} {tc.get('tp_id', '')}"), loc)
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
                src,
            ])
        style_sheet(
            ws_tc,
            tc_headers,
            tc_rows,
            [13, 19, 32, 8, 30, 42, 34, 40, 8, 14, 38],
            loc=loc,
            center_cols=[1, 4, 9, 10],
            prio_col=4,
            cat_col=9,
        )

        out_path = out_dir / filename
        wb.save(out_path)

        errs = verify_workbook(out_path, loc)
        if errs:
            raise RuntimeError(f"Quality gate FAILED for {out_path.name}:\n  - " + "\n  - ".join(errs))

        results.append((out_path, len(tp_rows), len(tc_rows)))
    return results


def parse_args(argv=None):
    """Read --lang first, then build the full help text in that language."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG)
    known, _ = pre.parse_known_args(argv)
    msg = LOCALES[known.lang]

    parser = argparse.ArgumentParser(description=msg["cli_description"])
    parser.add_argument("input_json", type=pathlib.Path, help=msg["cli_input"])
    parser.add_argument("-o", "--output-dir", type=pathlib.Path, required=True, help=msg["cli_output"])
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
    results = build_all(data, args.output_dir, load_locale(args.lang))
    print(f"Quality gate PASSED! Generated {len(results)} standalone workbook(s):")
    for path, tp_n, tc_n in results:
        print(msg["done_line"].format(path=path, tp_n=tp_n, tc_n=tc_n))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
