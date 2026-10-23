# -*- coding: utf-8 -*-
"""画出 app 图标（**零依赖**，只用标准库）→ app.ico / favicon.ico / engnet-icon.svg / apple-touch-icon。

## 为什么不用 Pillow

`gen_assets.py` 当初就没装 Pillow（打包脚本不能带只在打包机上有的重依赖），这里的理由
更硬：图标是**长期资产**，两年后要改一个圆角半径时，得能拿任何一台装了 Python 的机器
重跑一遍，而不是先折腾 `pip install`。所以圆角方块、四瓣、圆点全部用扫描线填充 +
8 倍超采样自己画，PNG 编码借 `gen_assets.encode_png`（同一份实现，两个工具出同样的字节）。

## 这一版长什么样（V11.119，用户拍板的 F-s）

    ┌──────────────┐   · 蓝色圆角方块：inset 18 / 圆角 46（画布 256）→ 方块 220×220
    │  ✿ 白四瓣     │   · 四瓣缩到 0.92（bbox 158px），尖角离对角边界还有 24px
    │   含蓝圆点    │   · 右上一瓣里一个蓝点（r 26px）
    └──────────────┘

`F-s` 是量出来的：原案（F0）10 个尺寸里 16px 的蓝色占比 **73%** —— 方块显得空；把方块
从 240 缩到 220、四瓣从 0.78 放到 0.92 之后降到 **47%**，而 32/16px 仍然是「一整块蓝」，
不是描边框那种只剩 34% 实心、在任务栏里碎成小环（同批对比过的 B/B2 就是这样被否掉的）。

## 为什么七个尺寸同一个颜色

老图标 16/24 用深一档的 `#2E6FD0`，因为**细线**在小尺寸会被抗锯齿洗淡。这一版是实心块，
没有会掉色的细线；再分两个色号，任务栏（32）和开始菜单（48）就会像两个应用。

## 用法

    python build/windows/make_icon.py            # 写四个文件（覆盖）
    python build/windows/make_icon.py --check    # 只比对，不写（守卫用）

`--check` 是字节级比对：几何改过却忘了重跑，`tests/check_icon.py` 会当场红。
"""

from __future__ import print_function

import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))     # build/windows → 仓库根
MSIX_DIR = os.path.join(HERE, 'msix')
if MSIX_DIR not in sys.path:
    sys.path.insert(0, MSIX_DIR)

import gen_assets                                   # noqa: E402  （PNG 编解码复用同一份）

# --- 几何（全部是 256 画布上的 px）-----------------------------------------
CANVAS = 256
INSET = 18          # 方块到画布边
RADIUS = 46         # 方块的圆角
GLYPH = 0.92        # 四瓣 bbox = 172 × GLYPH
TIPS = 228.0        # 瓣尖到中心的距离（path 空间单位）
HALF = 161.2        # 四瓣 bbox 的半宽（path 空间单位）
DOT = (75.4, -75.4, 53.0)   # 圆点：中心 x / y / 半径（path 空间单位）

BLUE = (78, 155, 240)       # #4E9BF0
WHITE = (255, 255, 255)

SIZES = (16, 24, 32, 48, 64, 128, 256)

ICO = os.path.join(HERE, 'app.ico')
FAVICON = os.path.join(ROOT, 'frontend', 'vue_latest', 'favicon.ico')
SVG = os.path.join(ROOT, 'frontend', 'vue_latest', 'img', 'engnet-icon.svg')
TOUCH = os.path.join(ROOT, 'frontend', 'vue_latest', 'img', 'apple-touch-icon-180.png')


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

def _bezier(p0, p1, p2, p3, n=26):
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1 - t
        out.append((u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0],
                    u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]))
    return out


def petal_path():
    """一片瓣（尖朝上）：与原 SVG 的 `M0 -228 C66.1 -152.8 85.5 -75.2 0 0 C…` 同一条。"""
    return ([(0.0, -TIPS)]
            + _bezier((0.0, -TIPS), (66.1, -152.8), (85.5, -75.2), (0.0, 0.0))[1:]
            + _bezier((0.0, 0.0), (-85.5, -75.2), (-66.1, -152.8), (0.0, -TIPS))[1:])


def rotate(pts, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(x*ca - y*sa, x*sa + y*ca) for x, y in pts]


