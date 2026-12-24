#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_xmind.py — 从 JSON 树定义生成 .xmind 文件（向右逻辑图 + 原生晨曦 Dawn 配色）。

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
节点 title 支持多行（用 \\n 分行），用于组合节点的 "- 字段：取值" 格式。

脚本生成向右逻辑图（org.xmind.ui.logic.right），并按 XMind 原生「晨曦（Dawn）」主题
规格把配色写入 content.json 中 sheet 的 theme 对象及各节点样式：
- 画布（map）：纯白 #ffffff
- 中心主题（centralTopic）：黑底 #000000、白字 #FFFFFF、黑色连线/边框
- 一级分支（mainTopic）：按序号循环取六色（#FF6B6B、#FF9F69、#97D3B6、#88E2D7、#6FD0F9、#E18BEE），深色文字
- 二级及以下后代节点（subTopic 及以下）：继承所属一级分支色的 20% 透明浅底（8 位 hex 原色 + 33 后缀，如 #FF6B6B33），深色文字，连线与边框使用同支色实色
所有色值集中定义在 PALETTE 及相关顶层常量中。

生成后会自检文件结构、中心主题、节点数量、ID 唯一性、向右逻辑图与原生晨曦配色。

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
STRUCTURE_CLASS = "org.xmind.ui.logic.right"
FONT_FAMILY = "NeverMind, PingFang SC, Microsoft YaHei, sans-serif"

# ── 原生晨曦（Dawn）配色 · 唯一定义处 ──────────────────────────────────────────
MAP_FILL = "#ffffff"
CENTRAL_FILL = "#000000"
CENTRAL_TEXT = "#FFFFFF"
CENTRAL_LINE = "#000000"
DARK_TEXT = "#000000"
SUBTOPIC_ALPHA = "33"  # 20% 透明浅底后缀（8 位 hex，如 #FF6B6B33）

# 六个原生分支色：红、橙、绿、青、蓝、紫（一级分支按序号循环取色）
PALETTE = (
    "#FF6B6B",  # 红
    "#FF9F69",  # 橙
    "#97D3B6",  # 绿
    "#88E2D7",  # 青
    "#6FD0F9",  # 蓝
    "#E18BEE",  # 紫
)
MULTI_LINE_COLORS = " ".join(PALETTE)
COLOR_LIST = MULTI_LINE_COLORS
COLOR_THEME_ID = "Dawn"
SKELETON_THEME_ID = "a148ee55687bdfc44af2fa5f16"
TOPIC_SHAPE = "org.xmind.topicShape.roundedRect"
LINE_CLASS = "org.xmind.branchConnection.roundedElbow"


def branch_color(branch_index):
    """按一级分支序号（0-based）循环取六个原生晨曦分支色。"""
    return PALETTE[branch_index % len(PALETTE)]


def subtopic_fill(color):
    """返回同支色 20% 透明浅底（8 位 hex：原色 + 33 后缀）。"""
    return f"{color}{SUBTOPIC_ALPHA}"


def _topic_properties(level, color=None):
    """按层级与分支色生成原生晨曦节点样式属性。

    level 0：中心主题（黑底白字，黑线/黑框）
    level 1：一级分支（支色实底，深色字，支色实线/实框）
    level >= 2：分支后代（支色 +33 透明浅底，深色字，支色实线/实框）
    """
    if level <= 0:
        fill = CENTRAL_FILL
        text = CENTRAL_TEXT
        line = CENTRAL_LINE
        border = CENTRAL_LINE
        size = "28pt"
        weight = "700"
        align = "center"
    else:
        base_color = color or PALETTE[0]
        fill = base_color if level == 1 else subtopic_fill(base_color)
        text = DARK_TEXT
        line = base_color
        border = base_color
        if level == 1:
            size, weight = "17pt", "600"
        elif level == 2:
            size, weight = "14pt", "600"
        else:
            size, weight = "12pt", "400"
        align = "left"

    return {
        "fo:font-family": FONT_FAMILY,
        "fo:font-size": size,
        "fo:font-weight": weight,
        "fo:font-style": "normal",
        "fo:color": text,
        "fo:text-align": align,
        "fo:text-transform": "manual",
        "fo:text-decoration": "none",
        "svg:fill": fill,
        "fill-pattern": "solid",
        "line-width": "2pt",
        "line-color": line,
        "line-pattern": "solid",
        "border-line-color": border,
        "border-line-width": "1pt",
        "border-line-pattern": "solid",
        "shape-class": TOPIC_SHAPE,
        "line-class": LINE_CLASS,
        "arrow-end-class": "org.xmind.arrowShape.none",
        "alignment-by-level": "inherited",
    }


