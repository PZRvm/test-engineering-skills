#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_xmind.py — 从 JSON 树定义生成 .xmind 文件（向右逻辑图 + 晨曦配色）。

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

脚本生成向右逻辑图（org.xmind.ui.logic.right），并把「晨曦（Dawn）」暖色配色
写入 content.json 中 sheet 的 theme 对象（新版 XMind 的配色内嵌在 content.json，
不是独立 styles.xml）：根主题深暖橙底白字、一级分支暖橙底白字、二级分支杏黄底
深棕字、三级及以后浅黄米色底深灰字，连线随分支色系加深，整体无纯白默认节点。
所有色值集中定义在 DAWN 常量中。

生成后会自检文件结构、中心主题、节点数量、ID 唯一性、向右逻辑图与内嵌晨曦配色。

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

# ── 晨曦（Dawn）配色 · 唯一定义处 ─────────────────────────────────────────────
# 层级：0 根主题 / 1 一级分支 / 2 二级分支 / 3 三级及以后
DAWN = {
    # 根主题：深暖橙底、白字、圆角
    "root": {
        "fill": "#E86452", "fill2": "#D95B43", "text": "#FFFFFF", "border": "#D95B43",
        "line": "#D95B43", "size": "28pt", "weight": "700",
    },
    # 一级分支：暖橙底、白字
    "level1": {
        "fill": "#F2975A", "fill2": "#EE8547", "text": "#FFFFFF", "border": "#EE8547",
        "line": "#E07B3F", "size": "17pt", "weight": "600",
    },
    # 二级分支：杏黄 / 明黄底、深棕字
    "level2": {
        "fill": "#F7C05C", "fill2": "#F5B441", "text": "#5C3B16", "border": "#E9A93F",
        "line": "#E0A040", "size": "14pt", "weight": "600",
    },
    # 三级及以后：浅黄米色底、深灰字
    "leaf": {
        "fill": "#FBE7B9", "fill2": "#FDF3DC", "text": "#4A3F35", "border": "#F1D08A",
        "line": "#D9A95C", "size": "12pt", "weight": "400",
    },
    # 各层级统一的形状与连线样式（圆角矩形 + 圆角折线）
    "shape": "org.xmind.topicShape.roundedRect",
    "line_class": "org.xmind.branchConnection.roundedElbow",
    # 画布底色与分支色系（多分支色随核心暖橙、杏黄、深棕加深）
    "map_fill": "#FFF9EF",
    "multi_line_colors": "#E07B3F #D95B43 #F2975A #F7C05C #E9A93F #C9653A",
    "color_list": "#E07B3F #D95B43 #F2975A #F7C05C #E9A93F #C9653A",
    "color_theme_id": "Dawn-Warm-Peach",
    "skeleton_theme_id": "a148ee55687bdfc44af2fa5f16",
    # 连线随分支色系加深（由浅到深的三档）
    "line_halo": "#F6C08A", "line_mid": "#E07B3F", "line_deep": "#C9653A",
    # 辅助元素（漂浮主题 / 概要 / 标注 / 重要 / 次要）
    "floating_fill": "#FDEFD3", "floating_text": "#4A3F35", "floating_border": "#F1D08A",
    "summary_text": "#D95B43", "summary_line": "#D95B43",
    "callout_fill": "#FBE7B9", "callout_text": "#4A3F35", "callout_border": "#D9A95C",
    "important_fill": "#D95B43", "important_text": "#FFFFFF",
    "minor_fill": "#F7C05C", "minor_text": "#5C3B16",
    "boundary_fill": "#FDEFD3", "boundary_line": "#E0A040",
    "relationship_line": "#D95B43",
    "zone_fill": "#FFF4E2", "zone_line": "#E0A040",
}


def _hex_to_rgb(value):
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v))) for v in rgb)


def _mix(color_a, color_b, ratio):
    """ratio=0 取 color_a，ratio=1 取 color_b。"""
    a, b = _hex_to_rgb(color_a), _hex_to_rgb(color_b)
    return _rgb_to_hex(tuple(a[i] + (b[i] - a[i]) * ratio for i in range(3)))


def _gradient(start, end):
    """晨曦暖色渐变：方向 90°（自上而下），起点色在前、终点色在后。"""
    return {
        "direction": 90,
        "stops": [
            {"offset": 0, "color": start},
            {"offset": 1, "color": end},
        ],
    }


