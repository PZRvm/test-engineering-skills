#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evidence_images.py — 需求评审证据图的图片操作（依赖 Pillow）。

三个子命令，坐标一律写原图像素：

  grid      给截图叠坐标网格，用来读 crop / box 坐标
  sheet     把一个目录里的截图拼成带文件名的缩略图索引，用来定位内容在哪几屏
  annotate  裁剪、放大、画红框与①②标号、拼脚注，产出清单里引用的标注图

Pillow 缺失时装一次即可：python3 -m pip install pillow
或免安装直接运行：uv run --with pillow scripts/evidence_images.py …

示例：
  # 单张：裁一条、框两句话，脚注自动带①②
  python3 scripts/evidence_images.py annotate --src source/raw/frame-0008.png \\
      --crop 484,300,1100,470 --box 500,318,1090,362 --box 500,410,900,432 \\
      --scale 1.5 --note "必填，去除首尾空白后在组织内唯一。" --note "长度上限未定义。" \\
      --out source/annotated/text-R1-name-rule.png

  # 批量：多张图写进一个 JSON，一次生成
  python3 scripts/evidence_images.py annotate --spec spec.json --base <输出目录>

spec.json 格式（defaults 可省；item 直接写 src / crop / boxes 是单 panel 的简写）：
  {
    "defaults": {"scale": 1.5},
    "items": [
      {
        "out": "source/annotated/text-R1-team-limit.png",
        "panels": [
          {"src": "source/raw/frame-0007.png", "crop": [484, 600, 1100, 680], "boxes": [[500, 612, 760, 634]]},
          {"src": "source/raw/frame-0008.png", "crop": [484, 300, 1100, 420], "boxes": [[500, 330, 1090, 382]]}
        ],
        "notes": ["两档套餐均不限制团队数量。", "组织服务期内可按需创建团队，套餐不限制团队数量。"]
      }
    ]
  }

约定：
  - 相对路径以 --base（默认当前目录）为起点。
  - 两个及以上红框时按 panel 顺序从①起连续编号，脚注同步带圈号；单个红框不编号。
  - 红框坐标写到文字边缘即可，脚本默认再向外扩 box_pad 像素（默认 3）。
  - box 整个落在 crop 之外会报错，超出 crop 的部分会被裁到边界并提示。
  - 读图工具显示图片时可能缩放，坐标要对着 grid 标出的数字读。