def _palette_properties(level, color=None, **overrides):
    props = _topic_properties(level, color=color)
    props.update(overrides)
    return props


def build_theme():
    """生成内嵌在 content.json sheet.theme 里的原生晨曦（Dawn）主题对象。

    结构对齐新版 XMind 内嵌 theme（map / centralTopic / mainTopic / subTopic /
    floatingTopic / summaryTopic / calloutTopic / importantTopic / minorTopic /
    expiredTopic / boundary / zone / summary / relationship / level3 + 主题 id）。
    """
    root = _topic_properties(0)
    main = _topic_properties(1, PALETTE[0])
    sub = _topic_properties(2, PALETTE[0])
    leaf = _topic_properties(3, PALETTE[0])
    floating = _palette_properties(
        3,
        color=PALETTE[4],
        **{
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "14pt",
            "fo:font-weight": "500",
            "fo:text-align": "center",
        },
    )
    summary_topic = _palette_properties(
        1,
        color=PALETTE[0],
        **{
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "14pt",
            "fo:font-weight": "600",
            "fo:text-align": "center",
        },
    )
    callout = _palette_properties(
        2,
        color=PALETTE[1],
        **{
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "13pt",
            "fo:font-weight": "500",
            "shape-class": TOPIC_SHAPE,
        },
    )
    important = _palette_properties(1, color=PALETTE[0], **{"fo:font-weight": "700"})
    minor = _palette_properties(1, color=PALETTE[2], **{"fo:font-weight": "700"})
    return {
        "map": {
            "id": str(uuid.uuid4()),
            "properties": {
                "svg:fill": MAP_FILL,
                "multi-line-colors": MULTI_LINE_COLORS,
                "color-list": COLOR_LIST,
                "line-tapered": "none",
                "color-gradient": "none",
            },
        },
        "centralTopic": {"id": str(uuid.uuid4()), "properties": root},
        "mainTopic": {"id": str(uuid.uuid4()), "properties": main},
        "subTopic": {"id": str(uuid.uuid4()), "properties": sub},
        "floatingTopic": {"id": str(uuid.uuid4()), "properties": floating},
        "summaryTopic": {"id": str(uuid.uuid4()), "properties": summary_topic},
        "calloutTopic": {"id": str(uuid.uuid4()), "properties": callout},
        "importantTopic": {"id": str(uuid.uuid4()), "properties": important},
        "minorTopic": {"id": str(uuid.uuid4()), "properties": minor},
        "expiredTopic": {
            "id": str(uuid.uuid4()),
            "properties": {"fo:text-decoration": "line-through", "fill-pattern": "none"},
        },
        "boundary": {
            "id": str(uuid.uuid4()),
            "properties": {
                "fo:font-family": FONT_FAMILY,
                "fo:font-size": "14pt",
                "fo:font-weight": "600",
                "fo:font-style": "normal",
                "fo:color": DARK_TEXT,
                "fo:text-align": "center",
                "svg:fill": subtopic_fill(PALETTE[5]),
                "fill-pattern": "solid",
                "line-width": "2",
                "line-color": PALETTE[5],
                "line-pattern": "dash",
                "shape-class": "org.xmind.boundaryShape.roundedRect",
            },
        },
        "zone": {
            "id": str(uuid.uuid4()),
            "properties": {
                "fo:font-family": FONT_FAMILY,
                "fo:font-size": "12pt",
                "fo:font-weight": "400",
                "fo:font-style": "normal",
                "fo:color": DARK_TEXT,
                "fo:text-align": "left",
                "svg:fill": subtopic_fill(PALETTE[3]),
                "fill-pattern": "solid",
                "border-line-color": PALETTE[3],
                "border-line-width": "2pt",
                "border-line-pattern": "dash",
            },
        },
        "summary": {
            "id": str(uuid.uuid4()),
            "properties": {
                "line-width": "2pt",
                "line-color": CENTRAL_LINE,
                "line-pattern": "solid",
                "shape-class": "org.xmind.summaryShape.square",
            },
        },
        "relationship": {
            "id": str(uuid.uuid4()),
            "properties": {
                "fo:font-family": FONT_FAMILY,
                "fo:font-size": "13pt",
                "fo:font-weight": "600",
                "fo:font-style": "normal",
                "fo:color": DARK_TEXT,
                "fo:text-align": "center",
                "line-width": "2",
                "line-color": PALETTE[0],
                "line-pattern": "dash",
                "shape-class": "org.xmind.relationshipShape.curved",
                "arrow-begin-class": "org.xmind.arrowShape.none",
                "arrow-end-class": "org.xmind.arrowShape.triangle",
            },
        },
        "level3": {"id": str(uuid.uuid4()), "properties": leaf},
        "skeletonThemeId": SKELETON_THEME_ID,
        "colorThemeId": COLOR_THEME_ID,
    }


