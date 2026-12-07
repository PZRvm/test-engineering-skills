#!/usr/bin/env python3
"""Generate per-flowchart standalone main-path Excel test case workbooks and run quality gates.

Usage:
    python3 build_main_path_xlsx.py input.json -o /path/to/output_dir
"""

import argparse
import json
import math
import pathlib
import re
import sys
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FONT_FAMILY = "PingFang SC"
FONT_HEADER = Font(name=FONT_FAMILY, size=11, bold=True, color="FFFFFF")
FONT_BODY = Font(name=FONT_FAMILY, size=10, color="1F2937")
FONT_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color="1F2937")

FILL_HEADER = PatternFill("solid", fgColor="1E3A5F")
FILL_P0 = PatternFill("solid", fgColor="FEE2E2")
FILL_P1 = PatternFill("solid", fgColor="FEF3C7")
FILL_POS = PatternFill("solid", fgColor="DCFCE7")
FILL_NEG = PatternFill("solid", fgColor="FFEDD5")

THIN = Side(border_style="thin", color="D1D5DB")
BORDER_ALL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)

TP_HEADERS = [
    "序号", "测试点编号", "一级功能", "二级功能", "分类",
    "测试类型", "测试点描述", "需求依据", "评审结论", "关联用例编号",
]
TC_HEADERS = [
    "用例编号", "模块", "用例标题", "优先级", "前置条件", "测试步骤",
    "测试数据", "预期结果", "分类", "是否自动化", "用例来源",
]

VALID_AUTO = {"接口", "浏览器", "接口 + 浏览器", "人工"}
VALID_PRIO = {"P0", "P1"}
VALID_CAT = {"正向", "逆向"}

EMPTY_SHELL_STEP_RE = re.compile(r"(?:观察|查看(?:页面|接口|返回)?响应|查看展示(?:内容)?|核对)")
DATA_PLACEHOLDER_RE = re.compile(
    r"(?:按|输入|调整至|填入|填写|选择|使用)测试数据(?:中)?(?:设定的|给定的|指定的|规定的)?"
)


def clean_text(val):
    if val is None:
        return ""
    # Enforce newline separation instead of Chinese semicolon
    return str(val).replace("；", "\n").strip()


def calc_row_height(row_values, col_widths, min_h=24, line_h=16.5):
    max_lines = 1
    for val, width in zip(row_values, col_widths):
        if val is None:
            continue
        text = str(val)
        eff_w = max(width - 3, 6)
        lines = 0
        for part in text.split("\n"):
            char_units = sum(1.85 if ord(ch) > 127 else 1.0 for ch in part)
            lines += max(1, math.ceil(char_units / eff_w))
        if lines > max_lines:
            max_lines = lines
    return max(min_h, max_lines * line_h + 10)


def style_sheet(ws, headers, rows, col_widths, center_cols=None, prio_col=None, cat_col=None):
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
            if c_idx == prio_col:
                cell.font = FONT_BOLD
                if val == "P0":
                    cell.fill = FILL_P0
                elif val == "P1":
                    cell.fill = FILL_P1
            elif c_idx == cat_col:
                if val == "正向":
                    cell.fill = FILL_POS
                elif val == "逆向":
                    cell.fill = FILL_NEG
        ws.row_dimensions[r_idx].height = calc_row_height(row, col_widths)

    for c_idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"


def verify_workbook(xlsx_path: pathlib.Path):
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    errors = []
    if wb.sheetnames != ["需求与评审", "测试点", "测试用例"]:
        errors.append(f"sheetnames mismatch: {wb.sheetnames}")
        wb.close()
        return errors

    ws_tp = wb["测试点"]
    if [ws_tp.cell(1, c).value for c in range(1, 11)] != TP_HEADERS:
        errors.append("测试点 headers mismatch")

    ws_tc = wb["测试用例"]
    if [ws_tc.cell(1, c).value for c in range(1, 12)] != TC_HEADERS:
        errors.append("测试用例 headers mismatch")

    if ws_tp.max_row < 2:
        errors.append("测试点 sheet has no data rows")

    if ws_tc.max_row < 2:
        errors.append("测试用例 sheet has no data rows")

    tp_case_ids = set()
    for r in range(2, ws_tp.max_row + 1):
        case_ref = ws_tp.cell(r, 10).value
        if case_ref is None or str(case_ref).strip() == "":
            errors.append(f"测试点 R{r} 关联用例编号 is empty")
        else:
            for cid in re.split(r"[\n,，、\s]+", str(case_ref).strip()):
                if cid:
                    tp_case_ids.add(cid)

    tc_case_ids = set()
    for r in range(2, ws_tc.max_row + 1):
        vals = [ws_tc.cell(r, c).value for c in range(1, 12)]
        for c_i, v in enumerate(vals, start=1):
            if v is None or str(v).strip() == "":
                errors.append(f"测试用例 R{r}C{c_i} is empty")
            elif "；" in str(v):
                errors.append(f"测试用例 R{r}C{c_i} contains residual '；'")
        tc_id = str(vals[0] or "").strip()
        if tc_id:
            tc_case_ids.add(tc_id)
        if "/" in str(vals[1]):
            errors.append(f"测试用例 R{r} 模块 contains '/': {vals[1]}")
        if vals[3] not in VALID_PRIO:
            errors.append(f"测试用例 R{r} invalid 优先级 (must be P0/P1): {vals[3]}")
        steps_text = str(vals[5] or "")
        shell_match = EMPTY_SHELL_STEP_RE.search(steps_text)
        if shell_match:
            errors.append(
                f"测试用例 R{r} 测试步骤 contains forbidden empty-shell verb: '{shell_match.group(0)}'"
            )
        placeholder_match = DATA_PLACEHOLDER_RE.search(steps_text)
        if placeholder_match:
            errors.append(
                f"测试用例 R{r} 测试步骤 contains forbidden data placeholder prefix: '{placeholder_match.group(0)}'"
            )
        if vals[8] not in VALID_CAT:
            errors.append(f"测试用例 R{r} invalid 分类: {vals[8]}")
        if vals[9] not in VALID_AUTO:
            errors.append(f"测试用例 R{r} invalid 是否自动化: {vals[9]}")

    missing_in_tc = sorted(tp_case_ids - tc_case_ids)
    if missing_in_tc:
        errors.append(
            f"测试点.关联用例编号 references missing 用例编号: {', '.join(missing_in_tc)}"
        )
    orphan_in_tc = sorted(tc_case_ids - tp_case_ids)
    if orphan_in_tc:
        errors.append(
            f"测试用例.用例编号 not covered by 测试点.关联用例编号: {', '.join(orphan_in_tc)}"
        )

    wb.close()
    return errors


