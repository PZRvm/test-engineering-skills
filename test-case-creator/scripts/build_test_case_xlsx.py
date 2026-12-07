#!/usr/bin/env python3
"""Generate standard 3-sheet functional test case Excel workbooks and run quality gates.

Usage:
    python3 scripts/build_test_case_xlsx.py input.json -o output.xlsx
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
PRIO_FILLS = {
    "P0": PatternFill("solid", fgColor="FEE2E2"),
    "P1": PatternFill("solid", fgColor="FEF3C7"),
    "P2": PatternFill("solid", fgColor="DBEAFE"),
    "P3": PatternFill("solid", fgColor="EDE9FE"),
    "P4": PatternFill("solid", fgColor="F3F4F6"),
}
CAT_FILLS = {
    "正向": PatternFill("solid", fgColor="DCFCE7"),
    "逆向": PatternFill("solid", fgColor="FFEDD5"),
}
SMOKE_FILLS = {
    "是": PatternFill("solid", fgColor="D1FAE5"),
    "否": PatternFill("solid", fgColor="F3F4F6"),
}

THIN = Side(border_style="thin", color="D1D5DB")
BORDER_ALL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)

REQ_HEADERS = ["类别", "项目", "详细说明"]
TP_HEADERS = [
    "序号", "测试点编号", "一级功能", "二级功能", "分类",
    "测试类型", "测试点描述", "需求依据", "评审结论", "关联用例编号",
]
TC_HEADERS = [
    "用例编号", "模块", "用例标题", "优先级", "前置条件", "测试步骤",
    "测试数据", "预期结果", "分类", "是否自动化", "是否冒烟", "用例来源",
]

VALID_PRIO = {"P0", "P1", "P2", "P3", "P4"}
VALID_CAT = {"正向", "逆向"}
VALID_AUTO = {"接口", "浏览器", "接口 + 浏览器", "人工"}
VALID_SMOKE = {"是", "否"}
VALID_REVIEW = {"保留", "补充", "合并", "删除"}

FORBIDDEN_STEP_PHRASES = (
    "观察",
    "查看页面响应",
    "按测试数据设定的",
    "输入测试数据设定的",
    "调整至测试数据设定的",
)
PLACEHOLDER_CASE_REFS = {"", "无", "-", "—", "N/A", "无（已删除）"}


def clean_text(val) -> str:
    if val is None:
        return ""
    return str(val).replace("；", "\n").strip()


def calc_row_height(row_values, col_widths, min_h=24, line_h=16.5) -> float:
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


def style_sheet(
    ws,
    headers,
    rows,
    col_widths,
    center_cols=None,
    prio_col=None,
    cat_col=None,
    smoke_col=None,
):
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
            if c_idx == prio_col and val in PRIO_FILLS:
                cell.font = FONT_BOLD
                cell.fill = PRIO_FILLS[val]
            elif c_idx == cat_col and val in CAT_FILLS:
                cell.fill = CAT_FILLS[val]
            elif c_idx == smoke_col and val in SMOKE_FILLS:
                cell.fill = SMOKE_FILLS[val]
        ws.row_dimensions[r_idx].height = calc_row_height(row, col_widths)

    for c_idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"


def parse_case_refs(raw_val: str) -> list[str]:
    text = str(raw_val or "").strip()
    if text in PLACEHOLDER_CASE_REFS:
        return []
    tokens = [t.strip() for t in re.split(r"[\n,，、/;\s]+", text) if t.strip()]
    return [t for t in tokens if t not in PLACEHOLDER_CASE_REFS]


def check_sheet_cells(ws, sheet_name: str, expected_headers: list[str], errors: list[str]):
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
            elif "；" in str(v):
                errors.append(f"{sheet_name} R{r}C{c} contains residual '；'")


def verify_workbook(xlsx_path: pathlib.Path) -> list[str]:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    errors: list[str] = []

    if wb.sheetnames != ["需求与评审", "测试点", "测试用例"]:
        errors.append(f"sheetnames mismatch: {wb.sheetnames}")
        wb.close()
        return errors

    ws_req = wb["需求与评审"]
    ws_tp = wb["测试点"]
    ws_tc = wb["测试用例"]

    check_sheet_cells(ws_req, "需求与评审", REQ_HEADERS, errors)
    check_sheet_cells(ws_tp, "测试点", TP_HEADERS, errors)
    check_sheet_cells(ws_tc, "测试用例", TC_HEADERS, errors)

    # Collect test case IDs and validate test case columns
    tc_ids: set[str] = set()
    for r in range(2, ws_tc.max_row + 1):
        vals = [ws_tc.cell(r, c).value for c in range(1, len(TC_HEADERS) + 1)]
        tc_id = str(vals[0] or "").strip()
        if tc_id in tc_ids:
            errors.append(f"测试用例 R{r} duplicate 用例编号: {tc_id}")
        elif tc_id:
            tc_ids.add(tc_id)

        if "/" in str(vals[1] or ""):
            errors.append(f"测试用例 R{r} 模块 contains '/': {vals[1]}")
        if vals[3] not in VALID_PRIO:
            errors.append(f"测试用例 R{r} invalid 优先级: {vals[3]}")
        if vals[8] not in VALID_CAT:
            errors.append(f"测试用例 R{r} invalid 分类: {vals[8]}")
        if vals[9] not in VALID_AUTO:
            errors.append(f"测试用例 R{r} invalid 是否自动化: {vals[9]}")
        if vals[10] not in VALID_SMOKE:
            errors.append(f"测试用例 R{r} invalid 是否冒烟: {vals[10]}")

        steps_text = str(vals[5] or "")
        for phrase in FORBIDDEN_STEP_PHRASES:
            if phrase in steps_text:
                errors.append(f"测试用例 R{r} ({tc_id}) 测试步骤 contains forbidden phrase '{phrase}'")

    # Validate test points and cross-references
    tp_ids: set[str] = set()
    referenced_tc_ids: set[str] = set()
    for r in range(2, ws_tp.max_row + 1):
        vals = [ws_tp.cell(r, c).value for c in range(1, len(TP_HEADERS) + 1)]
        tp_id = str(vals[1] or "").strip()
        if tp_id in tp_ids:
            errors.append(f"测试点 R{r} duplicate 测试点编号: {tp_id}")
        elif tp_id:
            tp_ids.add(tp_id)

        if vals[4] not in VALID_CAT:
            errors.append(f"测试点 R{r} invalid 分类: {vals[4]}")
        review = str(vals[8] or "").strip()
        if review not in VALID_REVIEW:
            errors.append(f"测试点 R{r} invalid 评审结论: {review}")

        refs = parse_case_refs(vals[9])
        if review == "保留":
            if not refs:
                errors.append(f"测试点 R{r} ({tp_id}) 评审结论为'保留'但未关联有效用例编号")
            for ref in refs:
                if ref not in tc_ids:
                    errors.append(f"测试点 R{r} ({tp_id}) 关联用例编号不存在: {ref}")
                else:
                    referenced_tc_ids.add(ref)
        elif review in {"补充", "合并"}:
            for ref in refs:
                if ref not in tc_ids:
                    errors.append(f"测试点 R{r} ({tp_id}) 关联用例编号不存在: {ref}")
                else:
                    referenced_tc_ids.add(ref)

    req_full_text = "\n".join(
        str(ws_req.cell(r, c).value or "")
        for r in range(2, ws_req.max_row + 1)
        for c in range(1, len(REQ_HEADERS) + 1)
    )
    for tc_id in sorted(tc_ids):
        if tc_id not in referenced_tc_ids and tc_id not in req_full_text:
            errors.append(f"测试用例 {tc_id} 未关联任何有效测试点，且未在'需求与评审'记录去重映射")

    wb.close()
    return errors


def build_req_rows(data: dict) -> list[list[str]]:
    rows: list[list[str]] = []
    if data.get("review_rows"):
        for item in data["review_rows"]:
            if isinstance(item, dict):
                rows.append([
                    clean_text(item.get("category", "")),
                    clean_text(item.get("item", "")),
                    clean_text(item.get("detail", "")),
                ])
            else:
                rows.append([clean_text(item[0]), clean_text(item[1]), clean_text(item[2])])

    if data.get("baseline"):
        rows.append(["需求基线", "功能与规则基线", clean_text(data["baseline"])])
    if data.get("pending_items"):
        rows.append(["待确认项", "阻塞或待对齐项", clean_text(data["pending_items"])])
    if data.get("tp_review_summary"):
        rows.append(["测试点评审", "新增/合并/删除/保留汇总", clean_text(data["tp_review_summary"])])
    for idx, dedup in enumerate(data.get("dedup_records", []), start=1):
        detail = (
            f"被去除用例：{clean_text(dedup['removed_case'])}\n"
            f"覆盖用例：{clean_text(dedup['kept_case'])}\n"
            f"并入内容：{clean_text(dedup['merged_content'])}\n"
            f"改指测试点：{clean_text(dedup.get('repointed_tps', '无'))}"
        )
        rows.append(["用例去重", f"步骤覆盖去重 #{idx}", detail])
    if data.get("auto_notes"):
        rows.append(["自动化评估", "能力限制与人工范围", clean_text(data["auto_notes"])])

    if not rows:
        raise ValueError("JSON must provide 'review_rows' or structured baseline/review fields.")
    return rows


def build_workbook(data: dict, out_path: pathlib.Path) -> tuple[pathlib.Path, int, int]:
    if out_path.is_dir():
        out_path = out_path / "测试用例.xlsx"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()

    # Sheet 1: 需求与评审
    ws_req = wb.active
    ws_req.title = "需求与评审"
    req_rows = build_req_rows(data)
    style_sheet(ws_req, REQ_HEADERS, req_rows, [16, 24, 92], center_cols=[1])

    # Sheet 2: 测试点
    ws_tp = wb.create_sheet("测试点")
    tp_rows = []
    for idx, tp in enumerate(data.get("test_points", []), start=1):
        tp_rows.append([
            idx,
            clean_text(tp["id"]),
            clean_text(tp["level1"]),
            clean_text(tp["level2"]),
            clean_text(tp["category"]),
            clean_text(tp["type"]),
            clean_text(tp["description"]),
            clean_text(tp["prd_ref"]),
            clean_text(tp["review"]),
            clean_text(tp["case_id"]),
        ])
    style_sheet(
        ws_tp,
        TP_HEADERS,
        tp_rows,
        [7, 14, 18, 22, 8, 12, 46, 28, 10, 16],
        center_cols=[1, 2, 5, 6, 9, 10],
        cat_col=5,
    )

    # Sheet 3: 测试用例
    ws_tc = wb.create_sheet("测试用例")
    tc_rows = []
    for tc in data.get("test_cases", []):
        mod = clean_text(tc["module"]).split("/")[-1].strip()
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
            clean_text(tc["smoke"]),
            clean_text(tc["source"]),
        ])
    style_sheet(
        ws_tc,
        TC_HEADERS,
        tc_rows,
        [13, 18, 32, 8, 30, 42, 34, 40, 8, 15, 10, 38],
        center_cols=[1, 4, 9, 10, 11],
        prio_col=4,
        cat_col=9,
        smoke_col=11,
    )

    wb.save(out_path)

    errs = verify_workbook(out_path)
    if errs:
        raise RuntimeError(f"Quality gate FAILED for {out_path}:\n  - " + "\n  - ".join(errs))

    return out_path, len(tp_rows), len(tc_rows)


def main():
    parser = argparse.ArgumentParser(description="Build standard 3-sheet Excel test cases.")
    parser.add_argument("input_json", type=pathlib.Path, help="Structured JSON input file.")
    parser.add_argument("-o", "--output", type=pathlib.Path, required=True, help="Output .xlsx file path.")
    args = parser.parse_args()

    data = json.loads(args.input_json.read_text(encoding="utf-8"))
    out_path, tp_n, tc_n = build_workbook(data, args.output)
    print(f"Quality gate PASSED! Generated {out_path} | 测试点={tp_n} | 测试用例={tc_n}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
