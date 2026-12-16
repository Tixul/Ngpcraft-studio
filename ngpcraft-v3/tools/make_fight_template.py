"""Makes the project template "versus fight" (appData/templates/ngpc_fight): everything in it is ours.

    python -m tools.make_fight_template [folder]

Two puppets are drawn by program (capsules between joints, POSES), with their moves, a stage,
the bars, the messages and four scenes: title, choice, fight, result. Run it again after a
change here: the files are always the same for the same source. It is also the test project of
tests/test_fighting.py, and the example to start one's own fighter from."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ngpcraft.fighting import FONT                                              # noqa: E402
from ngpcraft.project import SCHEMA                                             # noqa: E402

TEMPLATES = ROOT.parent / "appData" / "templates"
NAMESPACE = uuid.UUID("3b1d1f0e-6a54-4c7e-8d0b-2f7c90a1e5d4")
CLEAR, BLACK, WHITE = (0x65, 0xFF, 0x00), (0, 0, 0), (255, 255, 255)            # CLEAR: transparent in GB Studio


def uid(*parts):
    return str(uuid.uuid5(NAMESPACE, "/".join(map(str, parts))))


def png(w, h, pixels):
    raw = b"".join(b"\0" + b"".join(bytes(c) for c in pixels[y * w:y * w + w]) for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# ---- the puppets: joints in pixels, from the point between the feet, y up is negative, looking right ----
THIGH, SHIN, ARM, FOREARM = 12, 12, 8, 8


def pose(hip, neck, hand, hand2, foot, foot2, elbows=(1, 1), knees=(1, 1), head=None, toes=(None, None)):
    """hand, foot: the near side ; hand2, foot2: the far side ; elbows, knees: which way they bend."""
    return dict(hip=hip, neck=neck, hands=(hand, hand2), feet=(foot, foot2), elbows=elbows, knees=knees, head=head, toes=toes)


STAND = dict(hip=(-2, -21), neck=(1, -35), hand=(13, -33), hand2=(9, -29), foot=(-9, -3), foot2=(8, -3))


def like(**changes):
    return pose(**{**STAND, **changes})


POSES = {
    "stand1": like(),
    "stand2": like(hip=(-2, -20), neck=(1, -34), hand=(13, -31), hand2=(9, -27)),
    "walk1": like(foot=(-4, -3), foot2=(5, -4), hip=(-1, -22), neck=(2, -36)),
    "walk2": like(foot=(6, -3), foot2=(-8, -4)),
    "squat": like(hip=(-2, -15), neck=(2, -28), hand=(12, -24), hand2=(8, -20), foot=(-8, -3), foot2=(7, -3)),
    "crouch": like(hip=(-4, -11), neck=(1, -24), hand=(12, -22), hand2=(9, -18), foot=(-9, -3), foot2=(7, -3)),
    "jump_up": like(hip=(-1, -26), neck=(1, -41), hand=(10, -42), hand2=(8, -36), foot=(-4, -8), foot2=(5, -14)),
    "jump_top": like(hip=(-1, -25), neck=(3, -38), hand=(11, -32), hand2=(8, -28), foot=(-4, -13), foot2=(6, -15)),
    "jump_down": like(hip=(0, -26), neck=(1, -41), hand=(9, -45), hand2=(-9, -40), foot=(-5, -6), foot2=(6, -9)),
    "ball1": like(hip=(0, -20), neck=(5, -31), hand=(10, -20), hand2=(8, -17), foot=(4, -11), foot2=(8, -13), head=(9, -26)),
    "ball2": like(hip=(2, -31), neck=(-5, -20), hand=(-3, -28), hand2=(0, -30), foot=(-4, -32), foot2=(-6, -36), knees=(-1, -1), head=(-3, -14)),
    "block": like(hip=(-4, -20), neck=(-3, -34), hand=(6, -39), hand2=(8, -31), elbows=(1, 1)),
    "block_low": like(hip=(-5, -11), neck=(-3, -24), hand=(6, -28), hand2=(8, -20), foot=(-9, -3), foot2=(6, -3)),
    "block_air": like(hip=(-2, -25), neck=(-2, -39), hand=(7, -43), hand2=(8, -34), foot=(-3, -11), foot2=(6, -14)),
    "run1": like(hip=(0, -20), neck=(9, -32), hand=(17, -28), hand2=(-2, -24), foot=(-12, -8), foot2=(11, -3), elbows=(1, -1)),
    "run2": like(hip=(0, -21), neck=(9, -33), hand=(2, -22), hand2=(16, -29), foot=(8, -5), foot2=(-9, -4), elbows=(-1, 1)),
    "back": like(hip=(-3, -20), neck=(-6, -33), hand=(5, -30), hand2=(3, -26), foot=(3, -5), foot2=(8, -8)),
    "hurt_high": like(hip=(0, -20), neck=(-7, -32), hand=(3, -22), hand2=(0, -19), head=(-12, -37)),
    "hurt_low": like(hip=(-5, -20), neck=(4, -30), hand=(5, -19), hand2=(7, -20), head=(9, -33)),
    "dizzy1": like(hip=(0, -19), neck=(4, -32), hand=(6, -17), hand2=(9, -18), foot=(-6, -3), foot2=(6, -3), head=(7, -36)),
    "dizzy2": like(hip=(0, -19), neck=(-3, -33), hand=(-4, -18), hand2=(1, -17), foot=(-6, -3), foot2=(6, -3), head=(-7, -37)),
    "fall_back": like(hip=(0, -18), neck=(-13, -24), hand=(-6, -34), hand2=(-2, -33), foot=(12, -23), foot2=(17, -18), head=(-19, -25)),
    "fall_flat": like(hip=(2, -14), neck=(-12, -14), hand=(-14, -25), hand2=(-8, -25), foot=(18, -22), foot2=(21, -16), head=(-18, -12)),
    "bounce": like(hip=(0, -14), neck=(-12, -7), hand=(-19, -15), hand2=(-4, -17), foot=(14, -21), foot2=(18, -15), head=(-18, -6)),
    "lie": like(hip=(2, -5), neck=(-13, -5), hand=(-5, -2), hand2=(-20, -11), foot=(22, -3), foot2=(20, -4), head=(-19, -5), knees=(1, 1), toes=((1, -4), (1, -4))),
    "rise": like(hip=(-4, -12), neck=(2, -24), hand=(11, -5), hand2=(6, -14), foot=(-10, -3), foot2=(6, -3), head=(6, -28)),
    "jab0": like(hand=(5, -32), hand2=(11, -31)),
    "jab1": like(hip=(0, -21), neck=(4, -35), hand=(21, -34), hand2=(9, -28)),
    "cross0": like(hip=(-4, -20), neck=(-3, -34), hand=(-9, -31), hand2=(8, -33), elbows=(1, 1)),
    "cross1": like(hip=(3, -20), neck=(10, -33), hand=(27, -33), hand2=(5, -27), foot=(-10, -3), foot2=(12, -3)),
    "kick0": like(hip=(-1, -22), neck=(-3, -36), hand=(6, -35), hand2=(7, -30), foot=(5, -15), foot2=(-1, -3)),
    "kick1": like(hip=(0, -22), neck=(-5, -35), hand=(5, -34), hand2=(-12, -27), foot=(23, -19), foot2=(-1, -3), elbows=(1, -1), toes=((1, -4), None)),
    "high0": like(hip=(0, -22), neck=(-4, -35), hand=(5, -33), hand2=(4, -29), foot=(7, -19), foot2=(-2, -3)),
    "high1": like(hip=(1, -23), neck=(-10, -33), hand=(-1, -27), hand2=(-17, -25), foot=(22, -35), foot2=(-1, -3), elbows=(1, -1), head=(-15, -38), toes=((-1, -4), None)),
    "low1": like(hip=(-3, -11), neck=(3, -24), hand=(20, -21), hand2=(9, -17), foot=(-9, -3), foot2=(7, -3)),
    "upper1": like(hip=(1, -17), neck=(4, -31), hand=(13, -45), hand2=(6, -22), foot=(-9, -3), foot2=(8, -3), elbows=(1, 1)),
    "sweep0": like(hip=(-5, -11), neck=(-2, -24), hand=(6, -18), hand2=(-8, -12), foot=(5, -5), foot2=(-5, -3)),
    "sweep1": like(hip=(-3, -10), neck=(-9, -22), hand=(0, -17), hand2=(-17, -5), foot=(21, -4), foot2=(-4, -3), elbows=(1, -1), toes=((1, -4), None)),
    "air_punch": like(hip=(-1, -26), neck=(5, -38), hand=(18, -28), hand2=(8, -32), foot=(-7, -13), foot2=(5, -14)),
    "air_kick": like(hip=(-1, -27), neck=(-3, -41), hand=(6, -40), hand2=(-10, -36), foot=(19, -15), foot2=(2, -16), elbows=(1, -1), toes=((3, -3), None)),
    "throw0": like(hip=(0, -20), neck=(5, -33), hand=(18, -32), hand2=(17, -28), foot2=(9, -3)),
    "throw1": like(hip=(-2, -19), neck=(-5, -33), hand=(-13, -42), hand2=(-9, -43), foot2=(8, -3)),
    "palm0": like(hip=(-5, -18), neck=(-3, -32), hand=(-10, -25), hand2=(-8, -22), foot=(-10, -3), foot2=(8, -3)),
    "palm1": like(hip=(1, -17), neck=(7, -30), hand=(22, -29), hand2=(22, -25), foot=(-11, -3), foot2=(11, -3)),
    "dragon": like(hip=(0, -27), neck=(3, -41), hand=(10, -57), hand2=(6, -31), foot=(-4, -6), foot2=(7, -17), head=(1, -48)),
    "flying": like(hip=(-2, -25), neck=(-11, -35), hand=(-3, -30), hand2=(-16, -26), foot=(21, -23), foot2=(4, -15), elbows=(1, -1), head=(-13, -41), toes=((1, -4), None)),
    "win1": like(hip=(0, -22), neck=(0, -37), hand=(7, -53), hand2=(-6, -22), foot=(-5, -3), foot2=(5, -3), elbows=(1, -1)),
    "win2": like(hip=(0, -22), neck=(0, -37), hand=(6, -56), hand2=(-6, -22), foot=(-5, -3), foot2=(5, -3), elbows=(1, -1)),
    "taunt": like(hip=(-2, -21), neck=(-2, -36), hand=(14, -35), hand2=(-8, -21), foot=(-7, -3), foot2=(6, -3), elbows=(1, -1)),
    "sad": like(hip=(-1, -14), neck=(4, -26), hand=(9, -8), hand2=(2, -9), foot=(-12, -3), foot2=(7, -3), head=(8, -29)),
}
PUPPETS = {                     # colours: outline and hair, skin and light clothes, dark clothes ; size of the limbs
    "kai": dict(colors=(BLACK, (255, 238, 204), (221, 34, 34)), second=(34, 102, 238), torso=4.6, limb=2.5, light_torso=True, hair="band"),
    "nox": dict(colors=(BLACK, (255, 221, 187), (34, 136, 136)), second=(170, 68, 187), torso=4.2, limb=2.3, light_torso=False, hair="tail")}


def bend(a, b, l1, l2, side):
    """The middle joint between a and b ; b comes closer if it is out of reach."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy) or .01
    reach = min(d, l1 + l2 - .05)
    dx, dy = dx / d, dy / d
    k = (l1 * l1 - l2 * l2 + reach * reach) / (2 * reach)
    h = math.sqrt(max(0, l1 * l1 - k * k))
    return (a[0] + dx * k + dy * h * side, a[1] + dy * k - dx * h * side), (a[0] + dx * reach, a[1] + dy * reach)