def apply_topic_style(topic, depth, color=None):
    """给每个节点写入原生晨曦样式：中心黑底白字，一级支色实底，子级支色 +33 浅底。"""
    topic["style"] = {
        "id": uuid.uuid4().hex,
        "properties": _topic_properties(depth, color=color),
    }


LOCALES = {
    "en": {
        # Command-line help
        "cli_description": "Build an .xmind file (logic chart, right direction, native Dawn palette) from a JSON tree definition.",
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
        "err_theme_missing": "Self-check failed: the sheet has no embedded Dawn theme (theme object).",
        "err_theme_palette": "Self-check failed: the embedded Dawn theme does not match the native palette: {detail}.",
        "err_topic_style": "Self-check failed: topic styles do not match the native Dawn palette: {detail}.",
        # Run results
        "done": "Generated: {output}",
        "done_root": "  Central topic: {title}",
        "done_count": "  Topics: {count}",
        "done_structure": "  Structure: org.xmind.ui.logic.right (logic chart, right direction)",
        "done_theme": "  Palette: Dawn (embedded theme, colorThemeId={theme_id})",
        "error": "Error: {message}",
        # Defaults written into the deliverable
        "default_sheet_title": "Sheet 1",
    },
    "zh-CN": {
        # 命令行帮助
        "cli_description": "从 JSON 树定义生成 .xmind（逻辑图向右 + 原生晨曦 Dawn 配色）",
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
        "err_theme_missing": "自检失败：content.json 的 sheet 缺少内嵌的晨曦配色 theme 对象。",
        "err_theme_palette": "自检失败：内嵌晨曦主题不符合原生配色规格（{detail}）。",
        "err_topic_style": "自检失败：节点样式与原生晨曦配色不一致（{detail}）。",
        # 运行结果
        "done": "生成成功：{output}",
        "done_root": "  中心主题：{title}",
        "done_count": "  节点总数：{count}",
        "done_structure": "  结构：org.xmind.ui.logic.right（向右逻辑图）",
        "done_theme": "  配色：晨曦 Dawn（内嵌 theme，colorThemeId={theme_id}）",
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


def build_topic(node, errors, path, msg, depth=1, color=None):
    if not isinstance(node, dict):
        errors.append(t(msg, "err_node_object", path=path))
        return None
    title = node.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(t(msg, "err_node_title", path=path))
        return None
    topic = {"id": uid(), "title": title.strip()}
    apply_topic_style(topic, depth, color=color)
    children = node.get("children")
    if children is None:
        return topic
    if not isinstance(children, list):
        errors.append(t(msg, "err_node_children", path=path))
        return topic
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"{path}/children[{i}]", msg, depth + 1, color=color)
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
        color = branch_color(i)
        sub = build_topic(child, errors, f"children[{i}]", msg, depth=1, color=color)
        if sub is not None:
            attached.append(sub)
    if errors:
        raise ValueError(t(msg, "err_tree_invalid", detail="\n  ".join(errors)))
    root_topic = {"id": uid(), "class": "topic", "title": root_title,
                  "structureClass": STRUCTURE_CLASS}
    apply_topic_style(root_topic, 0)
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
                "content": {"centralTopic": STRUCTURE_CLASS},
            }
        ],
        # 新版 XMind 的配色内嵌在 content.json 的 sheet.theme 对象里
        "theme": build_theme(),
    }


