# -*- coding: utf-8 -*-
"""말풍선 판, 사용량 고리, 막대 같은 그림을 그리는 곳. 가장자리가 매끄럽게 나오도록 크게 그렸다가 줄인다."""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 4
_FONTS = {}


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


FAMILY = "Malgun Gothic"


def use_font(family):
    """그림 안 글자(고리의 숫자)에 쓸 글꼴. 말풍선 글꼴과 맞춘다."""
    global FAMILY
    FAMILY = family
    _FONTS.clear()


def _font_file(bold):
    dirs = [os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\Fonts"),
            os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    name = FAMILY.replace(" ", "")
    for d in dirs:
        for ext in (".ttf", ".otf"):
            p = os.path.join(d, f"{name}-{'Bold' if bold else 'Regular'}{ext}")
            if os.path.isfile(p):
                return p
    return os.path.join(dirs[1], "malgunbd.ttf" if bold else "malgun.ttf")


def font(px, bold=True):
    key = (int(px), bold)
    if key not in _FONTS:
        try:
            _FONTS[key] = ImageFont.truetype(_font_file(bold), int(px))
        except OSError:
            _FONTS[key] = ImageFont.load_default()
    return _FONTS[key]


def panel(pw, ph, tail_h, tx, m, radius, s, fill, ink, dark):
    """말풍선 판. 둥근 네모 + 캐릭터를 가리키는 동그라미 두 개 + 부드러운 그림자.
    돌려주는 그림의 크기는 (pw + 2m, ph + tail_h + 2m)이고, 판은 (m, m)에서 시작한다."""
    W, H = pw + 2 * m, ph + tail_h + 2 * m
    fill, ink = rgb(fill), rgb(ink)
    edge = mix(fill, ink, 0.22 if dark else 0.16)
    # 둥근 모서리와 꼬리는 원래 해상도로 그리고, 똑같은 가운데 행은 축소 후 복제한다.
    mid = m + radius + 2
    skip = max(0, ph - (2 * radius + 5))
    small_h = ph - skip
    big = Image.new("RGBa", (W * SS, (H - skip) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    lw = max(SS, round(1.1 * s * SS))

    def S(v):
        return v * SS

    d.rounded_rectangle((S(m), S(m), S(m + pw) - 1, S(m + small_h) - 1), radius=S(radius), fill=fill + (255,),
                        outline=edge + (255,), width=lw)
    for r, y in ((5.5 * s, small_h + 7 * s), (3.0 * s, small_h + 15.5 * s)):
        cx, cy = S(m + tx), S(m + y)
        d.ellipse((cx - S(r), cy - S(r), cx + S(r), cy + S(r)), fill=fill + (255,), outline=edge + (255,), width=lw)
    shape = big.reduce(SS).convert("RGBA")
    if skip:
        full = Image.new("RGBA", (W, H))
        full.paste(shape.crop((0, 0, W, mid)), (0, 0))
        stripe = shape.crop((0, mid, W, mid + 1))
        full.paste(stripe.resize((W, skip), Image.NEAREST), (0, mid))
        full.paste(shape.crop((0, mid, W, H - skip)), (0, mid + skip))
        shape = full
    # 그림자: 판 모양을 흐리게 해서 살짝 아래에 깐다
    a = shape.getchannel("A").filter(ImageFilter.GaussianBlur(max(2, m * 0.38)))
    a = a.point(lambda v: int(v * (0.42 if dark else 0.26)))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    sh.putalpha(a)
    out.alpha_composite(sh, (0, max(1, round(3 * s))))
    out.alpha_composite(shape)
    return out


def ring(size, pct, color, track, bg, ink, label=None):
    """사용률 고리. 가운데에 % 숫자를 쓴다. pct가 None이면 빈 고리에 '–'."""
    n = size * SS
    im = Image.new("RGB", (n, n), rgb(bg))
    d = ImageDraw.Draw(im)
    w = round(n * 0.125)
    box = (w / 2 + SS, w / 2 + SS, n - w / 2 - SS, n - w / 2 - SS)
    inner = (box[0] + w, box[1] + w, box[2] - w, box[3] - w)
    d.ellipse(box, fill=rgb(track))             # 굵은 선 대신 원을 채우고 안을 파낸다(선 안에 틈이 생기지 않게)
    if pct is not None and pct > 0:
        p = min(float(pct), 100.0)
        end = -90 + 360 * p / 100
        d.pieslice(box, -90, end, fill=rgb(color))
    d.ellipse(inner, fill=rgb(bg))
    if pct is not None and pct > 0:
        import math
        r = (box[2] - box[0]) / 2 - w / 2 + 0.5
        c = n / 2
        for ang in (-90, end):              # 둥근 끝
            x, y = c + r * math.cos(math.radians(ang)), c + r * math.sin(math.radians(ang))
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=rgb(color))
    text = label if label is not None else ("–" if pct is None else f"{float(pct):.0f}")
    f = font(n * (0.30 if len(text) < 3 else 0.25))
    tb = d.textbbox((0, 0), text, font=f)
    tw = tb[2] - tb[0]
    unit = "" if (pct is None or label is not None) else "%"
    fu = font(n * 0.17)
    uw = d.textlength(unit, font=fu) if unit else 0
    x = (n - tw - uw) / 2 - tb[0]
    y = (n - (tb[3] - tb[1])) / 2 - tb[1]
    d.text((x, y), text, font=f, fill=rgb(ink))
    if unit:
        d.text((x + tw + SS, y + (tb[3] - tb[1]) * 0.42), unit, font=fu, fill=rgb(ink))
    return im.reduce(SS)


def bar(w, h, frac, color, track, bg):
    """끝이 둥근 가로 막대."""
    W, H = w * SS, h * SS
    im = Image.new("RGB", (W, H), rgb(bg))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H / 2, fill=rgb(track))
    f = min(max(float(frac), 0.0), 1.0)
    if f > 0:
        d.rounded_rectangle((0, 0, max(H, W * f) - 1, H - 1), radius=H / 2, fill=rgb(color))
    return im.reduce(SS)


def pill(w, h, fill, bg, edge=None):
    """알약 모양 바탕(버튼·입력 칸)."""
    W, H = w * SS, h * SS
    im = Image.new("RGB", (W, H), rgb(bg))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H / 2, fill=rgb(fill),
                        outline=rgb(edge) if edge else None, width=SS if edge else 0)
    return im.reduce(SS)