def rounded_rect_polygon(inset, radius, size, seg=20):
    """圆角方块轮廓（顺时针）。`radius=0` 时退化成正方形。"""
    x0 = y0 = float(inset)
    x1 = y1 = float(size - inset)
    r = float(radius)
    if r <= 0:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    pts = []
    corners = ((x1 - r, y0 + r, -90, 0), (x1 - r, y1 - r, 0, 90),
               (x0 + r, y1 - r, 90, 180), (x0 + r, y0 + r, 180, 270))
    for cx, cy, a0, a1 in corners:
        for i in range(seg + 1):
            a = math.radians(a0 + (a1 - a0) * i / float(seg))
            pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
    return pts


def circle_polygon(cx, cy, r, seg=96):
    return [(cx + r*math.cos(2*math.pi*i/seg), cy + r*math.sin(2*math.pi*i/seg))
            for i in range(seg)]


# ---------------------------------------------------------------------------
# 光栅化（扫描线 + 超采样）
# ---------------------------------------------------------------------------

def fill_polygon(mask, w, poly):
    """偶奇规则填进 0/1 掩码。整段赋值（`b'\\x01' * n`）是为了别在 Python 里逐像素循环。"""
    n = len(poly)
    h = len(mask) // w
    for y in range(h):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) / (y2 - y1) * (x2 - x1))
        if not xs:
            continue
        xs.sort()
        base = y * w
        for k in range(0, len(xs) - 1, 2):
            ia = max(0, int(math.ceil(xs[k] - 0.5)))
            ib = min(w - 1, int(math.floor(xs[k + 1] - 0.5)))
            if ib >= ia:
                mask[base + ia:base + ib + 1] = b'\x01' * (ib - ia + 1)


def downscale(mask, w, size, ss):
    """0/1 掩码 → 每像素覆盖率（0..255）。"""
    out = bytearray(size * size)
    inv = 255.0 / (ss * ss)
    for dy in range(size):
        row0 = dy * ss * w
        for dx in range(size):
            x0 = dx * ss
            hit = 0
            for sy in range(ss):
                o = row0 + sy * w + x0
                hit += sum(mask[o:o + ss])
            out[dy * size + dx] = int(hit * inv + 0.5)
    return out


def render(size, inset=INSET, radius=RADIUS, glyph=GLYPH):
    """→ (w, h, bytearray RGBA)。"""
    ss = 8 if size <= 64 else 4
    big = size * ss
    k = big / float(CANVAS)           # 256 空间 → 超采样像素
    tile = bytearray(big * big)
    fill_polygon(tile, big, rounded_rect_polygon(inset * k, radius * k, big))

    s = (172.0 * glyph / 2.0 / HALF) * k      # path 单位 → 超采样像素
    cx = cy = big / 2.0
    petals = bytearray(big * big)
    for ang in (45, 135, 225, 315):
        fill_polygon(petals, big, [(x * s + cx, y * s + cy)
                                   for x, y in rotate(petal_path(), ang)])

    dot = bytearray(big * big)
    fill_polygon(dot, big, circle_polygon(cx + DOT[0] * s, cy + DOT[1] * s, DOT[2] * s))

    a_tile = downscale(tile, big, size, ss)
    a_petal = downscale(petals, big, size, ss)
    a_dot = downscale(dot, big, size, ss)

    out = bytearray(size * size * 4)
    for i in range(size * size):
        a = a_tile[i]
        if a == 0:
            continue                          # 透明像素保持 (0,0,0,0)
        # 白瓣盖在蓝底上，蓝点再从白瓣里挖掉
        w = a_petal[i] * (255 - a_dot[i]) // 255
        j = i * 4
        out[j] = (BLUE[0] * (255 - w) + WHITE[0] * w) // 255
        out[j + 1] = (BLUE[1] * (255 - w) + WHITE[1] * w) // 255
        out[j + 2] = (BLUE[2] * (255 - w) + WHITE[2] * w) // 255
        out[j + 3] = a
    return size, size, out


# ---------------------------------------------------------------------------
# 写文件
# ---------------------------------------------------------------------------

