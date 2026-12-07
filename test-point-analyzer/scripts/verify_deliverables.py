#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_deliverables.py — 校验测试点交付目录的确定性约束（零第三方依赖）。

用法：
    python3 scripts/verify_deliverables.py <产物目录>
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

REQUIRED_XMIND_ENTRIES = (
    "content.json",
    "metadata.json",
    "manifest.json",
    "cache.json",
    "content.xml",
)
REFERENCE_PATTERN = re.compile(r"详见[:：\s]*([^\s\n`'\"“”]+?\.md)")
SHELL_PHRASE_PATTERN = re.compile(r"观察|查看页面响应")
PLACEHOLDER_PREFIX_PATTERN = re.compile(
    r"按测试数据设定的|输入测试数据设定的|调整至测试数据设定的|按组合设定的"
)
TODO_HEADER_PATTERN = re.compile(
    r"(?:^|\|\s*)编号\s*\|\s*来源\s*\|\s*待确认问题\s*\|\s*回复(?:\s*\||$)",
    re.MULTILINE,
)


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


def check_xmind_files(out_dir, errors):
    """校验 .xmind 文件可用性、向右逻辑图结构，返回提取的 (xmind_name, topics) 列表。"""
    xmind_files = sorted(
        p for p in out_dir.iterdir() if p.is_file() and p.suffix.lower() == ".xmind"
    )
    if not xmind_files:
        errors.append("缺少可用的 .xmind 文件。")
        return []

    parsed = []
    for xp in xmind_files:
        try:
            with zipfile.ZipFile(xp) as zf:
                names = set(zf.namelist())
                missing = [e for e in REQUIRED_XMIND_ENTRIES if e not in names]
                if missing:
                    errors.append(f"{xp.name}: zip 内缺少 {', '.join(missing)}")
                    continue
                sheets = json.loads(zf.read("content.json").decode("utf-8"))
        except (zipfile.BadZipFile, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"{xp.name}: 无法解析为有效 XMind 文件（{exc}）")
            continue

        if not isinstance(sheets, list) or not sheets or not isinstance(sheets[0], dict):
            errors.append(f"{xp.name}: content.json 缺少有效的画布对象")
            continue

        root = sheets[0].get("rootTopic")
        if not isinstance(root, dict):
            errors.append(f"{xp.name}: 缺少 rootTopic")
            continue

        if root.get("structureClass") != "org.xmind.ui.logic.right":
            errors.append(
                f"{xp.name}: 根节点结构必须为 org.xmind.ui.logic.right（当前：{root.get('structureClass')}）"
            )

        topics = collect_topics(root)
        ids = [tid for tid, _ in topics]
        if any(not tid for tid in ids) or len(ids) != len(set(ids)):
            errors.append(f"{xp.name}: 存在空或重复的节点 ID")

        parsed.append((xp.name, topics))
    return parsed


def check_references(out_dir, parsed_xminds, errors):
    """提取 XMind 中 `详见 <filename>.md` 引用并校验文件在输出目录存在。"""
    for xmind_name, topics in parsed_xminds:
        for _, title in topics:
            for ref in REFERENCE_PATTERN.findall(title):
                ref_path = out_dir / ref
                if not ref_path.is_file():
                    errors.append(
                        f"{xmind_name}: 引用「详见 {ref}」对应的文件在输出目录不存在"
                    )


def check_forbidden_files(out_dir, errors):
    """校验输出目录不存在 *表单分析*.md 与 .xlsx。"""
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out_dir)
        if path.suffix.lower() == ".xlsx":
            errors.append(f"禁止生成 Excel 文件：{rel}")
        if path.suffix.lower() == ".md" and "表单分析" in path.name:
            errors.append(f"禁止生成表单分析 Markdown：{rel}")


def check_todo_summary(out_dir, errors):
    """校验 待确认项.md 存在且符合固定结构或无待确认声明。"""
    todo_path = out_dir / "待确认项.md"
    if not todo_path.is_file():
        errors.append("缺少汇总文件：待确认项.md")
        return

    try:
        text = todo_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"待确认项.md 读取失败（{exc}）")
        return

    if "本次分析无待确认项" in text:
        return

    has_header = bool(TODO_HEADER_PATTERN.search(text))
    has_placeholder = "（待回复）" in text
    if not (has_header and has_placeholder):
        errors.append(
            "待确认项.md 格式不符合要求：须包含表头「编号 | 来源 | 待确认问题 | 回复」及「（待回复）」，或正文写明「本次分析无待确认项」"
        )


def scan_forbidden_phrases(out_dir, parsed_xminds, errors):
    """正则扫描 XMind 与 .md 文本中的空壳词及机械数据占位前缀。"""
    for xmind_name, topics in parsed_xminds:
        for _, title in topics:
            for label, pattern in (
                ("空壳词", SHELL_PHRASE_PATTERN),
                ("机械数据占位前缀", PLACEHOLDER_PREFIX_PATTERN),
            ):
                match = pattern.search(title)
                if match:
                    errors.append(
                        f"{xmind_name} 节点包含禁用{label}「{match.group(0)}」：{title}"
                    )

    for md_path in sorted(out_dir.rglob("*.md")):
        if not md_path.is_file():
            continue
        rel = md_path.relative_to(out_dir)
        try:
            lines = md_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"{rel} 读取失败（{exc}）")
            continue

        for lineno, line in enumerate(lines, start=1):
            for label, pattern in (
                ("空壳词", SHELL_PHRASE_PATTERN),
                ("机械数据占位前缀", PLACEHOLDER_PREFIX_PATTERN),
            ):
                match = pattern.search(line)
                if match:
                    errors.append(
                        f"{rel}:{lineno} 包含禁用{label}「{match.group(0)}」：{line.strip()}"
                    )


def verify_directory(out_dir):
    errors = []
    if not out_dir.exists() or not out_dir.is_dir():
        return [f"产物目录不存在或不是目录：{out_dir}"]

    parsed_xminds = check_xmind_files(out_dir, errors)
    check_references(out_dir, parsed_xminds, errors)
    check_forbidden_files(out_dir, errors)
    check_todo_summary(out_dir, errors)
    scan_forbidden_phrases(out_dir, parsed_xminds, errors)
    return errors


def main():
    parser = argparse.ArgumentParser(
        description="校验 PRD 测试点分析产物目录的完整性与格式规范。"
    )
    parser.add_argument("output_dir", help="产物输出目录路径")
    args = parser.parse_args()

    out_dir = Path(args.output_dir).resolve()
    errors = verify_directory(out_dir)
    if errors:
        print(f"FAILED: {out_dir}")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print(f"PASSED: {out_dir}")


if __name__ == "__main__":
    main()
