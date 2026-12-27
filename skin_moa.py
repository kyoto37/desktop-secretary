# -*- coding: utf-8 -*-
"""모아: 바닥을 딛고 서서 걷는 캐릭터. numpy와 cv2가 있어야 한다.
움직임은 미리 그려 둔 장면(캐릭터 그림/moa.npy)을 이어서 보여 준다. 모든 동작은 '평소'의 첫 모습을 거쳐 바뀐다.
장면은 발바닥(잘 때는 몸)이 창의 맨 아랫줄에 오도록 맞춰져 있다. 들어 올려질 때 말고는 바닥에서 뜨지 않는다."""
import collections
import json
import math
import os
import random

import cv2
import numpy as np

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "캐릭터 그림", "moa.npy")
WANT = {"hover": "idle", "idle": "idle", "walk": "walk", "happy": "happy", "work": "work", "alert": "alert", "drag": "drag", "sleep": "sleep"}
BLINK = {"idle": 0.75, "work": 0.6, "alert": 0.3, "drag": 0.4}      # 한 바퀴 도는 동안 눈을 깜빡일 확률
SPEED = 0.34                                                       # 걷는 빠르기(1초에 창 너비의 몇 배). 한 걸음 폭과 맞춘 값
KEEP = 260                                                         # 풀어 둔 장면을 기억하는 수


def ground(im):
    """맨 아랫줄이 비어 있으면 그만큼 그림을 내린다. 어떤 크기에서도 바닥에서 뜨지 않게 하는 마지막 안전장치."""
    if im[-1, :, 3].max() >= 128:
        return im
    rows = np.flatnonzero(im[..., 3].max(axis=1) >= 128)
    gap = im.shape[0] - 1 - int(rows[-1]) if len(rows) else 0
    if gap <= 0:
        return im
    out = np.zeros_like(im)
    out[gap:] = im[:-gap]
    return out