def _bmp_frame(size, rgba):
    """一帧 32bpp BMP（自下而上）+ AND 掩码 —— 与老 app.ico 的帧格式一致。"""
    hdr = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0,
                      size * size * 4, 0, 0, 0, 0)
    px = bytearray(size * size * 4)
    for y in range(size):
        sy = size - 1 - y
        for x in range(size):
            i = (y * size + x) * 4
            j = (sy * size + x) * 4
            px[j] = rgba[i + 2]          # B
            px[j + 1] = rgba[i + 1]      # G
            px[j + 2] = rgba[i]          # R
            px[j + 3] = rgba[i + 3]      # A
    row_bytes = ((size + 31) // 32) * 4
    and_mask = bytearray(row_bytes * size)
    for y in range(size):
        sy = size - 1 - y
        for x in range(size):
            if rgba[(y * size + x) * 4 + 3] == 0:
                and_mask[sy * row_bytes + (x >> 3)] |= (0x80 >> (x & 7))
    return hdr + bytes(px) + bytes(and_mask)


def ico_bytes(sizes=SIZES):
    frames = []
    for size in sizes:
        w, h, rgba = render(size)
        frames.append((size, _bmp_frame(w, rgba)))
    head = struct.pack('<HHH', 0, 1, len(frames))
    entries = b''
    offset = len(head) + 16 * len(frames)
    body = b''
    for size, data in frames:
        b = 0 if size >= 256 else size          # 字段只有 1 字节，256 写 0
        entries += struct.pack('<BBBBHHII', b, b, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data
    return head + entries + body


def svg_text():
    s = 172.0 * GLYPH / 2.0 / HALF
    d = ('M0 -228.0C66.1 -152.8 85.5 -75.2 0 0'
         'C-85.5 -75.2 -66.1 -152.8 0 -228.0Z')
    pet = ''.join('<path d="%s" fill="#FFFFFF" transform="rotate(%d)"/>' % (d, a)
                  for a in (45, 135, 225, 315))
    return (
        '<svg viewBox="0 0 %d %d" width="100%%" xmlns="http://www.w3.org/2000/svg"'
        ' role="img"><title>EngNet</title>'
        '<desc>蓝色圆角方块（圆角 46 / 方块 220），里面是白色四瓣，右上一瓣内嵌蓝色圆点。</desc>'
        '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="#%02X%02X%02X"/>'
        '<g transform="translate(%d,%d) scale(%.6f)">%s'
        '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#%02X%02X%02X"/></g></svg>'
        % (CANVAS, CANVAS,
           INSET, INSET, CANVAS - 2 * INSET, CANVAS - 2 * INSET, RADIUS,
           BLUE[0], BLUE[1], BLUE[2],
           CANVAS // 2, CANVAS // 2, s, pet,
           DOT[0], DOT[1], DOT[2], BLUE[0], BLUE[1], BLUE[2]))


def touch_png():
    """180×180 的 apple-touch-icon：**满版不透明**。

    iOS 会自己套一层圆角遮罩；这里再画圆角就是「圆角套圆角」，四个角会露出两层边。
    """
    w, h, rgba = render(180, inset=0, radius=0)
    return gen_assets.encode_png(w, h, rgba)


def artifacts():
    """→ [(路径, bytes)]：四个产物在内存里的样子（`--check` 与写入共用）。"""
    ico = ico_bytes()
    return [(ICO, ico), (FAVICON, ico), (SVG, svg_text().encode('utf-8')),
            (TOUCH, touch_png())]


def write_all():
    for path, data in artifacts():
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(path, 'wb') as fp:
            fp.write(data)
        print('  %-46s %8d 字节' % (os.path.relpath(path, ROOT), len(data)))
    return 0


def check_all():
    bad = []
    for path, want in artifacts():
        rel = os.path.relpath(path, ROOT)
        if not os.path.isfile(path):
            bad.append('%s 不存在' % rel)
            continue
        with open(path, 'rb') as fp:
            got = fp.read()
        if got != want:
            bad.append('%s 与 make_icon.py 现算的结果不同（%d vs %d 字节）'
                       % (rel, len(got), len(want)))
    return (not bad), bad


def main(argv):
    if '--check' in argv:
        ok, bad = check_all()
        for line in bad:
            print('  ✗ %s' % line)
        print('图标产物与几何一致' if ok else '图标产物过期（跑 make_icon.py 重新生成）')
        return 0 if ok else 1
    print('按 V11.119 的几何重画图标：')
    return write_all()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
