# -*- coding: utf-8 -*-
"""从 `app.ico` 生成 MSIX 需要的 PNG 资产（**零依赖**，只用标准库）。

## 为什么自己写 PNG 解码/编码

MSIX 清单要的是一组**精确尺寸**的 PNG（44×44 / 150×150 / 50×50），
而仓库里只有 `build/windows/app.ico`。常规做法是 `pip install pillow`，
但那是给「打包脚本」加一个只在打包时才用的重依赖 —— 一旦谁的机器上没装，
`make_msix.py` 就报 ImportError，而**这不是用户能自己修的错误**。

ICO 里已经有我们要的东西（200×200、32bpp BGRA），所以只差三件事：
读 ICO 的一帧 / 缩放 / 写 PNG。三件都能用 `struct` + `zlib` 写完，
顺带还有一个好处：`tests/check_msix.py` 可以直接把「仓库里的 PNG」和
「用 ico 现算出来的像素」逐像素比 —— 换了图标却忘了重新生成资产会当场红，
而不是等装到机器上看到一个旧图标。

## 用法

    python build/windows/msix/gen_assets.py            # 写进 assets/
    python build/windows/msix/gen_assets.py --check    # 只比对，不写（守卫用）
    python build/windows/msix/gen_assets.py --bg       # 只打印主背景色（十六进制）

## 缩放为什么是「面积平均」而不是最近邻

最近邻把 200×200 的圆角/细线直接丢像素，44×44 下会碎成锯齿。
面积平均（box filter）在**预乘 alpha** 上做，半透明边缘才不会发黑。
app.ico 目前是全不透明的，但这条不能靠「现在不透明」—— 换图标是迟早的事。
"""

from __future__ import print_function

import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, 'assets')
ICO = os.path.join(HERE, '..', 'app.ico')

# 清单里引用到的资产 → 边长。改这里必须同时改 AppxManifest.xml.in，
# `tests/check_msix.py` §2 会把两边的集合对齐（多一个少一个都红）。
TARGETS = {
    'Square44x44Logo.png': 44,
    'Square150x150Logo.png': 150,
    'StoreLogo.png': 50,
}


# ---------------------------------------------------------------------------
# ICO 读取
# ---------------------------------------------------------------------------

def _decode_bmp_entry(img, w, h, bpp):
    """32bpp 的 ICO 帧：BITMAPINFOHEADER（40 字节）+ 自下而上的 BGRA。"""
    if bpp != 32:
        raise ValueError('只支持 32bpp 的 ICO 帧，收到 %dbpp' % bpp)
    if len(img) < 40 + w * h * 4:
        raise ValueError('ICO 帧数据不完整（%d 字节，期望 ≥ %d）'
                         % (len(img), 40 + w * h * 4))
    src = img[40:40 + w * h * 4]
    out = bytearray(w * h * 4)
    row = w * 4
    for y in range(h):
        s = (h - 1 - y) * row               # ICO 帧是自下而上存的
        d = y * row
        for x in range(w):
            i = s + x * 4
            j = d + x * 4
            out[j] = src[i + 2]             # R ← BGRA 的 B 位
            out[j + 1] = src[i + 1]         # G
            out[j + 2] = src[i]             # B
            out[j + 3] = src[i + 3]         # A
    return out


def _decode_png_entry(img):
    """现代 ICO 允许直接存一张 PNG（Vista+）。只认 RGBA8 的非隔行 PNG。"""
    w, h, rgba = decode_png(img)
    return w, h, rgba


