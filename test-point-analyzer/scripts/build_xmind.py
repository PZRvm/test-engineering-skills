#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_xmind.py — 从 JSON 树定义生成 .xmind 文件（向右逻辑图）。

用法：
    python3 build_xmind.py tree.json -o output.xmind
    python3 build_xmind.py tree.json -o 输出.xmind --lang zh-CN

输入 JSON 格式：
    {
      "root": "中心主题标题",
      "children": [
        {"title": "分支", "children": [{"title": "叶子"}]}
      ]
    }
节点 title 支持多行（用 \n 分行），用于组合节点的 "- 字段：取值" 格式。

脚本生成向右逻辑图，并将内容、元数据和兼容文件打包为 XMind 文件。
生成后会自检文件结构、中心主题、节点数量和 ID 唯一性。

多语言：
    --lang 选择提示信息与默认画布名的语言（en | zh-CN，默认 en）；节点内容始终取自输入 JSON，
    新增语言时在 LOCALES 中补一份同 key 的文案即可。
"""

import argparse
import json
import sys
import uuid
import zipfile

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "zh-CN")

LOCALES = {
    "en": {
        # Command-line help
        "cli_description": "Build an .xmind file (logic chart, right direction) from a JSON tree definition.",
        "cli_tree": "Path to the JSON tree definition file.",
        "cli_output": "Output .xmind path (default: same name as the input, with the .xmind extension).",
        "cli_sheet_title": "Sheet title (default: {default}).",
        "cli_lang": "Language for messages and the default sheet title (default: {default}).",
        # Input validation
        "err_root_required": 'The input JSON must contain a non-empty "root" string (the central topic title).',
        "err_children_array": '"children" must be an array.',
        "err_node_object": '{path}: each node must be an object such as {{"title": ...}}',
        "err_node_title": '{path}: node is missing a non-empty "title" string',
        "err_node_children": '{path}: "children" must be an array',
        "err_tree_invalid": 'Invalid tree definition:\n  {detail}',
        # Self-check after generation
        "err_zip_entry": "Self-check failed: {entry} is missing from the zip.",
        "err_root_structure": "Self-check failed: the root topic is not a right-logic chart.",
        "err_root_title": "Self-check failed: the central topic title does not match.",
        "err_duplicate_ids": "Self-check failed: duplicate topic IDs.",
        "err_topic_count": "Self-check failed: topic count mismatch (expected {expected}, got {actual}).",
        # Run results
        "done": "Generated: {output}",
        "done_root": "  Central topic: {title}",
        "done_count": "  Topics: {count}",
        "done_structure": "  Structure: org.xmind.ui.logic.right (logic chart, right direction)",
        "error": "Error: {message}",
        # Defaults written into the deliverable
        "default_sheet_title": "Sheet 1",
    },
    "zh-CN": {
        # 命令行帮助
        "cli_description": "从 JSON 树定义生成 .xmind（逻辑图向右）",
        "cli_tree": "JSON 树定义文件路径",
        "cli_output": "输出 .xmind 路径（默认与输入同名，扩展名 .xmind）",
        "cli_sheet_title": "画布名称（默认：{default}）",
        "cli_lang": "提示信息与默认画布名的语言（默认：{default}）",
        # 输入校验
        "err_root_required": '输入 JSON 必须包含非空的 "root" 字符串字段（中心主题标题）。',
        "err_children_array": '"children" 必须是数组。',
        "err_node_object": '{path}: 节点必须是对象 {{"title": ...}}',
        "err_node_title": '{path}: 节点缺少非空 "title" 字符串',
        "err_node_children": '{path}: "children" 必须是数组',
        "err_tree_invalid": '输入树定义有误：\n  {detail}',
        # 生成后自检
        "err_zip_entry": "自检失败：zip 内缺少 {entry}",
        "err_root_structure": "自检失败：根节点结构不是向右逻辑图。",
        "err_root_title": "自检失败：中心主题标题不一致。",
        "err_duplicate_ids": "自检失败：存在重复节点 ID。",
        "err_topic_count": "自检失败：节点数量不符（预期 {expected}，实际 {actual}）。",
        # 运行结果
        "done": "生成成功：{output}",
        "done_root": "  中心主题：{title}",
        "done_count": "  节点总数：{count}",
        "done_structure": "  结构：org.xmind.ui.logic.right（向右逻辑图）",
        "error": "错误：{message}",
        # 写入产物的默认值
        "default_sheet_title": "画布 1",
    },
}

# 旧版 XMind 读取时使用的最小 XML 兼容文件。
CONTENT_XML_STUB = (
    '<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
    '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" '
    'xmlns:fo="http://www.w3.org/1999/XSL/Format" '
    'xmlns:svg="http://www.w3.org/2000/svg" '
    'xmlns:xhtml="http://www.w3.org/1999/xhtml" '
    'xmlns:xlink="http://www.w3.org/1999/xlink" '
    'modified-by="test-point-analyzer" timestamp="0" version="2.0">'
    '<sheet id="compat-stub-sheet" modified-by="test-point-analyzer" timestamp="0">'
    '<title>Sheet 1</title></sheet></xmap-content>'
)


def uid():
    return uuid.uuid4().hex


def t(msg, key, **kwargs):
    """取当前语言的文案模板并填充占位符。"""
    return msg[key].format(**kwargs)


def load_tree(path, msg):
    with open(path, "r", encoding="utf-8") as f:
        tree = json.load(f)
    if not isinstance(tree, dict) or not isinstance(tree.get("root"), str) \
            or not tree["root"].strip():
        raise ValueError(msg["err_root_required"])
    children = tree.get("children", [])
    if not isinstance(children, list):
        raise ValueError(msg["err_children_array"])
    return tree["root"].strip(), children


def build_topic(node, errors, path, msg):
    if not isinstance(node, dict):
        errors.append(t(msg, "err_node_object", path=path))
        return None
    title = node.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(t(msg, "err_node_title", path=path))
        return None
    topic = {"id": uid(), "title": title.strip()}
    children = node.get("children")
    if children is None:
        return topic
    if not isinstance(children, list):
        errors.append(t(msg, "err_node_children", path=path))
        return topic
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"{path}/children[{i}]", msg)
        if sub is not None:
            attached.append(sub)
    if attached:
        topic["children"] = {"attached": attached}
    return topic


def count_topics(topic):
    n = 1
    for child in topic.get("children", {}).get("attached", []):
        n += count_topics(child)
    return n


def collect_ids(topic, ids):
    ids.append(topic["id"])
    for child in topic.get("children", {}).get("attached", []):
        collect_ids(child, ids)


def build_sheet(root_title, children, sheet_title, msg):
    errors = []
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"children[{i}]", msg)
        if sub is not None:
            attached.append(sub)
    if errors:
        raise ValueError(t(msg, "err_tree_invalid", detail="\n  ".join(errors)))
    root_topic = {"id": uid(), "class": "topic", "title": root_title,
                  "structureClass": "org.xmind.ui.logic.right"}
    if attached:
        root_topic["children"] = {"attached": attached}
    return {
        "id": uid(),
        "revisionId": str(uuid.uuid4()),
        "class": "sheet",
        "rootTopic": root_topic,
        "title": sheet_title,
        "topicOverlapping": "overlap",
        "floatingTopicAutoColor": "follow-color-theme",
        "relationshipAutoColor": "follow-target-topic",
        "arrangeableLayerOrder": [root_topic["id"]],
        "zones": [],
        "extensions": [
            {
                "provider": "org.xmind.ui.skeleton.structure.style",
                "content": {"centralTopic": "org.xmind.ui.logic.right"},
            }
        ],
    }


def verify(xmind_path, expected_root, expected_count, msg):
    with zipfile.ZipFile(xmind_path) as zf:
        names = zf.namelist()
        for required in ("content.json", "metadata.json", "manifest.json", "cache.json",
                         "content.xml"):
            if required not in names:
                raise ValueError(t(msg, "err_zip_entry", entry=required))
        sheet = json.loads(zf.read("content.json").decode("utf-8"))[0]
    root = sheet["rootTopic"]
    if root.get("structureClass") != "org.xmind.ui.logic.right":
        raise ValueError(msg["err_root_structure"])
    if root["title"] != expected_root:
        raise ValueError(msg["err_root_title"])
    ids = []
    collect_ids(root, ids)
    if len(ids) != len(set(ids)):
        raise ValueError(msg["err_duplicate_ids"])
    actual = count_topics(root)
    if actual != expected_count:
        raise ValueError(t(msg, "err_topic_count", expected=expected_count, actual=actual))
    return actual


def parse_args(argv=None):
    """先取 --lang，再用对应语言构建完整的参数帮助。"""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG)
    known, _ = pre.parse_known_args(argv)
    msg = LOCALES[known.lang]

    parser = argparse.ArgumentParser(description=msg["cli_description"])
    parser.add_argument("tree", help=msg["cli_tree"])
    parser.add_argument("-o", "--output", help=msg["cli_output"])
    parser.add_argument("--sheet-title", help=t(msg, "cli_sheet_title", default=msg["default_sheet_title"]))
    parser.add_argument("--lang", choices=SUPPORTED_LANGS, default=DEFAULT_LANG,
                        help=t(msg, "cli_lang", default=DEFAULT_LANG))
    args = parser.parse_args(argv)
    return args, msg


def main():
    args, msg = parse_args()
    try:
        build(args, msg)
    except (ValueError, OSError) as exc:
        print(t(msg, "error", message=exc), file=sys.stderr)
        sys.exit(1)


def build(args, msg):
    root_title, children = load_tree(args.tree, msg)
    sheet = build_sheet(root_title, children, args.sheet_title or msg["default_sheet_title"], msg)

    output = args.output
    if not output:
        base = args.tree[:-5] if args.tree.lower().endswith(".json") else args.tree
        output = base + ".xmind"
    if not output.lower().endswith(".xmind"):
        output += ".xmind"

    expected_count = count_topics(sheet["rootTopic"])
    content = json.dumps([sheet], ensure_ascii=False)
    metadata = json.dumps({
        "dataStructureVersion": "3",
        "layoutEngineVersion": "5",
        "creator": {"name": "test-point-analyzer", "version": "1.0.0"},
    }, ensure_ascii=False)
    manifest = json.dumps({"file-entries": {
        "content.json": {}, "metadata.json": {}, "cache.json": {}, "content.xml": {},
    }})

    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.json", content)
        zf.writestr("content.xml", CONTENT_XML_STUB)
        zf.writestr("metadata.json", metadata)
        zf.writestr("manifest.json", manifest)
        zf.writestr("cache.json", "{}")

    verify(output, root_title, expected_count, msg)
    print(t(msg, "done", output=output))
    print(t(msg, "done_root", title=root_title))
    print(t(msg, "done_count", count=expected_count))
    print(msg["done_structure"])


if __name__ == "__main__":
    main()