"""

import argparse
import glob
import json
import math
import os
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("当前 Python 缺少 Pillow：执行 python3 -m pip install pillow 后重试，或改用 uv run --with pillow 运行本脚本")

RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS
RED = (217, 26, 43)
TEXT = (33, 33, 33)
RULE = (224, 224, 224)
GRID = (60, 110, 200)
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
CLOSING = "，。、；：？！）」』%"
# 脚注开头手写的编号：圈号、(1)、（1）、[1]。
MANUAL_MARK = re.compile(r"^(?:[①-⑳]|[(（\[]\d+[)）\]])\s*")
FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
)


def fail(message):
    sys.exit(f"错误：{message}")


def parse_rect(text, option):
    """把 "x0,y0,x1,y1" 解析成四个整数。"""
    try:
        x0, y0, x1, y1 = (int(float(part)) for part in text.split(","))
    except ValueError:
        fail(f"{option} 须写成 x0,y0,x1,y1（当前：{text}）")
    return x0, y0, x1, y1


def load_font(explicit, size):
    """加载中文字体；没指定就按候选列表找，找不到时直接报错。"""
    for path in filter(None, [explicit, *FONT_CANDIDATES]):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    fail("未找到中文字体，请用 --font 指定 .ttf / .ttc 文件")


def open_image(path):
    if not Path(path).is_file():
        fail(f"图片不存在：{path}")
    return Image.open(path).convert("RGB")


class Style:
    """随放大倍数联动的画笔参数。"""

    def __init__(self, scale, font=None, note_size=0, line_width=0):
        self.scale = scale
        self.font = font
        self.line = line_width or max(3, math.ceil(3 * scale))
        self.badge = max(12, round(10 * scale))
        self.note = note_size or max(22, round(16 * scale))

    def font_at(self, size):
        return load_font(self.font, size)


def load_panel(panel, base, pad):
    """读原图并按 crop 裁剪；返回 (裁剪图, 相对 crop 的红框列表)。红框四周先外扩 pad 像素再裁到边界。"""
    image = open_image(Path(base) / panel["src"])
    width, height = image.size
    x0, y0, x1, y1 = panel.get("crop", (0, 0, width, height))
    crop = (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
    if crop[2] <= crop[0] or crop[3] <= crop[1]:
        fail(f"{panel['src']}：crop {list(crop)} 为空")
    boxes = []
    for box in panel.get("boxes", []):
        box = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
        clipped = (max(0, box[0]), max(0, box[1]), min(width, box[2]), min(height, box[3]))
        if clipped[2] <= crop[0] or clipped[0] >= crop[2] or clipped[3] <= crop[1] or clipped[1] >= crop[3]:
            fail(f"{panel['src']}：box {box} 落在 crop {list(crop)} 之外")
        if clipped != tuple(box):
            print(f"提示：{panel['src']} 的 box {box} 超出图片，已裁到 {list(clipped)}")
        if clipped[0] < crop[0] or clipped[1] < crop[1] or clipped[2] > crop[2] or clipped[3] > crop[3]:
            print(f"提示：{panel['src']} 的 box {box} 超出 crop，红框被裁到 crop 边界，建议扩大 crop")
        boxes.append([clipped[0] - crop[0], clipped[1] - crop[1], clipped[2] - crop[0], clipped[3] - crop[1]])
    return image.crop(crop), boxes


def corner_color(image):
    """取四角平均色当补边底色，让留白融进截图背景。"""
    width, height = image.size
    corners = [image.getpixel((x, y)) for x in (0, width - 1) for y in (0, height - 1)]
    return tuple(sum(pixel[channel] for pixel in corners) // len(corners) for channel in range(3))


def draw_panel(image, boxes, style, numbered, first):
    """放大、补边、画红框；numbered 时在左上角外侧画标号。返回 (成图, 下一个标号)。"""
    width, height = image.size
    image = image.resize((round(width * style.scale), round(height * style.scale)), RESAMPLE)
    ratio_x, ratio_y = image.width / width, image.height / height
    pad = style.badge + style.line + 4 if numbered and boxes else 0
    canvas = Image.new("RGB", (image.width + 2 * pad, image.height + 2 * pad), corner_color(image))
    canvas.paste(image, (pad, pad))
    draw = ImageDraw.Draw(canvas)
    number = first
    for x0, y0, x1, y1 in boxes:
        left, top = pad + x0 * ratio_x, pad + y0 * ratio_y
        draw.rectangle([round(left), round(top), round(pad + x1 * ratio_x), round(pad + y1 * ratio_y)],
                       outline=RED, width=style.line)
        if numbered:
            radius = style.badge
            center_x, center_y = left - radius * 0.7, top - radius * 0.7
            draw.ellipse([round(center_x - radius), round(center_y - radius),
                          round(center_x + radius), round(center_y + radius)], fill=RED)
            draw.text((center_x, center_y), str(number), font=style.font_at(round(radius * 1.3)),
                      fill="white", anchor="mm")
            number += 1
    return canvas, number


def wrap(text, font, limit):
    """按像素宽度逐字折行，换行符强制换行；收尾标点不落到行首。"""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for char in paragraph:
            if line and font.getlength(line + char) > limit and char not in CLOSING:
                lines.append(line)
                line = char
            else:
                line += char
        lines.append(line)
    return lines


def footnote(width, notes, style, numbered):
    """白底脚注条：顶部一条细线；numbered 时第 n 条带圈号 n。右侧预留一个字宽给溢出的标点。"""
    font = style.font_at(style.note)
    pad = 12
    lines = []
    for index, note in enumerate(notes):
        mark = CIRCLED[index] if index < len(CIRCLED) else f"({index + 1})"
        if numbered:
            # 编号由脚本统一加；调用方在脚注开头自己写了圈号时去掉，避免出现「①①」。
            note = MANUAL_MARK.sub("", note.strip())
        lines.extend(wrap(f"{mark} {note}" if numbered else note, font, width - 2 * pad - style.note))
    step = round(style.note * 1.45)
    strip = Image.new("RGB", (width, 2 * pad + step * len(lines)), "white")
    draw = ImageDraw.Draw(strip)
    draw.line([(0, 0), (width, 0)], fill=RULE, width=1)
    for index, line in enumerate(lines):
        draw.text((pad, pad + index * step), line, font=font, fill=TEXT)
    return strip


def validate_rect(rect, name, where):
    if not (isinstance(rect, (list, tuple)) and len(rect) == 4):
        fail(f"{where}：{name} 须为 4 个数字的数组（当前：{rect}）")


def render(item, base, defaults):
    """生成一张标注图：各 panel 竖排并以细线分隔，宽度对齐，脚注拼在最下方。"""
    label = item.get("out") or "<未命名>"
    if not item.get("out"):
        fail(f"{label}：缺少 out（输出路径）")
    panels = item.get("panels") or [{key: item[key] for key in ("src", "crop", "boxes") if key in item}]
    if not panels:
        fail(f"{label}：没有 panel")
    for panel in panels:
        if not panel.get("src"):
            fail(f"{label}：panel 缺少 src")
        if "crop" in panel:
            validate_rect(panel["crop"], "crop", label)
        for rect in panel.get("boxes", []):
            validate_rect(rect, "boxes", label)
    style = Style(item.get("scale", defaults.get("scale", 1.5)), item.get("font"),
                  item.get("note_size"), item.get("line_width"))
    loaded = [load_panel(panel, base, item.get("box_pad", 3)) for panel in panels]
    # 只有两个及以上红框才需要标号区分；单个红框不编号，脚注也不带圈号。
    count = sum(len(boxes) for _, boxes in loaded)
    numbered = count > 1
    parts, number = [], 1
    for image, boxes in loaded:
        canvas, number = draw_panel(image, boxes, style, numbered, number)
        parts.append(canvas)
    notes = item.get("notes", [])
    if notes:
        parts.append(footnote(max(part.width for part in parts), notes, style, numbered))
    width, gap = max(part.width for part in parts), 6
    output = Image.new("RGB", (width, sum(part.height for part in parts) + gap * (len(parts) - 1)), "white")
    draw, top = ImageDraw.Draw(output), 0
    for index, part in enumerate(parts):
        if index:
            draw.line([(0, top - gap // 2), (width, top - gap // 2)], fill=(200, 200, 200), width=2)
        output.paste(part, (0, top))
        top += part.height + gap
    target = Path(base) / item["out"]
    target.parent.mkdir(parents=True, exist_ok=True)
    output.save(target)
    print(f"已生成 {item['out']}（{output.width}x{output.height}，红框 {count} 个）")


def single_item(args):
    item = {"out": args.out, "src": args.src, "boxes": [parse_rect(box, "--box") for box in args.box],
            "notes": args.note}
    for key in ("crop", "scale", "note_size", "line_width"):
        value = getattr(args, key)
        if value is not None:
            item[key] = parse_rect(value, "--crop") if key == "crop" else value
    return item


def cmd_annotate(args):
    if not args.spec and not (args.src and args.out):
        fail("单张模式需要 --src 与 --out，或改用 --spec 批量生成")
    if args.spec:
        try:
            spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            fail(f"{args.spec} 第 {exc.lineno} 行不是合法 JSON：{exc.msg}")
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            fail(f"{args.spec}：items 须为非空数组")
        defaults = spec.get("defaults", {})
        if args.font:
            defaults = {**defaults, "font": args.font}
    else:
        items, defaults = [single_item(args)], {}
    for item in items:
        if not isinstance(item, dict):
            fail(f"items 的每一项须为对象（当前：{item}）")
        render(item, args.base, defaults)


def cmd_sheet(args):
    files = sorted(path for path in glob.glob(os.path.join(args.src_dir, args.glob)) if os.path.isfile(path))
    if not files:
        fail(f"{args.src_dir} 下没有匹配 {args.glob} 的图片")
    out_dir = Path(args.out_dir or Path(args.src_dir) / "_sheets")
    out_dir.mkdir(parents=True, exist_ok=True)
    font = load_font(args.font, 22)
    tag, gap = 34, 10
    for start in range(0, len(files), args.per_sheet):
        batch, thumbs = files[start:start + args.per_sheet], []
        for path in batch:
            image = open_image(path)
            thumb = image.resize((args.thumb, round(image.height * args.thumb / image.width)), RESAMPLE)
            draw, name = ImageDraw.Draw(thumb), Path(path).stem
            draw.rectangle([0, 0, math.ceil(draw.textlength(name, font=font)) + 16, tag], fill=RED)
            draw.text((8, tag / 2), name, font=font, fill="white", anchor="lm")
            thumbs.append(thumb)
        cell = max(thumb.height for thumb in thumbs) + gap
        sheet = Image.new("RGB", (gap + args.cols * (args.thumb + gap), gap + math.ceil(len(thumbs) / args.cols) * cell),
                          (245, 245, 245))
        for index, thumb in enumerate(thumbs):
            sheet.paste(thumb, (gap + index % args.cols * (args.thumb + gap), gap + index // args.cols * cell))
        name = f"sheet-{start // args.per_sheet:02d}.png"
        sheet.save(out_dir / name)
        print(f"{out_dir / name}：{Path(batch[0]).name} .. {Path(batch[-1]).name}")


def cmd_grid(args):
    """每条线画一条网格并标原图坐标；相邻线放不下标号时隔几条线标一次，--scale 放大局部。"""
    image = open_image(args.image)
    left = top = 0
    if args.crop:
        left, top, right, bottom = parse_rect(args.crop, "--crop")
        image = image.crop((left, top, right, bottom))
    if args.scale != 1:
        image = image.resize((round(image.width * args.scale), round(image.height * args.scale)), RESAMPLE)
    spacing = args.step * args.scale
    label_every = max(1, math.ceil(48 / spacing))
    size = max(10, min(round(13 * args.scale), round(spacing * label_every) - 8))
    margin = max(46, round(size * 3.6))
    canvas = Image.new("RGBA", (image.width + margin, image.height + margin), "white")
    canvas.paste(image, (margin, margin))
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw, font = ImageDraw.Draw(overlay), load_font(args.font, size)
    for axis, origin, length in (("x", left, image.width), ("y", top, image.height)):
        for value in range(origin - origin % args.step, origin + math.ceil(length / args.scale) + 1, args.step):
            offset = margin + round((value - origin) * args.scale)
            labeled = value % (args.step * label_every) == 0
            color = (*GRID, 170 if labeled else 90)
            if axis == "x":
                draw.line([(offset, 0), (offset, canvas.height)], fill=color, width=1)
            else:
                draw.line([(0, offset), (canvas.width, offset)], fill=color, width=1)
            if labeled:
                position = (offset, margin / 2) if axis == "x" else (margin / 2, offset)
                draw.text(position, str(value), font=font, fill=(*RED, 255), anchor="mm")
    Image.alpha_composite(canvas, overlay).convert("RGB").save(args.out)
    print(f"已生成 {args.out}（{canvas.width}x{canvas.height}，网格间距 {args.step}，每 {label_every} 条线标一次坐标）")


def parse_args(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--font", help="中文字体的 .ttf / .ttc 路径；默认自动查找")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    annotate = commands.add_parser("annotate", parents=[common], help="裁剪、放大、画红框与标号、拼脚注")
    annotate.add_argument("--spec", help="批量生成的 JSON 文件；与单张模式二选一")
    annotate.add_argument("--base", default=".", help="相对路径的起点（默认当前目录）")
    annotate.add_argument("--src", help="单张模式：原图路径")
    annotate.add_argument("--crop", help="裁剪范围 x0,y0,x1,y1（原图像素）；默认整图")
    annotate.add_argument("--box", action="append", default=[], help="红框 x0,y0,x1,y1（原图像素），可重复")
    annotate.add_argument("--note", action="append", default=[], help="脚注一行，可重复")
    annotate.add_argument("--out", help="单张模式：输出路径")
    annotate.add_argument("--scale", type=float, help="放大倍数（默认 1.5）")
    annotate.add_argument("--note-size", type=int, help="脚注字号（默认随放大倍数）")
    annotate.add_argument("--line-width", type=int, help="红框线宽（默认随放大倍数）")

    sheet = commands.add_parser("sheet", parents=[common], help="把目录里的截图拼成缩略图索引")
    sheet.add_argument("src_dir", help="截图目录（只取第一层）")
    sheet.add_argument("--out-dir", help="输出目录（默认 <src_dir>/_sheets）")
    sheet.add_argument("--glob", default="*.png", help="文件名通配（默认 *.png）")
    sheet.add_argument("--cols", type=int, default=3, help="每张索引图的列数（默认 3）")
    sheet.add_argument("--thumb", type=int, default=380, help="缩略图宽度像素（默认 380）")
    sheet.add_argument("--per-sheet", type=int, default=18, help="每张索引图放几张截图（默认 18）")

    grid = commands.add_parser("grid", parents=[common], help="给截图叠坐标网格")
    grid.add_argument("image", help="原图路径")
    grid.add_argument("--out", required=True, help="输出路径")
    grid.add_argument("--step", type=int, default=50, help="网格间距像素（默认 50）")
    grid.add_argument("--crop", help="只看局部：x0,y0,x1,y1（原图像素），刻度仍标原图坐标")
    grid.add_argument("--scale", type=float, default=1, help="局部放大倍数（默认 1；读小字时用 2）")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    {"annotate": cmd_annotate, "sheet": cmd_sheet, "grid": cmd_grid}[args.command](args)


if __name__ == "__main__":
    main()