def shapes(p, look):
    """Back to front: groups of (colour, x0, y0, x1, y1, radius) ; a group has one outline."""
    (hx, hy), (nx, ny) = p["hip"], p["neck"]
    d = math.hypot(nx - hx, ny - hy)
    ux, uy = (nx - hx) / d, (ny - hy) / d
    r, t, light = look["limb"], look["torso"], look["light_torso"]
    top, legs = (2, 2) if light else (3, 2)
    shoulder = (nx - ux * 2.5, ny - uy * 2.5)

    def leg(k):
        knee, foot = bend((hx, hy), p["feet"][k], THIGH, SHIN, p["knees"][k])
        tx, ty = p["toes"][k] or ((4, .8) if foot[1] > -7 else (3, 2))
        cloth = legs if light else 3
        return [(cloth, hx, hy, *knee, r + .6), (cloth, *knee, *foot, r + .1), (3 if light else 2, *foot, foot[0] + tx, foot[1] + ty, r - .2)]

    def arm(k):
        elbow, hand = bend(shoulder, p["hands"][k], ARM, FOREARM, -p["elbows"][k])
        return [(2, *shoulder, *elbow, r), (2, *elbow, *hand, r - .2), (3, *hand, *hand, r + .7)]
    cx, cy = p["head"] or (nx + ux * 6 + 1, ny + uy * 6)
    wx, wy = hx + ux * 2, hy + uy * 2
    body = [(top, *shoulder, hx, hy, t), (3 if light else 2, wx - uy * 2.6, wy + ux * 2.6, wx + uy * 2.6, wy - ux * 2.6, 1.5)]
    vx, vy = cx - nx, cy - ny
    d = math.hypot(vx, vy) or 1
    vx, vy = vx / d, vy / d                                    # towards the top of the head ; the face looks at (-vy, vx)
    fx, fy = -vy, vx
    at = lambda a, b: (cx + fx * a + vx * b, cy + fy * a + vy * b)
    skull = [(2, cx, cy, cx, cy, 5.1)]
    hair = [(1, *at(-2.2, 2.6), *at(1.6, 3.4), 2.3), (1, *at(-3.2, 2), *at(-3.4, -1), 1.6)]
    if look["hair"] == "band":
        hair += [(3, *at(-4.4, 1.2), *at(4.2, 1.2), .9), (3, *at(-5, 1), *at(-9.5, -1.5), .9)]
        back = []
    else:
        back = [(3, *at(-4, 2.5), *at(-9, -1), 2), (3, *at(-9, -1), *at(-9, -6), 1.5)]
    eye = [(1, *at(2.4, -.8), *at(2.4, -1.3), .6)]
    return [arm(1), leg(1)] + ([back] if back else []) + [leg(0), body, skull, ("flat", hair), ("flat", eye), arm(0)]


