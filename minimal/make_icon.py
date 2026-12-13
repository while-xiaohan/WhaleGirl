#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成鲸鲸最小安装的多尺寸图标（纯 PIL，无外部依赖）。"""
from PIL import Image, ImageDraw

S = 256
BG_TOP = (36, 82, 128, 255)
BG_BOTTOM = (18, 38, 62, 255)
WHITE = (255, 255, 255, 255)
WAVE = (122, 194, 255, 235)


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def vertical_gradient(size, top, bottom):
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(4))
        d.line([(0, y), (size, y)], fill=c)
    return img


def build():
    base = vertical_gradient(S, BG_TOP, BG_BOTTOM)
    base.putalpha(rounded_mask(S, 56))

    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # 鲸鱼尾鳍（两个上扬的叶片 + 中央躯干）
    d.polygon([(128, 196), (128, 150), (150, 118), (86, 96), (128, 148)], fill=WHITE)
    d.polygon([(128, 196), (128, 150), (106, 118), (170, 96), (128, 148)], fill=WHITE)
    d.ellipse([116, 178, 140, 202], fill=WHITE)

    # 水波
    d.arc([46, 168, 210, 232], 195, 345, fill=WAVE, width=9)
    d.arc([72, 196, 184, 244], 200, 340, fill=WAVE, width=7)

    img = Image.alpha_composite(base, layer)
    return img


def main():
    img = build()
    img.save("whale-256.png")
    img.save(
        "whale.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print("ok: whale.ico", img.size)


if __name__ == "__main__":
    main()