def load_largest(ico_path=ICO):
    """→ (w, h, bytearray RGBA)：ICO 里**最大**的那一帧。"""
    with open(ico_path, 'rb') as fp:
        data = fp.read()
    reserved, kind, count = struct.unpack('<HHH', data[:6])
    if reserved != 0 or kind != 1:
        raise ValueError('%s 不是 ICO（reserved=%d type=%d）'
                         % (ico_path, reserved, kind))
    best = None
    for i in range(count):
        off = 6 + 16 * i
        w, h, colors, rsv, planes, bpp, size, offset = struct.unpack(
            '<BBBBHHII', data[off:off + 16])
        w = w or 256                        # 0 表示 256（字段只有 1 字节）
        h = h or 256
        if best is None or w * h > best[0] * best[1]:
            best = (w, h, bpp, size, offset)
    if best is None:
        raise ValueError('%s 里没有任何图像帧' % ico_path)
    w, h, bpp, size, offset = best
    img = data[offset:offset + size]
    if img[:8] == b'\x89PNG\r\n\x1a\n':
        return _decode_png_entry(img)
    return w, h, _decode_bmp_entry(img, w, h, bpp)


# ---------------------------------------------------------------------------
# 缩放（预乘 alpha 的面积平均）
# ---------------------------------------------------------------------------