def draw(p, look):
    """A pose -> {(x, y): colour 1 to 3}, from the feet."""
    out = {}

    def near(s, x, y):
        _, x0, y0, x1, y1, r = s
        dx, dy = x1 - x0, y1 - y0
        k = max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy or 1)))
        return math.hypot(x - x0 - k * dx, y - y0 - k * dy) - r
    for group in shapes(p, look):
        flat = group and group[0] == "flat"
        parts = group[1] if flat else group
        x0, x1 = min(min(s[1], s[3]) - s[5] for s in parts) - 2, max(max(s[1], s[3]) + s[5] for s in parts) + 2
        y0, y1 = min(min(s[2], s[4]) - s[5] for s in parts) - 2, max(max(s[2], s[4]) + s[5] for s in parts) + 2
        for y in range(math.floor(y0), math.ceil(y1)):
            for x in range(math.floor(x0), math.ceil(x1)):
                best = None
                for s in parts:
                    d = near(s, x + .5, y + .5)
                    if d <= 0:
                        best = s[0]
                    elif best is None and d < .95 and not flat:
                        best = 1
                if best:
                    out[x, y] = best
    return {(x, y): c for (x, y), c in out.items() if y < 1}


def tiles_of(pixels):
    """{(x, y): colour} -> [(pattern, x, y)] with the grid that needs the fewest tiles."""
    best = None
    for oy in range(8):
        for ox in range(8):
            cells = {((x - ox) >> 3, (y - oy) >> 3) for x, y in pixels}
            if best is None or len(cells) < len(best[0]):
                best = cells, ox, oy
    cells, ox, oy = best
    return [(tuple(tuple(pixels.get((cx * 8 + ox + x, cy * 8 + oy + y), 0) for x in range(8)) for y in range(8)), cx * 8 + ox, cy * 8 + oy)
            for cx, cy in sorted(cells, key=lambda c: (c[1], c[0]))]


# ---- the moves: numbers of ours ; what each field means is in docs/FIGHTING.md ----
STANDING, CROUCHED, AIRBORNE, FLOORED = (0, -20, 8, 20), (0, -15, 9, 15), (0, -28, 8, 14), (0, -6, 16, 6)     # body boxes: centre, half sizes


def animations():
    """Every animation, by number ; 0 to 511 the body, then the projectiles.
    out[n] = loop, [(ticks, picture, body box or None, blow box or None)]"""
    names, out = list(POSES), {}

    def anim(numbers, steps, box=STANDING, loop=False):
        for n in numbers if isinstance(numbers, tuple) else (numbers,):
            out[n] = loop, [(s[0], names.index(s[1]), box, s[2] if len(s) > 2 else None) for s in steps]
    # what the engine asks for: these numbers are its own
    anim(0, [(14, "stand1"), (14, "stand2")], loop=True)
    anim(1, [(6, "stand1"), (6, "walk1"), (6, "walk2"), (6, "walk1")], loop=True)
    anim(2, [(7, "walk2"), (7, "walk1"), (7, "stand1"), (7, "walk1")], loop=True)
    anim((3, 4), [(3, "squat")])
    anim((5, 11), [(8, "jump_up"), (4, "jump_top")], AIRBORNE)
    anim((7, 9, 13, 15), [(6, "jump_up"), (4, "jump_top")], AIRBORNE)
    anim(8, [(4, "ball1"), (4, "ball2"), (4, "ball1"), (8, "jump_down")], AIRBORNE)
    anim((6, 10, 12, 14, 16), [(4, "jump_top"), (8, "jump_down")], AIRBORNE)
    anim(0x11, [(2, "squat")], CROUCHED)
    anim(0x12, [(2, "squat")])
    anim(0x13, [(8, "crouch")], CROUCHED, True)
    anim(0x14, [(3, "walk1")])
    anim(0x15, [(3, "squat")], CROUCHED)
    anim((0x16, 0x18), [(2, "walk1")])
    anim(0x17, [(8, "block")], loop=True)
    anim((0x19, 0x1B), [(2, "crouch")], CROUCHED)
    anim(0x1A, [(8, "block_low")], CROUCHED, True)
    anim((0x1C, 0x1E), [(2, "jump_top")], AIRBORNE)
    anim(0x1D, [(8, "block_air")], AIRBORNE, True)
    anim(0x1F, [(2, "run1")])
    anim(0x20, [(5, "run1"), (5, "run2")], loop=True)
    anim(0x21, [(4, "squat")])
    anim(0x22, [(2, "squat")])
    anim(0x23, [(8, "back")], loop=True)
    anim(0x24, [(3, "squat")])
    anim(0x25, [(4, "ball1"), (4, "ball2"), (4, "ball1"), (4, "crouch")], None)
    anim(0x26, [(20, "taunt"), (6, "stand1"), (20, "taunt")])
    anim(0x27, [(9, "dizzy1"), (9, "dizzy2")], loop=True)
    anim(0x28, [(5, "lie"), (5, "rise"), (4, "squat")], None)
    anim((0x29, 0x2A), [(10, "hurt_low")], None)
    anim((0x2B, 0x2E, 0x50, 0x53), [(2, "squat")], None)
    anim((0x2C, 0x51), [(3, "ball1"), (3, "ball2"), (3, "ball1"), (3, "ball2")], None)
    anim((0x2F, 0x54), [(12, "back")], None)
    anim((0x2D, 0x30, 0x52, 0x55), [(3, "squat")], None)
    anim(0x33, [(3, "palm0"), (4, "palm1", (20, -26, 14, 8)), (10, "palm1"), (5, "squat")])
    anim(0x4F, [(6, "ball1")], AIRBORNE)
    anim((0x64, 0x65, 0x6D), [(8, "hurt_high")])
    anim((0x66, 0x67), [(8, "hurt_low")])
    anim(0x6A, [(8, "hurt_low")], CROUCHED)
    anim((0x6E, 0x6F, 0x73, 0x80), [(8, "fall_back")], AIRBORNE)
    anim((0x71, 0x75, 0x77, 0x79, 0x7B), [(8, "fall_flat")], FLOORED)
    anim((0x7A, 0x7D, 0x84, 0x89), [(8, "bounce")], FLOORED)
    anim(0x81, [(8, "jump_down")], AIRBORNE)
    anim(0x86, [(8, "lie")], FLOORED)
    anim(0x96, [(5, "throw0"), (5, "palm1")], loop=True)
    # ours: the tables of commands and the scripts below call them
    anim(0x40, [(3, "jab0"), (3, "jab1", (16, -33, 12, 5)), (5, "jab0")])
    anim(0x41, [(5, "kick0"), (4, "kick1", (17, -20, 13, 6)), (6, "kick0")])
    anim(0x42, [(5, "cross0"), (4, "cross1", (21, -32, 13, 7)), (9, "cross1"), (5, "stand2")])
    anim(0x43, [(6, "high0"), (5, "high1", (16, -33, 14, 10)), (8, "high0"), (5, "stand2")])
    anim(0x44, [(3, "crouch"), (3, "low1", (16, -21, 11, 5)), (5, "crouch")], CROUCHED)
    anim(0x45, [(4, "sweep0"), (3, "sweep1", (15, -5, 12, 5)), (6, "sweep0")], CROUCHED)
    anim(0x46, [(4, "crouch"), (6, "upper1", (12, -40, 10, 14)), (10, "upper1"), (5, "squat")], CROUCHED)
    anim(0x47, [(6, "sweep0"), (5, "sweep1", (16, -5, 14, 5)), (10, "sweep1"), (6, "sweep0")], CROUCHED)
    anim((0x48, 0x4A), [(4, "jump_top"), (14, "air_punch", (13, -28, 11, 8)), (30, "jump_down")], AIRBORNE)
    anim((0x49, 0x4B), [(5, "jump_top"), (14, "air_kick", (14, -18, 12, 9)), (30, "jump_down")], AIRBORNE)
    anim(0x60, [(10, "palm0")])                                             # fireball
    anim(0x61, [(14, "palm1"), (8, "squat")])
    anim(0x62, [(4, "crouch")], CROUCHED)                                   # rising punch
    anim(0x63, [(30, "dragon", (8, -42, 11, 18))], AIRBORNE)
    anim(0x68, [(5, "kick0")])                                              # flying kick
    anim(0x69, [(30, "flying", (16, -23, 13, 8))], AIRBORNE)
    anim(0x70, [(12, "throw0")])                                            # throw
    anim(0x72, [(16, "throw1"), (6, "stand2")])
    anim(0x8F, [(10, "win1"), (10, "win2")], loop=True)
    anim(0x91, [(20, "sad")], None)
    out[512] = True, [(3, 0, None, (0, 0, 8, 7)), (3, 1, None, (0, 0, 8, 7))]
    out[513] = True, [(3, 2, None, (0, 0, 14, 13)), (3, 3, None, (0, 0, 14, 13))]
    out[514] = False, [(3, 4, None, None), (3, 5, None, None)]
    none, table = (0, 0, 0, 0), []
    for n in range(max(out) + 1):
        loop, steps = out.get(n, (False, []))
        table.append(dict(loop=loop, frames=[[t, i, (5 if body else 0) | (3 if blow and n > 511 else 2 if blow else 0), 0, 0, 0, *(body or none), *(blow or none)]
                                             for t, i, body, blow in steps]))
    return table


