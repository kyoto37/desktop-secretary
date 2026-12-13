# -*- coding: utf-8 -*-
"""도토리 비서 '도토'의 그림. 그림 파일 없이 코드로 직접 그린다(이 프로그램을 위해 새로 만든 캐릭터).
작은 캔버스(40x46)에 그린 뒤 정수 배로 키워 도트 그림처럼 보이게 한다."""
from PIL import Image, ImageDraw, ImageOps

W, H = 40, 46
KEY = (255, 0, 254)          # 창에서 투명하게 뚫리는 색. 그림에는 쓰지 않는다.
KEY_HEX = "#ff00fe"

OUT = (62, 42, 26)           # 외곽선
NUT = (232, 188, 120)        # 몸통
SHADE = (208, 158, 92)       # 몸통 그늘
CAP = (122, 74, 42)          # 깍정이(모자)
CAP2 = (150, 98, 58)
CAPDOT = (172, 120, 76)
STEM = (90, 58, 34)
LEAF = (109, 181, 106)
LEAFD = (64, 128, 74)
TIE = (47, 158, 151)         # 나비넥타이
TIED = (28, 108, 104)
CHEEK = (242, 154, 142)
WHITE = (255, 255, 255)
PAPER = (246, 241, 228)
LINE = (150, 150, 150)
RED = (220, 70, 60)
MOUTH = (160, 62, 52)
ZCOL = (90, 120, 190)

POSES = ("idle", "walk", "happy", "drag", "work", "sleep", "alert")


def _body(pose, frame, blink):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    b = 0                      # 몸이 아래로 내려가는 정도
    feet = [(0, 0), (0, 0)]    # 왼발·오른발의 (x, y) 이동
    arms, eyes, mouth = "down", "open", "smile"

    if pose == "idle":
        b = frame % 2
    elif pose == "walk":
        b = frame % 2
        feet = [[(-2, 0), (2, -2)], [(0, 0), (0, 0)], [(2, -2), (-2, 0)], [(0, 0), (0, 0)]][frame % 4]
    elif pose == "happy":
        arms, eyes, mouth = "up", "happy", "open"
        feet = [(-1, 0), (1, 0)]
    elif pose == "drag":
        arms, eyes, mouth = "up", "wide", "o"
        feet = [(-1, 1), (1, 1)] if frame % 2 else [(1, 1), (-1, 1)]
    elif pose == "work":
        arms, eyes = "clip", "down"
    elif pose == "sleep":
        b, eyes, mouth = 2, "closed", "none"
        feet = [(-3, 0), (3, 0)]
    elif pose == "alert":
        b = frame % 2
        arms, eyes, mouth = "wave", "wide", "o"
    if blink and eyes == "open":
        eyes = "closed"

    # 발
    for (dx, dy), x in zip(feet, (13, 22)):
        d.rectangle((x + dx, 42 + dy, x + 4 + dx, 44 + dy), fill=CAP, outline=OUT)

    # 몸통(도토리 알)
    d.ellipse((8, 16 + b, 31, 41 + b), fill=SHADE, outline=OUT)
    d.ellipse((10, 18 + b, 27, 37 + b), fill=NUT)

    # 깍정이(모자)와 꼭지, 잎
    d.pieslice((6, 7 + b, 33, 27 + b), 180, 360, fill=CAP, outline=OUT)
    d.rounded_rectangle((5, 16 + b, 34, 19 + b), radius=1, fill=CAP2, outline=OUT)
    for x, y in ((12, 13), (16, 11), (20, 13), (24, 11), (28, 13), (14, 15), (18, 15), (22, 15), (26, 15), (20, 9)):
        d.point((x, y + b), fill=CAPDOT)
    d.line((20, 7 + b, 22, 3 + b), fill=STEM, width=2)
    d.polygon([(22, 4 + b), (27, 2 + b), (28, 5 + b), (24, 6 + b)], fill=LEAF, outline=LEAFD)

    # 얼굴 (오른쪽을 보는 기준으로 1칸 치우침)
    ey = 24 + b
    for x in (16, 25):
        if eyes == "open":
            d.rectangle((x, ey, x + 1, ey + 2), fill=OUT)
            d.point((x, ey), fill=WHITE)
        elif eyes == "closed":
            d.line((x - 1, ey + 1, x + 2, ey + 1), fill=OUT)
        elif eyes == "happy":
            d.point([(x - 1, ey + 1), (x, ey), (x + 1, ey), (x + 2, ey + 1)], fill=OUT)
        elif eyes == "wide":
            d.rectangle((x - 1, ey - 1, x + 2, ey + 2), fill=WHITE, outline=OUT)
            d.rectangle((x, ey, x + 1, ey + 1), fill=OUT)
        elif eyes == "down":
            d.rectangle((x, ey + 1, x + 1, ey + 2), fill=OUT)
    d.rectangle((12, ey + 4, 13, ey + 5), fill=CHEEK)
    d.rectangle((28, ey + 4, 29, ey + 5), fill=CHEEK)
    mx, my = 20, ey + 5
    if mouth == "smile":
        d.point([(mx - 1, my), (mx, my + 1), (mx + 1, my + 1), (mx + 2, my)], fill=OUT)
    elif mouth == "open":
        d.rectangle((mx - 1, my, mx + 2, my + 2), fill=MOUTH, outline=OUT)
    elif mouth == "o":
        d.rectangle((mx, my, mx + 1, my + 1), fill=OUT)

    # 나비넥타이
    ty = 35 + b
    d.polygon([(17, ty - 2), (17, ty + 2), (20, ty)], fill=TIE, outline=TIED)
    d.polygon([(25, ty - 2), (25, ty + 2), (22, ty)], fill=TIE, outline=TIED)
    d.rectangle((20, ty - 1, 22, ty + 1), fill=TIED)

    # 팔
    def arm(box):
        d.ellipse(box, fill=SHADE, outline=OUT)

    if arms == "down":
        arm((6, 28 + b, 9, 34 + b)); arm((30, 28 + b, 33, 34 + b))
    elif arms == "up":
        arm((4, 19 + b, 8, 25 + b)); arm((31, 19 + b, 35, 25 + b))
    elif arms == "wave":
        up = 2 * (frame % 2)
        arm((6, 28 + b, 9, 34 + b)); arm((31, 20 + b - up, 35, 26 + b - up))
    elif arms == "clip":
        d.rectangle((21, 29, 32, 40), fill=PAPER, outline=OUT)      # 서류판
        d.rectangle((24, 28, 29, 30), fill=TIE, outline=TIED)
        for i, y in enumerate((33, 35, 37)):
            x2 = 30 if i < 2 else (26 + 2 * (frame % 3))             # 마지막 줄을 쓰는 중
            d.line((23, y, x2, y), fill=LINE)
        arm((17, 33, 21, 38))
        d.line((33, 27 - frame % 2, 30, 34 - frame % 2), fill=RED, width=1)   # 연필
        arm((31, 31 - frame % 2, 35, 36 - frame % 2))
    return im