def build_all(data: dict, out_dir: pathlib.Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    source_md = data.get("source_md", "主路径测试点.md")
    paths = data.get("paths", [])
    if not paths:
        raise ValueError("JSON must contain a non-empty 'paths' array.")

    results = []
    for p in paths:
        code = clean_text(p["code"])
        short_name = clean_text(p["short_name"])
        title = clean_text(p.get("title", f"{code} {short_name}"))
        filename = p.get("filename") or f"{code}_{short_name}_主路径测试用例.xlsx"

        wb = openpyxl.Workbook()

        # Sheet 1: 需求与评审
        ws_req = wb.active
        ws_req.title = "需求与评审"
        req_rows = [
            ["需求基线", "所属主路径流程图", f"{title}\n上游流程图文档：{source_md}（第 {code} 节）"],
            ["测试策略", "上线前验收定位", "上线前主路径与门禁验收：本工作簿对应单条业务主路径流程图，可独立分派执行或按流程追踪"],
            ["串联依赖", "上游前置衔接", clean_text(p.get("upstream", "无"))],
            ["覆盖范围", "本路径必保内容", clean_text(p.get("scope", ""))],
            ["暂缓范围", "上线后二期细化", clean_text(p.get("defer", "单字段边界值/等价类、复杂筛选组合、非阻断 UI 交互细节"))],
            ["自动化评估", "执行方式说明", clean_text(p.get("auto_note", "按单条用例前置条件与步骤可行性评估填写"))],
            ["待确认项", "上线前需对齐", clean_text(p.get("pending", "无阻塞性待确认项"))],
        ]
        style_sheet(ws_req, ["类别", "项目", "详细说明"], req_rows, [18, 22, 90], center_cols=[1])

        # Sheet 2: 测试点
        ws_tp = wb.create_sheet("测试点")
        tp_rows = []
        for idx, tp in enumerate(p.get("test_points", []), start=1):
            tp_rows.append([
                idx,
                clean_text(tp["id"]),
                clean_text(tp.get("level1", f"{code} {short_name}")),
                clean_text(tp["level2"]),
                clean_text(tp["category"]),
                clean_text(tp.get("type", "主路径闭环" if tp["category"] == "正向" else "上线门禁")),
                clean_text(tp["description"]),
                clean_text(tp["prd_ref"]),
                clean_text(tp.get("review", "保留")),
                clean_text(tp["case_id"]),
            ])
        style_sheet(
            ws_tp,
            TP_HEADERS,
            tp_rows,
            [7, 14, 18, 22, 8, 12, 48, 28, 10, 14],
            center_cols=[1, 2, 5, 6, 9, 10],
            cat_col=5,
        )

        # Sheet 3: 测试用例
        ws_tc = wb.create_sheet("测试用例")
        tc_rows = []
        for tc in p.get("test_cases", []):
            mod = clean_text(tc.get("module", f"{code}-{short_name}")).split("/")[-1]
            src = clean_text(tc.get("source", f"{source_md} {tc.get('tp_id', '')}"))
            tc_rows.append([
                clean_text(tc["id"]),
                mod,
                clean_text(tc["title"]),
                clean_text(tc["priority"]),
                clean_text(tc["precondition"]),
                clean_text(tc["steps"]),
                clean_text(tc["data"]),
                clean_text(tc["expected"]),
                clean_text(tc["category"]),
                clean_text(tc["automation"]),
                src,
            ])
        style_sheet(
            ws_tc,
            TC_HEADERS,
            tc_rows,
            [13, 19, 32, 8, 30, 42, 34, 40, 8, 14, 38],
            center_cols=[1, 4, 9, 10],
            prio_col=4,
            cat_col=9,
        )

        out_path = out_dir / filename
        wb.save(out_path)

        errs = verify_workbook(out_path)
        if errs:
            raise RuntimeError(f"Quality gate FAILED for {out_path.name}:\n  - " + "\n  - ".join(errs))

        results.append((out_path, len(tp_rows), len(tc_rows)))
    return results


def main():
    parser = argparse.ArgumentParser(description="Build standalone per-flowchart main-path Excel test cases.")
    parser.add_argument("input_json", type=pathlib.Path, help="Structured JSON describing main paths.")
    parser.add_argument("-o", "--output-dir", type=pathlib.Path, required=True, help="Directory for output .xlsx files.")
    args = parser.parse_args()

    data = json.loads(args.input_json.read_text(encoding="utf-8"))
    results = build_all(data, args.output_dir)
    print(f"Quality gate PASSED! Generated {len(results)} standalone workbook(s):")
    for path, tp_n, tc_n in results:
        print(f"  - {path} | 测试点={tp_n} | 测试用例={tc_n}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