def _topic_properties(level):
    """按层级取晨曦配色属性（level 0=根、1=一级、2=二级、3+=三级及以后）。"""
    if level <= 0:
        spec = DAWN["root"]
    elif level == 1:
        spec = DAWN["level1"]
    elif level == 2:
        spec = DAWN["level2"]
    else:
        spec = DAWN["leaf"]
    # 连线颜色随分支色系加深：一级最浅、二级居中、三级及以后最深
    line_color = {1: DAWN["line_mid"], 2: DAWN["line_mid"], 3: DAWN["line_deep"]}.get(
        min(level, 3), DAWN["line_deep"])
    return {
        "fo:font-family": FONT_FAMILY,
        "fo:font-size": spec["size"],
        "fo:font-weight": spec["weight"],
        "fo:font-style": "normal",
        "fo:color": spec["text"],
        "fo:text-align": "left" if level > 0 else "center",
        "fo:text-transform": "manual",
        "fo:text-decoration": "none",
        "svg:fill": spec["fill"],
        "fill-pattern": "solid",
        "fill-gradient": _gradient(spec["fill"], spec["fill2"]),
        "line-width": "2pt",
        "line-color": line_color,
        "line-pattern": "solid",
        "border-line-color": spec["border"],
        "border-line-width": "1pt",
        "border-line-pattern": "solid",
        "shape-class": DAWN["shape"],
        "line-class": DAWN["line_class"],
        "arrow-end-class": "org.xmind.arrowShape.none",
        "alignment-by-level": "inherited",
    }


def _solid(properties):
    """去掉渐变，只保留纯色填充（用于需要固定纯色的辅助元素）。"""
    result = dict(properties)
    result.pop("fill-gradient", None)
    return result


def _palette_properties(level, **overrides):
    props = _topic_properties(level)
    props.update(overrides)
    return props


def build_theme():
    """生成内嵌在 content.json sheet.theme 里的晨曦主题对象。

    结构对齐新版 XMind 内嵌 theme（map / centralTopic / mainTopic / subTopic /
    floatingTopic / summaryTopic / calloutTopic / importantTopic / minorTopic /
    expiredTopic / boundary / summary / relationship / level3 + 主题 id）。
    """
    root = _topic_properties(0)
    main = _topic_properties(1)
    sub = _topic_properties(2)
    leaf = _topic_properties(3)
    floating = _palette_properties(
        3, **{"svg:fill": DAWN["floating_fill"], "fill-gradient": _gradient(
            DAWN["floating_fill"], "#FFF9EF"), "fo:color": DAWN["floating_text"],
            "border-line-color": DAWN["floating_border"],
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "14pt", "fo:font-weight": "500", "fo:text-align": "center"})
    summary_topic = _palette_properties(
        3, **{"svg:fill": DAWN["summary_text"], "fill-gradient": _gradient(
            DAWN["summary_text"], "#C24F3A"), "fo:color": "#FFFFFF",
            "border-line-color": DAWN["summary_text"], "fill-pattern": "solid",
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "14pt", "fo:font-weight": "600", "fo:text-align": "center"})
    callout = _palette_properties(
        3, **{"svg:fill": DAWN["callout_fill"], "fill-gradient": _gradient(
            DAWN["callout_fill"], "#FFF1D2"), "fo:color": DAWN["callout_text"],
            "border-line-color": DAWN["callout_border"],
            "fo:font-family": "Montserrat, PingFang SC, Microsoft YaHei, sans-serif",
            "fo:font-size": "13pt", "fo:font-weight": "500",
            "shape-class": "org.xmind.topicShape.roundedRect"})
    important = _solid(_topic_properties(1))
    important.update({"svg:fill": DAWN["important_fill"], "fo:color": DAWN["important_text"],
                      "border-line-color": DAWN["important_fill"], "fo:font-weight": "700"})
    minor = _solid(_topic_properties(2))
    minor.update({"svg:fill": DAWN["minor_fill"], "fo:color": DAWN["minor_text"],
                  "border-line-color": DAWN["minor_fill"], "fo:font-weight": "700"})
    return {
        "map": {
            "id": str(uuid.uuid4()),
            "properties": {
                "svg:fill": DAWN["map_fill"],
                "multi-line-colors": DAWN["multi_line_colors"],
                "color-list": DAWN["color_list"],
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
                "fo:font-family": FONT_FAMILY, "fo:font-size": "14pt", "fo:font-weight": "600",
                "fo:font-style": "normal", "fo:color": DAWN["callout_text"],
                "fo:text-align": "center", "svg:fill": DAWN["boundary_fill"],
                "fill-pattern": "solid", "line-width": "2", "line-color": DAWN["boundary_line"],
                "line-pattern": "dash", "shape-class": "org.xmind.boundaryShape.roundedRect",
            },
        },
        "zone": {
            "id": str(uuid.uuid4()),
            "properties": {
                "fo:font-family": FONT_FAMILY, "fo:font-size": "12pt", "fo:font-weight": "400",
                "fo:font-style": "normal", "fo:color": DAWN["callout_text"],
                "fo:text-align": "left", "svg:fill": DAWN["zone_fill"], "fill-pattern": "solid",
                "border-line-color": DAWN["zone_line"], "border-line-width": "2pt",
                "border-line-pattern": "dash",
            },
        },
        "summary": {
            "id": str(uuid.uuid4()),
            "properties": {
                "line-width": "2pt", "line-color": DAWN["summary_line"],
                "line-pattern": "solid", "shape-class": "org.xmind.summaryShape.square",
            },
        },
        "relationship": {
            "id": str(uuid.uuid4()),
            "properties": {
                "fo:font-family": FONT_FAMILY, "fo:font-size": "13pt", "fo:font-weight": "600",
                "fo:font-style": "normal", "fo:color": DAWN["summary_text"],
                "fo:text-align": "center", "line-width": "2", "line-color": DAWN["relationship_line"],
                "line-pattern": "dash", "shape-class": "org.xmind.relationshipShape.curved",
                "arrow-begin-class": "org.xmind.arrowShape.none",
                "arrow-end-class": "org.xmind.arrowShape.triangle",
            },
        },
        # 三级及以后统一用浅黄米色底、深灰字（旧版 XMind 的 level3 覆盖层的现代等价写法）
        "level3": {"id": str(uuid.uuid4()), "properties": leaf},
        "skeletonThemeId": DAWN["skeleton_theme_id"],
        "colorThemeId": DAWN["color_theme_id"],
    }