def _extras(im, pose, frame):
    d = ImageDraw.Draw(im)
    if pose == "sleep":
        for x, y, n in ((31, 9, 4), (36, 3, 3)):
            y -= frame % 2
            d.line((x, y, x + n - 1, y), fill=ZCOL)
            d.line((x + n - 1, y, x, y + n - 1), fill=ZCOL)
            d.line((x, y + n - 1, x + n - 1, y + n - 1), fill=ZCOL)
    elif pose == "alert":
        y = frame % 2
        d.rectangle((36, 1 + y, 37, 7 + y), fill=RED)
        d.rectangle((36, 9 + y, 37, 10 + y), fill=RED)


NAME = "도토"
LABEL = "도토 (도토리 비서)"
FRAME_SECS = {"walk": 0.16, "idle": 0.6, "work": 0.28, "sleep": 0.9, "alert": 0.25, "drag": 0.2}


def frames_of(pose):
    return {"idle": 2, "walk": 4, "happy": 1, "drag": 2, "work": 6, "sleep": 2, "alert": 2}[pose]


def key(pose, t, blink, left):
    """지금 보여 줄 그림을 가리키는 값. 같은 값이면 같은 그림이다."""
    frame = int(t / FRAME_SECS.get(pose, 0.3)) % frames_of(pose)
    return (pose, frame, bool(blink), bool(left))


def draw(k, w, h):
    """투명 바탕의 RGBA 그림(w x h)."""
    pose, frame, blink, left = k
    im = _body(pose, frame, blink)
    if left:
        im = ImageOps.mirror(im)
    _extras(im, pose, frame)
    return im.resize((w, h), Image.NEAREST)


def top(w, h):
    """그림이 시작되는 높이(말풍선을 그 위에 놓는다)."""
    return h // H


if __name__ == "__main__":      # 확인용: 모든 자세를 한 장에 그려 저장한다
    import sys
    s = 5
    sheet = Image.new("RGB", (W * s * 7, H * s * 2), (235, 238, 242))
    for i, p in enumerate(POSES):
        for j in range(2):
            im = _body(p, j, False)
            if j:
                im = ImageOps.mirror(im)
            _extras(im, p, j)
            im = im.resize((W * s, H * s), Image.NEAREST)
            sheet.paste(im, (i * W * s, j * H * s), im)
    sheet.save(sys.argv[1])