# classes: a stronger one may replace a weaker one
WEAK, STRONG, THROW, SPECIAL, SUPER = 0x20, 0x40, 0xA0, 0xC0, 0x100
HIGH, LOW, AIR = 0x04, 0x08, 0x10                                              # who can guard it: standing, crouched, in the air
LIGHT, HEAVY, TRIP, FALL = 0x001, 0x100, 0x120, 0x141                          # what it does to the victim
CHIP = 0x2000                                                                  # takes some energy through the guard
QUICK_A, QUICK_B, LONG_A, LONG_B = 0x2000, 0x4000, 0x0400, 0x0800
FORWARD_OR_BACK = 0x108C


def moves(power):
    """power: 256 = as written."""
    def move(cls, react, damage, stun, gauge, stop=7, cancel=0x60, hits=1, rehit=254, use=0):
        return dict(cls=cls, react=react, damage=max(1, damage * power >> 8), stun=stun, wear=stun, max_hits=hits, rehit=rehit, cancel=cancel,
                    gauge_use=use, gauge_hit=gauge, stop_hit=stop, stop_guard=stop, grab_who=3, grab_x=24, grab_w=16, grab_y=-20, grab_h=12)
    ground, air = HIGH | LOW | AIR, HIGH | AIR
    out = [move(WEAK | ground, LIGHT, 5, 5, 2, cancel=0x6C), move(WEAK | ground, LIGHT, 6, 5, 2, cancel=0x6C),
           move(STRONG | ground, HEAVY, 12, 14, 5, 8, 0x68), move(STRONG | ground, HEAVY, 14, 16, 5, 8),
           move(1 | WEAK | ground, LIGHT, 4, 4, 2, cancel=0x6F), move(1 | WEAK | LOW, LIGHT, 5, 4, 2, cancel=0x6F),
           move(1 | STRONG | ground, HEAVY, 12, 14, 5, 8, 0x68), move(1 | STRONG | LOW, TRIP, 13, 14, 5, 8),
           move(0x8002 | WEAK | air, 0x1002, 7, 5, 2, 6), move(0x8002 | WEAK | air, 0x1002, 8, 5, 2, 6),
           move(0x8002 | STRONG | air, 0x1102, 12, 12, 5, 8), move(0x8002 | STRONG | air, 0x1102, 13, 12, 5, 8),
           dict(cls=0x1000 | THROW, react=0xE0, damage=20, wear=45, grab_who=3, grab_x=8, grab_w=12, grab_y=-20, grab_h=20),
           move(0x0800 | SPECIAL | ground, CHIP | HEAVY, 11, 10, 4, 8, 0x40, use=3),                # 0x0800: the projectile strikes, not the body
           move(0x8000 | SPECIAL | ground, CHIP | FALL, 15, 16, 5, 10, 0x40, use=3),
           move(0x8000 | SPECIAL | ground, CHIP | FALL, 13, 12, 5, 10, 0x40, use=3),
           move(0x0800 | SUPER | ground, CHIP | FALL, 14, 10, 0, 6, 0, hits=3, rehit=6)]
    out += [move(WEAK | ground, LIGHT, 1, 1, 0)] * (26 - len(out))                              # free ; the 27th is the counter from the guard
    return out + [move(0x8000 | STRONG | ground, FALL, 8, 10, 0, 8, 0)]