def apply_topic_style(topic, depth):
    """给每个节点写入晨曦层级样式，保证节点不依赖 XMind 默认纯白样式。"""
    topic["style"] = {
        "id": uuid.uuid4().hex,
        "properties": _topic_properties(depth),
    }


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
        "err_theme_missing": "Self-check failed: the sheet has no embedded Dawn theme (theme object).",
        "err_theme_palette": "Self-check failed: the embedded Dawn theme is missing the color hierarchy: {detail}.",
        "err_topic_style": "Self-check failed: topic styles do not match the Dawn palette: {detail}.",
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
        "cli_description": "从 JSON 树定义生成 .xmind（逻辑图向右 + 晨曦配色）",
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
        "err_theme_palette": "自检失败：内嵌晨曦配色缺少层级色值（{detail}）。",
        "err_topic_style": "自检失败：节点样式与晨曦配色不一致（{detail}）。",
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


def build_topic(node, errors, path, msg, depth=1):
    if not isinstance(node, dict):
        errors.append(t(msg, "err_node_object", path=path))
        return None
    title = node.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(t(msg, "err_node_title", path=path))
        return None
    topic = {"id": uid(), "title": title.strip()}
    apply_topic_style(topic, depth)
    children = node.get("children")
    if children is None:
        return topic
    if not isinstance(children, list):
        errors.append(t(msg, "err_node_children", path=path))
        return topic
    attached = []
    for i, child in enumerate(children):
        sub = build_topic(child, errors, f"{path}/children[{i}]", msg, depth + 1)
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
        sub = build_topic(child, errors, f"children[{i}]", msg, depth=1)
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


def _check_topic_styles(topic, depth, detail):
    """逐节点检查 style 是否按层级落在晨曦色板上（不允许纯白默认节点）。"""
    props = (topic.get("style") or {}).get("properties") or {}
    expected = _topic_properties(min(depth, 3))
    for key in ("svg:fill", "fo:color", "line-color"):
        if props.get(key) != expected[key]:
            detail.append(f"depth {depth} title {topic.get('title')!r}: {key} "
                          f"{props.get(key)!r} != {expected[key]!r}")
            return
    for child in topic.get("children", {}).get("attached", []):
        _check_topic_styles(child, depth + 1, detail)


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
    # 内嵌 theme 必须带完整层级色：根、一级、二级、三级及以后与连线色
    theme_checks = {
        "centralTopic": _topic_properties(0)["svg:fill"],
        "mainTopic": _topic_properties(1)["svg:fill"],
        "subTopic": _topic_properties(2)["svg:fill"],
        "level3": _topic_properties(3)["svg:fill"],
    }
    detail = []
    for cls, expected_fill in theme_checks.items():
        props = (theme.get(cls) or {}).get("properties") or {}
        if props.get("svg:fill") != expected_fill or not props.get("fill-gradient"):
            detail.append(f"{cls} fill {props.get('svg:fill')!r} != {expected_fill!r}")
    if detail:
        raise ValueError(t(msg, "err_theme_palette", detail="; ".join(detail)))
    detail = []
    _check_topic_styles(root, 0, detail)
    if detail:
        raise ValueError(t(msg, "err_topic_style", detail=detail[0]))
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
        "creator": {"name": "test-point-analyzer", "version": "1.1.0"},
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
