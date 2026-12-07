#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_xmind.py — 从 JSON 树定义生成 .xmind 文件（向右逻辑图）。

用法：
    python3 build_xmind.py tree.json -o 输出.xmind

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
"""

import argparse
import json
import sys
import uuid
import zipfile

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


def load_tree(path):
    with open(path, "r", encoding="utf-8") as f:
        tree = json.load(f)
    if not isinstance(tree, dict) or not isinstance(tree.get("root"), str) \
            or not tree["root"].strip():
        raise ValueError('输入 JSON 必须包含非空的 "root" 字符串字段（中心主题标题）。')
    children = tree.get("children", [])
    if not isinstance(children, list):
        raise ValueError('"children" 必须是数组。')
    return tree["root"].strip(), children


def build_topic(node, errors, path):
    if not isinstance(node, dict):
        errors.append(f"{path}: 节点必须是对象 {{\"title\": ...}}")
        return None
    title = node.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(f'{path}: 节点缺少非空 "title" 字符串')
        return None
    topic = {"id": uid(), "title": title.strip()}
    children = node.get("children")
    if children is None:
        return topic
    if not isinstance(children, list):
        errors.append(f'{path}: "children" 必须是数组')
        return topic
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"{path}/children[{i}]")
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


def build_sheet(root_title, children, sheet_title):
    errors = []
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"children[{i}]")
        if sub is not None:
            attached.append(sub)
    if errors:
        raise ValueError("输入树定义有误：\n  " + "\n  ".join(errors))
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


def verify(xmind_path, expected_root, expected_count):
    with zipfile.ZipFile(xmind_path) as zf:
        names = zf.namelist()
        for required in ("content.json", "metadata.json", "manifest.json", "cache.json",
                         "content.xml"):
            if required not in names:
                raise ValueError(f"自检失败：zip 内缺少 {required}")
        sheet = json.loads(zf.read("content.json").decode("utf-8"))[0]
    root = sheet["rootTopic"]
    if root.get("structureClass") != "org.xmind.ui.logic.right":
        raise ValueError("自检失败：根节点结构不是向右逻辑图。")
    if root["title"] != expected_root:
        raise ValueError("自检失败：中心主题标题不一致。")
    ids = []
    collect_ids(root, ids)
    if len(ids) != len(set(ids)):
        raise ValueError("自检失败：存在重复节点 ID。")
    actual = count_topics(root)
    if actual != expected_count:
        raise ValueError(f"自检失败：节点数量不符（预期 {expected_count}，实际 {actual}）。")
    return actual


def main():
    parser = argparse.ArgumentParser(description="从 JSON 树定义生成 .xmind（逻辑图向右）")
    parser.add_argument("tree", help="JSON 树定义文件路径")
    parser.add_argument("-o", "--output", help="输出 .xmind 路径（默认与输入同名，扩展名 .xmind）")
    parser.add_argument("--sheet-title", default="画布 1", help="画布名称（默认：画布 1）")
    args = parser.parse_args()

    root_title, children = load_tree(args.tree)
    sheet = build_sheet(root_title, children, args.sheet_title)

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

    verify(output, root_title, expected_count)
    print(f"生成成功：{output}")
    print(f"  中心主题：{root_title}")
    print(f"  节点总数：{expected_count}")
    print("  结构：org.xmind.ui.logic.right（向右逻辑图）")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        sys.exit(1)