def resize(src, sw, sh, dw, dh):
    """box filter。只缩不放 —— 放大用平均没有意义，宁可让调用方报错。"""
    if dw > sw or dh > sh:
        raise ValueError('不放大：源 %dx%d → 目标 %dx%d' % (sw, sh, dw, dh))
    # 预乘
    premul = bytearray(len(src))
    for i in range(0, len(src), 4):
        a = src[i + 3]
        if a == 255:
            premul[i] = src[i]
            premul[i + 1] = src[i + 1]
            premul[i + 2] = src[i + 2]
        else:
            premul[i] = src[i] * a // 255
            premul[i + 1] = src[i + 1] * a // 255
            premul[i + 2] = src[i + 2] * a // 255
        premul[i + 3] = a

    out = bytearray(dw * dh * 4)
    for dy in range(dh):
        y0 = dy * sh // dh
        y1 = max(y0 + 1, (dy + 1) * sh // dh)
        for dx in range(dw):
            x0 = dx * sw // dw
            x1 = max(x0 + 1, (dx + 1) * sw // dw)
            n = (y1 - y0) * (x1 - x0)
            r = g = b = a = 0
            for y in range(y0, y1):
                base = (y * sw + x0) * 4
                for _x in range(x0, x1):
                    r += premul[base]
                    g += premul[base + 1]
                    b += premul[base + 2]
                    a += premul[base + 3]
                    base += 4
            r //= n
            g //= n
            b //= n
            a //= n
            j = (dy * dw + dx) * 4
            if a == 0:
                out[j] = out[j + 1] = out[j + 2] = out[j + 3] = 0
                continue
            # 反预乘
            out[j] = min(255, r * 255 // a)
            out[j + 1] = min(255, g * 255 // a)
            out[j + 2] = min(255, b * 255 // a)
            out[j + 3] = a
    return out


# ---------------------------------------------------------------------------
# PNG 读写（RGBA8，非隔行，单 IDAT）
# ---------------------------------------------------------------------------

_PNG_SIG = b'\x89PNG\r\n\x1a\n'


def _chunk(tag, payload):
    return (struct.pack('>I', len(payload)) + tag + payload
            + struct.pack('>I', zlib.crc32(tag + payload) & 0xFFFFFFFF))


def encode_png(w, h, rgba):
    """→ bytes。**不含时间戳**，同样的像素永远出同样的字节（可复现构建）。"""
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)                        # filter type None
        raw += rgba[y * stride:(y + 1) * stride]
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)   # 8bit RGBA
    return (_PNG_SIG + _chunk(b'IHDR', ihdr)
            + _chunk(b'IDAT', zlib.compress(bytes(raw), 9))
            + _chunk(b'IEND', b''))


def decode_png(data):
    """解码本模块自己写的 PNG（也够用来看别人做的同规格 PNG）。

    只支持：8bit / RGBA / 非隔行 / 每行 filter 0..4。够覆盖 MSIX 资产的实际情况，
    遇到不支持的组合**明确报错**，不要静默返回一半像素。
    """
    if data[:8] != _PNG_SIG:
        raise ValueError('不是 PNG')
    pos = 8
    w = h = None
    idat = bytearray()
    while pos < len(data):
        (length,) = struct.unpack('>I', data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b'IHDR':
            w, h, depth, color, comp, filt, inter = struct.unpack('>IIBBBBB', payload)
            if (depth, color, inter) != (8, 6, 0):
                raise ValueError('只支持 8bit RGBA 非隔行 PNG（收到 depth=%d '
                                 'color=%d interlace=%d）' % (depth, color, inter))
        elif tag == b'IDAT':
            idat += payload
        elif tag == b'IEND':
            break
    if w is None:
        raise ValueError('PNG 缺 IHDR')
    raw = zlib.decompress(bytes(idat))
    stride = w * 4
    out = bytearray(w * h * 4)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 0:
            pass
        elif f == 1:
            for i in range(4, stride):
                line[i] = (line[i] + line[i - 4]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                left = line[i - 4] if i >= 4 else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - 4] if i >= 4 else 0
                b = prev[i]
                c = prev[i - 4] if i >= 4 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        else:
            raise ValueError('第 %d 行的 PNG filter 不认识：%d' % (y, f))
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, out


# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------

def render(ico_path=ICO):
    """→ {文件名: (w, h, rgba)}：清单要的全部资产，**在内存里**算好。"""
    sw, sh, src = load_largest(ico_path)
    out = {}
    for name, size in sorted(TARGETS.items()):
        out[name] = (size, size, resize(src, sw, sh, size, size))
    return out


def background_hex(ico_path=ICO):
    """瓦片背景色。

    旧做法：直接取左上角像素 —— 因为老图标是一张自带浅底的图，取个近色才不会出现
    色块边框。V11.93 换了透明底的徽记：左上角是 alpha=0 的 (0,0,0)，照老办法会得到
    **#000000**，磁贴上就是一块黑板。所以现在先看透明度：
    角落透明 → 白底（透明图标配白瓦片是 Windows 上最稳的默认值）。
    """
    sw, sh, src = load_largest(ico_path)
    i = 0                                   # 左上角
    if src[i + 3] < 8:
        return '#FFFFFF'
    return '#%02X%02X%02X' % (src[i], src[i + 1], src[i + 2])


def write_all(ico_path=ICO, out_dir=ASSETS):
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    for name, (w, h, rgba) in sorted(render(ico_path).items()):
        path = os.path.join(out_dir, name)
        with open(path, 'wb') as fp:
            fp.write(encode_png(w, h, rgba))
        print('  %-22s %dx%d  %d 字节' % (name, w, h, os.path.getsize(path)))
    return 0


def check_all(ico_path=ICO, out_dir=ASSETS):
    """逐像素比对仓库里的资产 == 用 ico 现算的结果。→ (ok, 说明列表)。"""
    bad = []
    want = render(ico_path)
    for name, (w, h, rgba) in sorted(want.items()):
        path = os.path.join(out_dir, name)
        if not os.path.isfile(path):
            bad.append('%s 不存在' % name)
            continue
        with open(path, 'rb') as fp:
            gw, gh, grgba = decode_png(fp.read())
        if (gw, gh) != (w, h):
            bad.append('%s 尺寸 %dx%d，应为 %dx%d' % (name, gw, gh, w, h))
            continue
        if bytes(grgba) != bytes(rgba):
            diff = sum(1 for i in range(0, len(rgba), 4)
                       if grgba[i:i + 4] != rgba[i:i + 4])
            bad.append('%s 有 %d 个像素与 app.ico 现算结果不同' % (name, diff))
    extra = sorted(set(os.listdir(out_dir)) - set(want)) if os.path.isdir(out_dir) else []
    for name in extra:
        if name.lower().endswith('.png'):
            bad.append('%s 是多余资产（清单没引用，会被打进包里）' % name)
    return (not bad), bad


def main(argv):
    if '--bg' in argv:
        print(background_hex())
        return 0
    if '--check' in argv:
        ok, bad = check_all()
        for line in bad:
            print('  ✗ %s' % line)
        print('资产一致' if ok else '资产不一致（请跑 gen_assets.py 重新生成）')
        return 0 if ok else 1
    print('从 %s 生成 MSIX 资产：' % os.path.normpath(ICO))
    return write_all()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
