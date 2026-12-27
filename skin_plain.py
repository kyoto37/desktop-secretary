# -*- coding: utf-8 -*-
"""numpy나 cv2를 쓸 수 없을 때만 나오는 단순한 모양. 전용 파이썬(envsync.py)을 받을 때까지 비서가 켜져 있게 한다."""
import math

from PIL import Image, ImageChops, ImageDraw

SS = 3                                    # 이만큼 크게 그린 뒤 줄여 가장자리를 매끄럽게 한다


class Plain:
    HOVER = False
    NAME = LABEL = "비서"
    HAPPY = 2.0

    def fps(self, pose):
        return 12

    def top(self, w, h):
        return int(h - w * 0.72)

    def frame(self, pose, now, look, speed, w, h):
        W, H = w * SS, h * SS
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        breath = math.sin(now * (6 if pose == "happy" else 1.6)) * W * 0.012
        x, y, rx, ry = W / 2, H - W * 0.33, W * 0.34 - breath, W * 0.31 + breath
        d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=(70, 150, 210, 255))
        for side in (-1, 1):
            ex, ey = x + side * W * 0.11 + look[0] * SS / 2, y - W * 0.05 + look[1] * SS / 2
            eh = W * (0.008 if pose == "sleep" or now % 4 < 0.15 else 0.05)
            d.ellipse((ex - W * 0.028, ey - eh, ex + W * 0.028, ey + eh), fill=(255, 255, 255, 255))
        r, g, b, a = im.resize((w, h), Image.LANCZOS).split()
        return Image.merge("RGBA", [ImageChops.multiply(c, a) for c in (b, g, r)] + [a]).tobytes()


SKINS = {"plain": Plain()}