DETECT = (0, 1, 2, 3, 9, 4, 10)        # run, high jump, down-down A+B, then the commands of the four moves below
BALL, RISING, KICK, GREAT = 8, 16, 32, 64
SCRIPTS = {
    "0": ["STOP", "MORE 1", "WAIT ANIM", "ANIM 0x61", "IFVAR 2 strong", "SHOT 0", "GOTO end", "strong:", "SHOT 1", "end:", "WAIT ANIM", "END"],
    "1": ["STOP", "MORE 1", "IFVAR 2 strong", "WEAK 12 12 12", "WAIT ANIM 0 GO", "VEL 0x100 -0x580", "GOTO up", "strong:", "WAIT ANIM 0 GO",
          "VEL 0x1C0 -0x640", "up:", "ACC 0 0x60", "ANIM 0x63", "POSE 10", "WAIT FALL 0 X|Y", "ANIM 6", "WAIT FLOOR 0 X|Y", "FLOOR", "VEL 0 0",
          "ANIM 4", "POSE 8", "WAIT ANIM", "WAIT TIME 4", "END"],
    "2": ["STOP", "MORE 1", "IFVAR 2 strong", "WEAK 10 10 10", "WAIT ANIM 0 GO", "VEL 0x380 -0x240", "GOTO up", "strong:", "WAIT ANIM 0 GO",
          "VEL 0x4C0 -0x2A0", "up:", "ACC 0 0x50", "ANIM 0x69", "POSE 10", "WAIT FLOOR 0 X|Y", "FLOOR", "VEL 0 0", "ANIM 4", "POSE 8", "WAIT ANIM",
          "WAIT TIME 5", "END"],
    "3": ["PAY", "STOP", "MORE 1", "FLASH 32", "WAIT FLASH", "WAIT ANIM", "SHOT 2", "ANIM 0x61", "WAIT ANIM", "END"],
    "4": ["STOP", "ANIM 0x70", "V.TURN 0", "V.AT 18 0", "V.ANIM 0x64", "V.OUT", "WAIT ANIM", "V.HOLD", "V.HURT", "ANIM 0x72",
          "V.DROP -0x280 -0x500 0x90", "WAIT ANIM", "END"]}
RESULTS = {"0": ["ANIM 0x8F", "WAIT ANIM", "END"], "1": ["ANIM 0x8F", "WAIT ANIM", "END"], "2": ["ANIM 0x86", "WAIT ANIM", "END"],
           "3": ["ANIM 0x91", "WAIT ANIM", "END"], "4": ["ANIM 0x91", "WAIT ANIM", "END"], "7": ["WAIT ANIM", "END"], "8": ["STOP", "WAIT ANIM", "END"]}


def commands():
    """The ten tables: standing, crouched, six of the jumps, running, other."""
    def special(cmd, move, script, anim, cancel=0x20, flags=0x10):
        return dict(cmd=cmd, flags=flags, cancel=cancel, height=255, move=move, state=44 + script, anim=anim)

    def four(first, state, anims, stance):
        return [dict(buttons=button, flags=(0 if stance == 2 else 0x10) | stance, cancel=cancel, height=255, move=first + k, state=state, anim=anims[k])
                for button, k, cancel in ((LONG_A, 2, 4), (LONG_B, 3, 4), (QUICK_A, 0, 1), (QUICK_B, 1, 2))]
    specials = [special(GREAT, 17, 3, 0x60, 0x40, 0x50), special(RISING, 15, 1, 0x62), special(BALL, 14, 0, 0x60, flags=0x30), special(KICK, 16, 2, 0x68)]
    throws = [dict(dirs=FORWARD_OR_BACK, buttons=b, flags=4, height=255, move=13, state=48, anim=0x70) for b in (LONG_A, LONG_B)]
    mask, upright = 4 | BALL | RISING | KICK | GREAT, four(1, 41, (0x40, 0x41, 0x42, 0x43), 0)
    air = dict(mask=0, specials=[], normals=four(9, 43, (0x48, 0x49, 0x4A, 0x4B), 2))
    return [dict(mask=mask, specials=specials, normals=throws + upright), dict(mask=mask, specials=specials, normals=four(5, 42, (0x44, 0x45, 0x46, 0x47), 1)),
            *[air] * 6, dict(mask=mask, specials=specials, normals=upright), dict(mask=0, specials=[], normals=[])]


def habits():
    """The computer: the usual rules (runtime/fighting/ai.c), and its own moves."""
    free, shot, attack, jump, touch, down = 1, 2, 3, 4, 5, 6
    up, low, back, fwd, a, b = 1, 2, 4, 8, 16, 32
    rows = [(free, 40, 255, 4, 0, 4, 4, 1), (free, 40, 255, 2, 0, 4, 4, 2), (free, 22, 50, 3, 0, 4, 6, 1), (free, 40, 80, 1, 0, 4, 6, 2),
            (free, 30, 255, 2, 0, 4, 7, 1), (free, 70, 255, 5, fwd, 20), (free, 70, 255, 2, fwd | up, 4), (free, 70, 255, 1, 0, 16),
            (free, 22, 70, 6, fwd, 12), (free, 22, 70, 3, fwd | up, 4), (free, 22, 70, 2, back, 12), (free, 0, 22, 4, a, 3), (free, 0, 22, 3, b, 3),
            (free, 0, 22, 3, low | b, 3), (free, 0, 22, 2, low | b, 8), (free, 0, 16, 2, fwd | b, 8), (free, 0, 22, 2, a, 8), (free, 0, 22, 2, back, 14),
            (free, 0, 22, 1, a | b, 4), (shot, 0, 255, 4, back, 20), (shot, 30, 255, 3, fwd | up, 4), (shot, 0, 255, 1, a | b, 4),
            (attack, 0, 60, 5, back, 14), (attack, 0, 60, 4, back | low, 14), (attack, 0, 24, 1, 0, 4, 5, 1), (jump, 0, 30, 4, 0, 4, 5, 2),
            (jump, 0, 50, 3, back, 18), (jump, 0, 30, 2, low | a, 8), (touch, 0, 40, 3, 0, 4, 6, 1), (touch, 0, 40, 2, 0, 4, 4, 1), (touch, 0, 40, 2, b, 8),
            (down, 0, 255, 3, back, 14), (down, 30, 255, 3, fwd, 14), (down, 0, 255, 2, 0, 16)]
    return [{k: v for k, v in zip(("when", "near", "far", "weight", "keys", "time", "cmd", "var"), r) if v} for r in rows]


BODY = {                # speeds in 1/256 pixel ; defense: energy lost, 256 = as written ; then the power of the blows
    "kai": (dict(walk_f=640, walk_b=512, jump_vy=-2100, jump_g=150, hop_vy=-1380, hop_g=150, jump_f=600, jump_b=560, rjump_f=800, rjump_b=700, dash=1300,
                 back_vx=1200, back_vy=-720, back_g=190, defense=250), 272),
    "nox": (dict(walk_f=760, walk_b=620, jump_vy=-2250, jump_g=156, hop_vy=-1460, hop_g=156, jump_f=680, jump_b=640, rjump_f=900, rjump_b=780, dash=1560,
                 back_vx=1360, back_vy=-760, back_g=190, defense=270, wall_jump=1), 240)}