def _check_branch_styles(topic, depth, expected_color, detail):
    """递归检查分支节点样式：一级支色实底、子级支色 +33 浅底、深色文字、支色实线与实框。"""
    props = (topic.get("style") or {}).get("properties") or {}
    expected_fill = expected_color if depth == 1 else subtopic_fill(expected_color)
    checks = {
        "svg:fill": expected_fill,
        "fo:color": DARK_TEXT,
        "line-color": expected_color,
        "border-line-color": expected_color,
    }
    for key, expected_val in checks.items():
        actual_val = props.get(key)
        if not isinstance(actual_val, str) or actual_val.upper() != expected_val.upper():
            detail.append(f"depth {depth} title {topic.get('title')!r}: {key} "
                          f"{actual_val!r} != {expected_val!r}")
            return
    for child in topic.get("children", {}).get("attached", []):
        _check_branch_styles(child, depth + 1, expected_color, detail)


def verify(xmind_path, expected_root, expected_count, msg):
    with zipfile.ZipFile(xmind_path) as zf:
        names = zf.namelist()
        for required in ("content.json", "metadata.json", "manifest.json", "cache.json",
                         "content.xml"):
            if required not in names:
                raise ValueError(t(msg, "err_zip_entry", entry=required))
        sheet = json.loads(zf.read("content.json").decode("utf-8"))[0]
    root = sheet["rootTopic"]
    if root.get("structureClass") != STRUCTURE_CLASS:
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
    theme = sheet.get("theme")
    if not isinstance(theme, dict) or not theme.get("colorThemeId"):
        raise ValueError(msg["err_theme_missing"])

    # 校验内嵌 theme：纯白画布、六色 multi-line-colors 齐全、中心主题黑底白字
    detail = []
    map_props = (theme.get("map") or {}).get("properties") or {}
    if str(map_props.get("svg:fill", "")).lower() != MAP_FILL.lower():
        detail.append(f"map fill {map_props.get('svg:fill')!r} != {MAP_FILL!r}")
    theme_colors = [c.upper() for c in str(map_props.get("multi-line-colors", "")).split()]
    missing_colors = [c for c in PALETTE if c.upper() not in theme_colors]
    if missing_colors:
        detail.append(f"missing multi-line-colors {missing_colors}")
    central_props = (theme.get("centralTopic") or {}).get("properties") or {}
    if str(central_props.get("svg:fill", "")).upper() != CENTRAL_FILL.upper():
        detail.append(f"centralTopic fill {central_props.get('svg:fill')!r} != {CENTRAL_FILL!r}")
    if str(central_props.get("fo:color", "")).upper() != CENTRAL_TEXT.upper():
        detail.append(f"centralTopic text {central_props.get('fo:color')!r} != {CENTRAL_TEXT!r}")
    if detail:
        raise ValueError(t(msg, "err_theme_palette", detail="; ".join(detail)))

    # 校验根节点与各分支节点样式
    style_detail = []
    root_props = (root.get("style") or {}).get("properties") or {}
    for key, expected_val in (
        ("svg:fill", CENTRAL_FILL),
        ("fo:color", CENTRAL_TEXT),
        ("line-color", CENTRAL_LINE),
        ("border-line-color", CENTRAL_LINE),
    ):
        actual_val = root_props.get(key)
        if not isinstance(actual_val, str) or actual_val.upper() != expected_val.upper():
            style_detail.append(f"root {key} {actual_val!r} != {expected_val!r}")
            break
    if not style_detail:
        for i, branch in enumerate(root.get("children", {}).get("attached", [])):
            _check_branch_styles(branch, 1, branch_color(i), style_detail)
            if style_detail:
                break
    if style_detail:
        raise ValueError(t(msg, "err_topic_style", detail=style_detail[0]))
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
        "creator": {"name": "test-point-analyzer", "version": "1.2.0"},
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
    print(t(msg, "done_theme", theme_id=sheet["theme"]["colorThemeId"]))


if __name__ == "__main__":
    main()
