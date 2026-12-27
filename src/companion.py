"""Motion and release checks for the Windows companion."""

import json
import math
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pymunk

REPO = "kiligsqsq-ctrl/BiDuan-Desktop-Pet"
RELEASES = f"https://github.com/{REPO}/releases"


def newer_release(current, tag):
    match = re.fullmatch(r"[vV]?(\d{1,5}\.\d{1,5}\.\d{1,5})", tag)
    if not match:
        raise ValueError("未知版本号")
    if tuple(map(int, match[1].split("."))) > tuple(map(int, current.split("."))):
        return tag
    return ""


def check_release(current):
    req = Request(
        f"https://api.github.com/repos/{REPO}/releases/latest",
        headers={"User-Agent": "BiDuanPet/" + current},
    )
    try:
        with urlopen(req, timeout=8) as response:
            tag = json.load(response)["tag_name"]
        new = newer_release(current, tag)
        return (f"有新版本 {new}" if new else "已是最新版本"), new
    except HTTPError as error:
        if error.code == 404:
            return "未找到可用的公开发行版", ""
        raise


def velocity(samples, now):
    active = [(t, x, y) for t, x, y in samples if now - t <= 0.13]
    if len(active) < 2 or now - active[-1][0] > 0.07:
        return None
    t, x, y = active[0]
    end, X, Y = active[-1]
    dt = max(0.025, end - t)
    speed = math.hypot(X - x, Y - y) / dt
    if speed < 720:
        return None
    scale = min(1, 2050 / speed) / dt
    return (X - x) * scale, (Y - y) * scale


class Flight:
    def __init__(self, start, speed, bounds):
        self.space = space = pymunk.Space()
        space.gravity = (0, 2400)
        space.damping = 0.64
        space.sleep_time_threshold = 0.14
        x, y = bounds
        self.body = body = pymunk.Body(1, float("inf"))
        body.position = start
        body.velocity = speed
        shape = pymunk.Circle(body, 12)
        shape.elasticity = 0.58
        shape.friction = 0.68
        space.add(body, shape)
        corners = [
            (-12, -12),
            (x + 12, -12),
            (x + 12, y + 12),
            (-12, y + 12),
            (-12, -12),
        ]
        for a, b in zip(corners, corners[1:]):
            edge = pymunk.Segment(space.static_body, a, b, 0)
            edge.elasticity = 1
            edge.friction = 0.69
            space.add(edge)
        self.age = 0
        self.impact = False

    def step(self, seconds):
        self.age += seconds
        count = max(1, math.ceil(seconds * 240))
        for _ in range(count):
            before = self.body.velocity
            self.space.step(seconds / count)
            if (self.body.velocity - before).length > 520:
                self.impact = True
        return tuple(
            map(round, self.body.position)
        ), self.body.is_sleeping or self.age > 4