def fighter(number, name):
    look, (speeds, power) = PUPPETS[name], BODY[name]
    ball = lambda vx, strength: dict(anim=512, anim_end=514, move=14, power=strength, x=26, y=-27, vx=vx)
    hexa = lambda c: "%02x%02x%02x" % c
    return dict(format="ngpc-fighter/1", name=name.upper(), id=number, sprite=uid("sprite", name), portrait=f"fighters/{name}.png",
                second_colors={hexa(look["colors"][2]): hexa(look["second"])}, effects=uid("sprite", name + "_shots"), **speeds,
                detect=list(DETECT), grab_box=[[0, 8, -20, 20], [0, 9, -15, 15], [0, 8, -28, 14], [0, 16, -6, 6]],
                animations=animations(), moves=moves(power), commands=commands(), scripts=SCRIPTS, poses=RESULTS,
                shots=[ball(560, 2), ball(1000, 4), dict(anim=513, anim_end=514, move=17, power=8, flags=4, x=30, y=-27, vx=760)], ai=habits())


def readable(o):
    """JSON with one animation, one move, one script a line."""
    lines = []
    for k, v in o.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            text = "[\n    " + ",\n    ".join(json.dumps(x) for x in v) + "\n  ]"
        elif isinstance(v, dict) and k in ("scripts", "poses"):
            text = "{\n    " + ",\n    ".join(f"{json.dumps(a)}: {json.dumps(x)}" for a, x in v.items()) + "\n  }"
        else:
            text = json.dumps(v)
        lines.append(f"  {json.dumps(k)}: {text}")
    return "{\n" + ",\n".join(lines) + "\n}\n"


# ---- pictures drawn on planes: projectiles, sparks, messages ----
def round_picture(size, radii, rays=0, hollow=0):
    """Discs of colours 1, 2, 3 ; rays: points of a star."""
    out, c = {}, size / 2
    for y in range(size):
        for x in range(size):
            dx, dy = abs(x + .5 - c), abs(y + .5 - c)
            d = math.hypot(dx, dy)
            k = .42 + .58 * abs(math.sin(math.atan2(dy, dx) * rays)) ** 3 if rays else 1
            hit = next((n + 1 for n, r in enumerate(radii) if hollow <= d < r * k), 0)
            if hit:
                out[x, y] = hit
    return out


def on_grid(pixels, dx=0, dy=0):
    """{(x, y): colour} -> tiles on the 8x8 grid of the picture itself, then moved."""
    cells = sorted({(y >> 3, x >> 3) for x, y in pixels})
    return [(tuple(tuple(pixels.get((cx * 8 + x, cy * 8 + y), 0) for x in range(8)) for y in range(8)), cx * 8 + dx, cy * 8 + dy) for cy, cx in cells]


def big_text(text):
    """The editor's font, twice as big, two shades and an outline: 16 pixels high, each letter 16 wide."""
    rows = lambda ch: [int(FONT[ord(ch) - 32][2 * y:2 * y + 2], 16) for y in range(8)]
    on = {(k * 16 + 2 * x + a, 2 * y + b) for k, ch in enumerate(text) for y, row in enumerate(rows(ch)) for x in range(8) if row >> (7 - x) & 1
          for a in (0, 1) for b in (0, 1)}
    out = {}
    for y in range(16):
        for x in range(16 * len(text)):
            if (x, y) in on:
                out[x, y] = 1 if y < 8 else 2
            elif any((x + a, y + b) in on for a in (-1, 0, 1) for b in (-1, 0, 1)):
                out[x, y] = 3
    return out


MESSAGES = ("ROUND 1", "ROUND 2", "ROUND 3", "FIGHT!", "K.O.", "TIME UP", "YOU WIN", "YOU LOSE", "DRAW")      # order of fight_scene.h, then the two sparks
GOLD = (WHITE, (255, 170, 0), (68, 0, 0))


