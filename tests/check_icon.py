# -*- coding: utf-8 -*-
"""图标守卫（V11.119）

图标是**一套四件**：`app.ico`（七帧）→ MSIX 三张 PNG（由 `gen_assets.py` 现算）、
`favicon.ico`、`img/engnet-icon.svg`、`img/apple-touch-icon-180.png`（由 `make_icon.py` 现算）。
少改一件的后果都是**用户能看见**的，而且都不可自愈：

| 段 | 防的是什么 | 真实失败长什么样 |
|---|---|---|
| §1 | app.ico 的帧规格 | 少了 256 帧 → 资源管理器「超大图标」糊成马赛克；某帧 24bpp → 半透明边发黑 |
| §2 | 几何（方块 / 四瓣 / 圆点） | 改半径没重跑 → 装到机器上是旧图标；或方块大过画布被裁掉角 |
| §3 | favicon 与 app.ico 同字节 | 标签页还是旧图标（这个程序的「启动器」没有窗口，任务栏显示的就是标签页图标） |
| §4 | SVG 与常数对得上 | 浏览器用矢量那张，参数漂了就是「地址栏一个样、桌面另一个样」 |
| §5 | apple-touch-icon 满版 | 圆角套圆角：iOS 自己遮罩 + 图里再画一圈圆角，四个角露双层边 |
| §6 | `make_icon.py --check` | 几何改过却忘重跑 → §1~§5 全是旧字节，看着「都对」 |
| §7 | MSIX 资产与 ico 逐像素一致 | 装完磁贴是旧图标（`make_msix.py` 自己也会拦，这里提前到跑守卫时） |
| §8 | 小尺寸可读性（16px 的蓝/实心占比） | 花瓣放大到把方块吃光 → 16px 只剩「白 X + 四个蓝角」，浅色桌面上等于消失 |

§8 不是审美判断，是 V11.119 选型的量化依据（同一套量法，16px 帧）：

- **实心像素占比**（alpha>128 的点）：描边方案 **34%**、F 原案（方块 240）**90%**、F-s **72%**；
- **蓝色占比**（方块占画布的份额）：F 原案 73%→「方块显得空」，F-s **45%**；
  `(220/256)² = 73.8%` 正好是 F-s 的实心占比上限 —— 这个数是几何算出来的，不是拍的。
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, 'build', 'windows'), os.path.join(ROOT, 'build', 'windows', 'msix')):
    if p not in sys.path:
        sys.path.insert(0, p)

import make_icon as MI      # noqa: E402
import gen_assets           # noqa: E402

PASS = 0
FAIL = 0


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  PASS %s' % msg)
    else:
        FAIL += 1
        print('  FAIL %s' % msg)


def _ico_frames(path):
    data = open(path, 'rb').read()
    _, kind, count = struct.unpack('<HHH', data[:6])
    out = []
    for i in range(count):
        off = 6 + 16 * i
        w, h, _c, _r, _p, bpp, size, offset = struct.unpack('<BBBBHHII', data[off:off + 16])
        out.append(((w or 256), (h or 256), bpp, size, offset))
    return kind, out, data


def _rgba(path):
    with open(path, 'rb') as fp:
        return gen_assets.decode_png(fp.read())


def px(rgba, w, x, y):
    i = (y * w + x) * 4
    return tuple(rgba[i:i + 4])


def near(c, want, tol=40):
    return all(abs(c[i] - want[i]) <= tol for i in range(3)) and c[3] > 200


# ---------------------------------------------------------------- §1 帧规格
def s1_frames():
    print('=== §1 app.ico 的帧规格 ===')
    kind, frames, _ = _ico_frames(MI.ICO)
    ok(kind == 1, '§1.1 是 ICO（type=1）')
    ok([f[0] for f in frames] == list(MI.SIZES),
       '§1.2 七帧尺寸齐且升序：%s' % ([f[0] for f in frames],))
    ok(all(f[0] == f[1] for f in frames), '§1.3 每帧都是正方形')
    ok(all(f[2] == 32 for f in frames),
       '§1.4 全部 32bpp（24bpp 没有 alpha 通道，圆角会发黑牙）')
    ok(all(f[3] > 0 and f[4] >= 22 for f in frames), '§1.5 每帧 offset/size 合法')

    # 每个偏移真的指向一帧（BITMAPINFOHEADER 的宽度 == 目录里声明的宽度）
    bad = []
    _, _, data = _ico_frames(MI.ICO)
    for w, h, bpp, size, offset in frames:
        hdr_w = struct.unpack('<i', data[offset + 4:offset + 8])[0]
        if hdr_w != w:
            bad.append((w, hdr_w))
    ok(not bad, '§1.6 每帧的 BITMAPINFOHEADER 宽度与目录一致%s' % ('' if not bad else str(bad)))


# ---------------------------------------------------------------- §2 几何
def s2_geometry():
    print('=== §2 几何（方块 / 四瓣 / 圆点） ===')
    w, h, rgba = MI.render(MI.CANVAS)
    ok((w, h) == (256, 256), '§2.1 主图 256×256')

    ok(px(rgba, w, 2, 2)[3] == 0, '§2.2 画布四角透明（方块的圆角外是空的）')
    ok(near(px(rgba, w, 24, 128), MI.BLUE),
       '§2.3 方块左边缘内侧 (24,128) 是蓝色 #4E9BF0')
    ok(near(px(rgba, w, 128, 236), MI.BLUE) or px(rgba, w, 128, 236)[3] < 255,
       '§2.4 方块下边缘 (128,236) 在方块上（蓝色或抗锯齿过渡）')
    ok(px(rgba, w, 128, 6)[3] == 0,
       '§2.5 画布上边 (128,6) 在方块外（inset=18 → 18px 之前必须是透明的）')

    ok(near(px(rgba, w, 128, 128), MI.WHITE, 20),
       '§2.6 中心是白瓣汇合处（四片瓣的中心是白的）')
    # 右上瓣里的蓝点：中心 (128+37, 128-37) ≈ (165, 91)
    ok(near(px(rgba, w, 165, 91), MI.BLUE),
       '§2.7 右上一瓣里的圆点是蓝的（中心 165,91）')
    ok(near(px(rgba, w, 150, 105), MI.WHITE, 20) or near(px(rgba, w, 145, 110), MI.WHITE, 20),
       '§2.8 圆点左侧仍是白瓣（点不是把瓣整个吃掉）')

    # 四瓣的四个尖角：沿 45° 方向，尖角在 ±79px
    for tag, (x, y) in (('右上', (207, 49)), ('左上', (49, 49)),
                        ('左下', (49, 207)), ('右下', (207, 207))):
        c = px(rgba, w, x, y)
        ok(c[3] > 200, '§2.9 %s 尖角处不透明（尖角落在方块内，没被裁掉）' % tag)

    ok(MI.INSET == 18 and MI.RADIUS == 46 and abs(MI.GLYPH - 0.92) < 1e-9,
       '§2.10 几何常数就是 F-s：inset 18 / 圆角 46 / 四瓣 0.92')


# ---------------------------------------------------------------- §3 favicon
def s3_favicon():
    print('=== §3 favicon 与 app.ico 同字节 ===')
    a = open(MI.ICO, 'rb').read()
    b = open(MI.FAVICON, 'rb').read()
    ok(a == b, '§3.1 favicon.ico 与 app.ico 逐字节相同（七个尺寸同一个色号）')
    kind, frames, _ = _ico_frames(MI.FAVICON)
    ok(len(frames) == 7, '§3.2 favicon 也是七帧')


# ---------------------------------------------------------------- §4 SVG
def s4_svg():
    print('=== §4 矢量页签与常数一致 ===')
    s = open(MI.SVG, encoding='utf-8').read()
    ok('viewBox="0 0 256 256"' in s, '§4.1 viewBox 是 256 画布（不是老的 600）')
    ok('x="18" y="18" width="220" height="220" rx="46"' in s,
       '§4.2 圆角方块参数与 INSET/RADIUS 一致（18 / 220 / 46）')
    ok(s.count('rotate(45)') + s.count('rotate(135)') + s.count('rotate(225)') \
       + s.count('rotate(315)') == 4, '§4.3 四片瓣，四个旋转角')
    ok('cx="75.4" cy="-75.4" r="53.0"' in s, '§4.4 圆点坐标与 DOT 常量一致')
    ok('fill="#4E9BF0"' in s and 'fill="#FFFFFF"' in s, '§4.5 两个颜色就是蓝与白')
    ok('scale(0.490819)' in s, '§4.6 缩放 = 172×0.92/2/161.2，与光栅同一份几何')
    ok('#' + ''.join('%02X' % c for c in MI.BLUE) in s.upper(),
       '§4.7 颜色取自 make_icon.BLUE，不是手抄的十六进制')


# ---------------------------------------------------------------- §5 touch
def s5_touch():
    print('=== §5 apple-touch-icon ===')
    w, h, rgba = _rgba(MI.TOUCH)
    ok((w, h) == (180, 180), '§5.1 是 180×180')
    corners = [px(rgba, w, 1, 1), px(rgba, w, 178, 1), px(rgba, w, 1, 178), px(rgba, w, 178, 178)]
    ok(all(c[3] == 255 for c in corners),
       '§5.2 满版不透明（iOS 自己会遮圆角，这里再画圆角就是圆角套圆角）')
    ok(near(px(rgba, w, 90, 90), MI.WHITE, 20) or near(px(rgba, w, 90, 90), MI.BLUE),
       '§5.3 中间是四瓣（白）或圆点（蓝）')


# ---------------------------------------------------------------- §6 产物新鲜度
def s6_fresh():
    print('=== §6 产物与几何同步 ===')
    ok_all, bad = MI.check_all()
    ok(ok_all, '§6.1 make_icon.py --check 通过（四个产物都是现算应该有的字节）%s'
       % ('' if ok_all else '：' + '；'.join(bad)))
    ok_assets, bad2 = gen_assets.check_all()
    ok(ok_assets, '§6.2 MSIX 三张 PNG 与 app.ico 现算结果逐像素一致%s'
       % ('' if ok_assets else '：' + '；'.join(bad2)))


# ---------------------------------------------------------------- §8 小尺寸
def s8_small():
    print('=== §8 小尺寸可读性（选型依据） ===')
    # 蓝色占比：F-s 实测 45%（F 原案 73% 太挤、花瓣再放大就掉到 40% 以下）
    # 实心占比：(220/256)² = 73.8% 是几何上限，实测 72%；描边方案只有 34%
    for size, lo, hi, what in ((16, 0.38, 0.55, '蓝色占比'), (16, 0.65, 0.80, '实心占比')):
        w, _, rgba = MI.render(size)
        if what == '蓝色占比':
            n = sum(1 for i in range(0, len(rgba), 4)
                    if rgba[i + 3] > 128 and rgba[i] < 150 and rgba[i + 2] > 180)
        else:
            n = sum(1 for i in range(0, len(rgba), 4) if rgba[i + 3] > 128)
        ratio = n / float(size * size)
        ok(lo <= ratio <= hi,
           '§8 %dpx %s %.0f%%（应 %.0f%%~%.0f%%）' % (size, what, ratio * 100, lo * 100, hi * 100))


def main():
    s1_frames()
    s2_geometry()
    s3_favicon()
    s4_svg()
    s5_touch()
    s6_fresh()
    s8_small()
    print('\nPASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