class Moa:
    LIVE = True
    HOVER = False
    ROLLS = False
    GROUNDED = True          # 비서가 창을 띄우거나 튀기지 않는다. 걷는 거리는 아래 walk가 발걸음에 맞춰 정한다
    NAME = LABEL = "모아"
    HAPPY = 3.4              # 기뻐하는 시간(초)
    ALERT = 3.4              # 종을 흔드는 시간(초)

    def __init__(self):
        self.data = None
        self.frames = collections.OrderedDict()
        self.cur, self.s, self.t, self.last = "idle", 1.0, 0.0, 0.0      # 동작, 들어간 정도(0~1), 한 바퀴 안의 자리(0~1), 앞 시각
        self.want, self.dir, self.blink = "idle", "R", False
        self.foot, self.left, self.speed = "5", 0.0, 0.0                 # 어느 발에서 시작했나, 남은 거리(걸음 폭의 배수), 빠르기
        self.shown = None

    # ---------------------------------------------------------------- 장면
    def load(self):
        a = np.load(PATH, mmap_mode="r")
        n = int.from_bytes(a[:4].tobytes(), "little")
        self.meta = json.loads(a[4:4 + n].tobytes().decode())
        self.data, self.base = a, 4 + n
        self.clips = self.meta["clips"]

    def picture(self, i, w, h, grounded):
        key = (i, w, h, grounded)
        out = self.frames.get(key)
        if out is not None:
            self.frames.move_to_end(key)
            return out
        a, b = self.meta["off"][i:i + 2]
        im = cv2.imdecode(np.asarray(self.data[self.base + a:self.base + b]), cv2.IMREAD_UNCHANGED)
        im[..., :3] = cv2.multiply(im[..., :3], cv2.merge([im[..., 3]] * 3), scale=1 / 255)      # 투명도를 먼저 곱해야 가장자리에 테가 안 생긴다
        if im.shape[:2] != (h, w):
            im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA if w < im.shape[1] else cv2.INTER_LINEAR)
        out = (ground(im) if grounded else im).tobytes()
        self.frames[key] = out
        if len(self.frames) > KEEP:
            self.frames.popitem(last=False)
        return out

    def index(self):
        """지금 보여 줄 장면의 번호."""
        if self.cur == "walk":
            if self.s < 1:
                c = self.clips[f"walk.{self.dir}{self.foot}.into"]
                return self.pick(c, self.s)
            c = self.clips[f"walk.{self.dir}0.loop"]
            return c["start"] + round(self.t * c["n"]) % c["n"]
        if self.s < 1:
            return self.pick(self.clips[self.cur + ".into"], self.s)
        c = self.clips[self.cur + ".loop"]
        k = int(self.t * c["n"] + 1e-6) % c["n"]
        b = self.clips.get(self.cur + ".blink")
        if self.blink and b and b["first"] <= k < b["first"] + b["n"]:
            return b["start"] + k - b["first"]
        return c["start"] + k

    def pick(self, c, s):
        k = round(s * (c["n"] + 1))
        if k <= 0:
            return self.clips["idle.loop"]["start"]
        if k > c["n"]:
            return self.clips[self.cur + ".loop"]["start"] if self.cur != "walk" else \
                self.clips[f"walk.{self.dir}0.loop"]["start"] + (self.clips["walk.R0.loop"]["n"] // 2 if self.foot == "5" else 0)
        return c["start"] + k - 1

    # ---------------------------------------------------------------- 시간
    def step(self, want, dt):
        self.want = want
        rush = want == "drag"
        if self.cur == "idle" and want != "idle" and self.rewind(dt, rush):
            self.cur, self.s, self.t = want, 0.0, 0.0
        if self.cur == want:
            self.go(dt)
            return
        if self.cur == "idle":
            return
        if self.s >= 1:                                   # 한 바퀴의 처음(걷기는 두 발이 땅에 닿은 순간)에서만 다른 동작으로 넘어간다
            if self.cur == "walk":
                if rush:                                  # 걷다가 잡히면 창은 손이 옮기므로 걸음만 마저 끝낸다
                    self.advance(3.0 * dt)
                if not self.planted():
                    return
                self.foot = "5" if abs(self.t - 0.5) < 0.25 else "0"
            elif not self.rewind(dt, rush):
                return
        secs = self.length() * (0.4 if rush else 0.8)
        self.s = min(self.s, 1.0) - dt / secs
        if self.s <= 0:
            self.cur, self.s, self.t, self.blink = "idle", 1.0, 0.0, False

    def length(self):
        return self.clips[f"walk.{self.dir}0.into" if self.cur == "walk" else self.cur + ".into"]["dt"]

    def go(self, dt):
        if self.s < 1:
            self.s = min(1.0, self.s + dt / self.length())
            if self.s >= 1:
                self.t = (0.5 if self.foot == "5" else 0.0) if self.cur == "walk" else 0.0
            return
        if self.cur != "walk":
            self.t += dt / self.clips[self.cur + ".loop"]["cycle"]
            if self.t >= 1:
                self.t %= 1
                self.blink = random.random() < BLINK.get(self.cur, 0)

    def rewind(self, dt, rush):
        """한 바퀴의 처음으로 가까운 쪽을 따라 빠르게 돌아간다. 다 왔으면 True."""
        self.blink = False
        d = dt / (0.12 if rush else 0.35)
        if self.t <= 0.5:
            self.t = max(0.0, self.t - d)
        else:
            self.t += d
            if self.t >= 1:
                self.t = 0.0
        return self.t == 0

    # ---------------------------------------------------------------- 걷기
    def planted(self):
        return min(self.t, abs(self.t - 0.5), 1 - self.t) < 1e-6

    def advance(self, d):
        """걸음을 d(걸음 폭의 배수)만큼 나아가되 두 발이 닿는 순간을 넘지 않는다. 실제로 간 만큼을 돌려준다."""
        goal = 0.5 if self.t < 0.5 - 1e-9 else 1.0
        if self.planted() and self.cur != "walk":
            return 0.0
        d = min(d, goal - self.t) if not self.planted() else 0.0
        self.t += d
        if goal - self.t < 1e-6:
            self.t = goal % 1.0
        return d

    def walk(self, dist, dt, w):
        """dist(화면 점)만큼 떨어진 곳으로 걷는다. (이번에 창을 옮길 거리, 다 왔는지)를 돌려준다."""
        if self.data is None:
            self.load()
        unit = self.meta["stride"] * w                     # 두 걸음에 가는 거리
        if self.cur != "walk":
            self.dir = "L" if dist < 0 else "R"
            self.left = math.floor(abs(dist) / unit * 2 + 1e-6) / 2     # 걸음 수가 딱 떨어지게 한다
            self.speed, self.foot = 0.0, "5"
            return 0.0, self.left <= 0
        if self.s < 1 or self.want != "walk":              # 옆으로 다 돌아선 뒤에 나아간다
            return 0.0, False
        top = SPEED / self.meta["stride"]                  # 1초에 몇 바퀴
        self.speed = min(top, self.speed + top * 3 * dt, max(top * 0.45, math.sqrt(2 * top * 2.5 * max(self.left, 0))))
        d = min(self.speed * dt, self.left)
        self.t = (self.t + d) % 1.0
        self.left -= d
        done = self.left < 1e-6
        if done:
            self.t = round(self.t * 2) / 2 % 1.0
        return math.copysign(d * unit, 1 if self.dir == "R" else -1), done

    def settle(self, dt, w):
        """걷다가 다른 일이 생기면 떼던 발을 마저 딛는다. 그동안 창을 옮길 거리를 돌려준다."""
        self.left = 0.0
        if self.data is None or self.cur != "walk" or self.s < 1 or self.planted():
            return 0.0
        d = self.advance(SPEED / self.meta["stride"] * 1.4 * dt)
        return math.copysign(d * self.meta["stride"] * w, 1 if self.dir == "R" else -1)

    # ---------------------------------------------------------------- 비서가 부르는 것
    def fps(self, pose):
        if self.cur == "walk" and self.s >= 1:
            return 60                                      # 창이 움직이는 만큼 발도 늘 함께 움직인다
        if self.s < 1 or self.cur != WANT.get(pose, "idle"):
            return 40
        return {"idle": 24, "work": 24, "sleep": 15}.get(self.cur, 30)

    def top(self, w, h):
        return int(h * (0.44 if self.cur == "sleep" else 0.08))

    def frame(self, pose, now, look, roll, speed, w, h, vy=0.0):
        if self.data is None:
            self.load()
        dt = min(0.1, max(0.0, now - self.last))
        self.last = now
        self.step(WANT.get(pose, "idle"), dt)
        return self.picture(self.index(), w, h, WANT.get(pose) != "drag")     # 창이 바닥에 있는 동안은 어떤 장면이든 바닥에 붙인다


if not os.path.exists(PATH):
    raise ImportError("모아 그림이 없다")
SKINS = {"moa": Moa()}