# ---- the project ----
class Project:
    def __init__(self, folder):
        self.folder, self.count = Path(folder), 0

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        os.replace(temporary, path)

    def resource(self, path, /, **fields):
        self.write(path, json.dumps(fields, indent=2, ensure_ascii=False) + "\n")

    def sheet(self, name, frames, colours):
        """frames: lists of (pattern, x, y) from the feet -> the picture of the different tiles, and its GB Studio resource."""
        found, patterns, out = {}, [], []
        turn = lambda t: tuple(row[::-1] for row in t)
        low = max(y for f in frames for _, _, y in f) + 8
        high = min(y for f in frames for _, _, y in f)
        half = (max(max(-x, x + 8) for f in frames for _, x, _ in f) + 7) // 8 * 8
        for n, f in enumerate(frames):
            tiles = []
            for t, x, y in f:
                for version, flip in ((t, (0, 0)), (turn(t), (1, 0)), (t[::-1], (0, 1)), (turn(t[::-1]), (1, 1))):
                    if version in found:
                        break
                else:
                    version, flip = t, (0, 0)
                    found[t] = len(patterns)
                    patterns.append(t)
                k = found[version]
                tiles.append(dict(id=uid(name, n, len(tiles)), x=x + 8, y=low - 8 - y, sliceX=k % 16 * 8, sliceY=k // 16 * 8, palette=0,
                                  flipX=bool(flip[0]), flipY=bool(flip[1]), objPalette="OBP0", paletteIndex=0, priority=False))
            out.append(dict(id=uid(name, "frame", n), tiles=tiles))
        w, h = 128, (len(patterns) + 15) // 16 * 8
        pixels = [CLEAR] * (w * h)
        for k, t in enumerate(patterns):
            for y in range(8):
                for x in range(8):
                    if t[y][x]:
                        pixels[(k // 16 * 8 + y) * w + k % 16 * 8 + x] = colours[t[y][x] - 1]
        data = png(w, h, pixels)
        self.write(f"assets/sprites/{name}.png", data)
        animations_ = [dict(id=uid(name, "animation", k), frames=out if k == 0 else [dict(id=uid(name, "empty", k), tiles=[])]) for k in range(8)]
        self.resource(f"assets/sprites/{name}.png.gbsres", _resourceType="sprite", id=uid("sprite", name), name=name, symbol="sprite_" + name,
                      states=[dict(id=uid(name, "state"), name="", animationType="horizontal", flipLeft=True, animations=animations_)],
                      numTiles=len(patterns), canvasOriginX=0, canvasOriginY=8 - low, canvasWidth=2 * half, canvasHeight=(low - high + 7) // 8 * 8,
                      boundsX=0, boundsY=-8, boundsWidth=16, boundsHeight=16, animSpeed=15, spriteMode="8x8", filename=name + ".png", width=w, height=h,
                      checksum=hashlib.sha1(data).hexdigest())

    def background(self, name, w, h, pixels):
        self.write(f"assets/backgrounds/{name}.png", png(w, h, pixels))
        self.resource(f"assets/backgrounds/{name}.png.gbsres", _resourceType="background", id=uid("background", name), name=name, symbol="bg_" + name,
                      tileColors="", filename=name + ".png", width=w // 8, height=h // 8, imageWidth=w, imageHeight=h, autoColor=False)

    # events, as the editor writes them
    def event(self, command, children=None, **args):
        self.count += 1
        out = dict(id=uid("event", self.count), command=command, args=args)
        return {**out, "children": children} if children else out

    def menu(self, variable, *items):
        return self.event("EVENT_MENU", variable=variable, items=len(items), cancelOnLastOption=False, cancelOnB=False, layout="dialogue",
                          **{f"option{n + 1}": t for n, t in enumerate(items)})

    def when(self, variable, value, yes, no):
        return self.event("EVENT_IF", dict(true=yes, false=no), condition=dict(type="eq", valueA=var(variable), valueB=num(value)), __collapseElse=False)

    def field(self, key, value):
        return self.event("EVENT_ENGINE_FIELD_SET", engineFieldKey=key, value=value)

    def go(self, scene):
        return self.event("EVENT_SWITCH_SCENE", sceneId=uid("scene", scene), x=num(0), y=num(0), direction="", fadeSpeed=2)

    def on(self, what, *script):
        return self.event("EVENT_NGPC_FIGHT_SCRIPT", dict(script=list(script)), event=what)

    def sound(self, kind, **args):
        return self.event("EVENT_SOUND_PLAY_EFFECT", type=kind, wait=False, priority="medium", **args)

    def scene(self, name, title, kind, picture, w, h, number, script):
        self.resource(f"project/scenes/{name}/scene.gbsres", _resourceType="scene", id=uid("scene", name), _index=number, type=kind, name=title,
                      symbol="scene_" + name, x=200 + 400 * number, y=150, width=w, height=h, backgroundId=uid("background", picture), tilesetId="",
                      colorModeOverride="none", paletteIds=[], spritePaletteIds=[], autoFadeSpeed=1, script=script, playerHit1Script=[],
                      playerHit2Script=[], playerHit3Script=[], collisions="")


def num(n):
    return dict(type="number", value=n)


def var(v):
    return dict(type="variable", value=v)


MODE, SIDE1, SIDE2, LEVEL, WINNER, NEXT = "0", "1", "2", "3", "4", "5"         # the project's variables
SONGS = ("Rulz_Intro", "Rulz_FastPaceSpeedRace")                               # of the sample project, already converted
SKY, STAGE_W, STAGE_H = (255, 187, 102), 304, 168


def stage():
    """A terrace at sunset. At most 3 colours a tile, the sky being the backdrop."""
    px = [SKY] * (STAGE_W * STAGE_H)

    def box(x0, y0, x1, y1, c):
        for y in range(max(0, y0), min(STAGE_H, y1)):
            for x in range(max(0, x0), min(STAGE_W, x1)):
                px[y * STAGE_W + x] = c
    sun, far, near, stone, dark, light = (255, 238, 170), (221, 119, 102), (136, 68, 102), (170, 136, 136), (85, 51, 85), (204, 170, 153)
    red, deep = (204, 51, 51), (102, 17, 34)
    for y in range(STAGE_H):
        for x in range(STAGE_W):
            if math.hypot(x - 151.5, y - 63.5) < 22:
                px[y * STAGE_W + x] = sun
    turn = 2 * math.pi / 152                                                    # the ridges repeat every 152 pixels: half the tiles
    for x in range(STAGE_W):
        box(x, int(86 - 10 * math.sin(turn * x * 2 + 1) - 6 * math.sin(turn * x * 3)), x + 1, 120, far)
        box(x, int(103 - 6 * math.sin(turn * x * 2 + 4) - 4 * math.sin(turn * x * 4 + 2)), x + 1, 120, near)
    for x in (32, 256):                                                         # two gates
        box(x - 24, 56, x + 40, 64, deep)
        box(x - 24, 56, x + 40, 61, red)
        box(x - 16, 72, x + 32, 78, red)
        for a in (x - 8, x + 16):
            box(a, 64, a + 8, 120, red)
            box(a + 6, 64, a + 8, 120, deep)
    for x in range(0, STAGE_W, 16):                                             # the rail
        box(x, 112, x + 16, 115, light)
        box(x, 115, x + 16, 116, dark)
        box(x + 4, 120, x + 12, 128, stone)
        box(x + 11, 120, x + 12, 128, dark)
    box(0, 116, STAGE_W, 120, near)
    box(0, 126, STAGE_W, 128, dark)
    box(0, 128, STAGE_W, STAGE_H, stone)                                        # the slabs
    for y, end, step in ((128, 136, 16), (136, 148, 24), (148, STAGE_H, 32)):
        box(0, y, STAGE_W, y + 1, light)
        for x in range(0, STAGE_W, step):
            box(x + y % 7, y, x + y % 7 + 1, end, dark)
        box(0, end - 1, STAGE_W, end, dark)
    return px


YELLOW, CYAN = (255, 255, 0), (0, 255, 255)


def bars():
    """The front picture: the bars are drawn full."""
    px = [CLEAR] * (160 * 152)

    def box(x0, y0, x1, y1, c):
        for y in range(y0, y1):
            px[y * 160 + x0:y * 160 + x1] = [c] * (x1 - x0)
    box(0, 0, 160, 24, BLACK)
    box(0, 136, 160, 152, BLACK)
    for x, y, w, c in ((24, 8, 48, YELLOW), (88, 8, 48, YELLOW), (8, 144, 40, CYAN), (112, 144, 40, CYAN)):
        box(x - 1, y, x + w + 1, y + 8, WHITE)
        box(x, y + 1, x + w, y + 7, BLACK)
        box(x, y + 2, x + w, y + 6, c)
    return px


def screen(title, scale, ground):
    """Title and choice: the two fighters face to face, and a name."""
    px = [(17, 17, 51)] * (160 * 152)
    for k, look in enumerate(PUPPETS.values()):
        for (x, y), c in draw(POSES["stand1"], look).items():
            for a in range(scale):
                for b in range(scale):
                    sx, sy = x * scale + a, y * scale + b
                    sx, sy = (119 - sx if k else 40 + sx), ground + sy
                    if 0 <= sx < 160 and 0 <= sy < 152:
                        px[sy * 160 + sx] = look["colors"][c - 1]
    left = (160 - 16 * len(title)) // 16 * 8
    for (x, y), c in big_text(title).items():
        px[(y + 8) * 160 + x + left] = GOLD[c - 1]
    return px


def face(look):
    """The portrait: the head, on black."""
    head = {k: c for k, c in draw(POSES["stand2"], {**look, "limb": .1}).items()}
    grey = look["colors"][2]
    return png(16, 16, [look["colors"][head[x, y] - 1] if (x, y) in head else grey for y in range(-48, -32) for x in range(-6, 10)])


def make(folder):
    p = Project(folder)
    base = TEMPLATES / "ngpc"
    for path in sorted(base.rglob("*")):
        name = path.relative_to(base).as_posix()
        if path.is_dir() or name.startswith(("project/scenes/", "assets/backgrounds/", "assets/sounds", "assets/music", "assets/avatars", "assets/tilesets")):
            continue
        data = path.read_bytes()
        if name == "project/settings.gbsres":
            settings = json.loads(data)
            settings.update(startSceneId=uid("scene", "title"), startX=2, startY=14, colorMode="color")
            settings["defaultPlayerSprites"]["FIGHTING"] = settings["defaultPlayerSprites"]["TOPDOWN"]
            data = json.dumps(settings, indent=2) + "\n"
        p.write(name, data)
    for song in SONGS:
        for name in ("held-score.json", "bank.json"):
            p.write(f"native-audio/{song}/{name}", (TEMPLATES / "gbs2/native-audio" / song / name).read_bytes())
        p.write(f"assets/music/{song}.uge", (TEMPLATES / "gbs2/assets/music" / f"{song}.uge").read_bytes())
        p.resource(f"assets/music/{song}.uge.gbsres", _resourceType="music", id=uid("music", song), name=song, symbol="song_" + song.lower(), settings={},
                   filename=song + ".uge", type="uge")
    for number, (name, look) in enumerate(PUPPETS.items()):
        p.sheet(name, [tiles_of(draw(q, look)) for q in POSES.values()], look["colors"])
        shots = [on_grid(round_picture(16, (r, r + 2.2, 7.9)), -8, -8) for r in (3.5, 4.6)]
        shots += [on_grid(round_picture(32, (r, r + 3.5, 15.5)), -16, -16) for r in (7, 9.5)]
        shots += [on_grid(round_picture(32, (r, r + 2, r + 4), 4, hollow), -16, -16) for r, hollow in ((7, 0), (11, 5))]
        p.sheet(name + "_shots", shots, (WHITE, ((255, 221, 85), (153, 255, 238))[number], look["colors"][2]))
        p.write(f"fighters/{name}.json", readable(fighter(number, name)))
        p.write(f"fighters/{name}.png", face(look))
    p.sheet("messages", [on_grid(big_text(t), -8 * len(t)) for t in MESSAGES] +
            [on_grid(round_picture(32, (r * .55, r * .8, r), 4, hollow)) for r, hollow in ((11, 0), (15.5, 6))], GOLD)
    p.background("stage", STAGE_W, STAGE_H, stage())
    p.background("bars", 160, 152, bars())
    p.background("title", 160, 152, screen("NGP DUEL", 2, 148))
    p.background("choice", 160, 152, screen("VERSUS", 1, 100))

    def song(name):
        return p.event("EVENT_MUSIC_PLAY", musicId=uid("music", name))

    def text(line):
        return p.event("EVENT_TEXT", text=[line], avatarId="")

    def who(n, variable):                                                       # the third answer is "random"
        chosen = dict(type="sub", valueA=var(variable), valueB=num(1))
        return p.when(variable, 3, [p.field(f"fight_player{n}", num(255))], [p.field(f"fight_player{n}", chosen)])

    def training(on):                                                           # energy and gauge refill, no K.O., no clock
        return [p.field(k, num(on)) for k in ("fight_refill", "fight_super", "fight_no_ko")] + [p.field("fight_time", num(0 if on else 60))]
    p.scene("title", "Title", "TOPDOWN", "title", 20, 19, 0, [
        p.event("EVENT_HIDE_SPRITES"), song(SONGS[0]), p.menu(MODE, "Play", "Watch", "Training"),
        p.when(MODE, 2, [p.field("fight_level1", num(4))], [p.field("fight_level1", num(0))]),
        p.when(MODE, 3, training(1), training(0)), p.go("choice")])
    p.scene("choice", "Choice", "TOPDOWN", "choice", 20, 19, 1, [
        p.event("EVENT_HIDE_SPRITES"), p.menu(SIDE1, "Kai", "Nox", "Random"), p.menu(SIDE2, "against Kai", "against Nox", "against random"),
        p.when(MODE, 3, [p.field("fight_level2", num(0))], [
            p.menu(LEVEL, "Easy", "Normal", "Hard"),
            p.field("fight_level2", dict(type="sub", valueA=dict(type="mul", valueA=var(LEVEL), valueB=num(3)), valueB=num(1)))]),
        who(1, SIDE1), who(2, SIDE2), p.go("fight")])
    p.scene("fight", "Fight", "FIGHTING", "stage", STAGE_W // 8, STAGE_H // 8, 2, [
        p.event("EVENT_SHOW_SPRITES"), song(SONGS[1]),
        p.when(MODE, 3, [p.event("EVENT_SET_INPUT_SCRIPT", dict(true=[p.event("EVENT_MUSIC_STOP"), p.go("title")]), input=["start"], override=True)], []),
        p.on("hit", p.sound("crash", frequency=200, duration=.1, pitch=4)), p.on("guard", p.sound("tone", frequency=180, duration=.04)),
        p.on("shot", p.sound("beep", pitch=6, frequency=200, duration=.2)), p.on("super", p.sound("beep", pitch=8, frequency=200, duration=.4)),
        p.on("ko", p.sound("crash", frequency=200, duration=.5, pitch=6)), p.on("fightStart", p.sound("tone", frequency=600, duration=.2)),
        p.on("matchEnd", p.event("EVENT_NGPC_FIGHT_READ", info="fight_winner", variable=WINNER), p.event("EVENT_MUSIC_STOP"), p.go("result"))])
    p.scene("result", "Result", "TOPDOWN", "choice", 20, 19, 3, [
        p.event("EVENT_HIDE_SPRITES"),
        p.when(WINNER, 1, [text("Player 1 wins!")], [p.when(WINNER, 2, [text("Player 2 wins!")], [text("Draw game.")])]),
        p.menu(NEXT, "Rematch", "Other fighters", "Title"),
        p.when(NEXT, 1, [p.go("fight")], [p.when(NEXT, 2, [p.go("choice")], [p.go("title")])])])

    def bar(x, y, w, side, colour):
        return dict(x=x, y=y, w=w, anchor=side, full=colour, empty="000000")

    def place(x, y, colour):
        return dict(x=x, y=y, color=colour)
    yellow, cyan, orange = "ffff00", "00ffff", "ffbb00"
    hud = dict(energy=[bar(3, 1, 6, "right", yellow), bar(11, 1, 6, "left", yellow)], gauge=[bar(1, 18, 5, "right", cyan), bar(14, 18, 5, "left", cyan)],
               time=place(9, 1, cyan), level=[place(7, 18, cyan), place(12, 18, cyan)], marks=[place(3, 2, yellow), place(16, 2, yellow)],
               names=[place(2, 0, orange), place(12, 0, orange)], portraits=[dict(x=0, y=0), dict(x=18, y=0)])
    audio = {uid("music", n): dict(native_music=dict(format="held-score", score=f"native-audio/{n}/held-score.json", bank=f"native-audio/{n}/bank.json"))
             for n in SONGS}
    p.resource("ngpcraft.json", schema=SCHEMA, ngpc=dict(default_color="native"), resources={
        **audio, uid("background", "stage"): dict(ngpc_backdrop="%02x%02x%02x" % SKY),
        uid("scene", "fight"): dict(second_background=dict(background_id=uid("background", "bars"), scroll_x="fixed", scroll_y="fixed"),
                                    fighting=dict(fighters=[f"fighters/{n}.json" for n in PUPPETS], messages=uid("sprite", "messages"), hud=hud))})
    return p.folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", default=str(TEMPLATES / "ngpc_fight"))
    print(make(parser.parse_args().folder))
