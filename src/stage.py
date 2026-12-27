"""Local, articulated companion scenes, drawn at 2x into a color-keyed Tk surface."""

from functools import lru_cache
from math import sin, cos, pi
from PIL import Image, ImageDraw, ImageOps

# Each cue selects a gesture, a facial expression and a prop or particle system.
SCORE = {
    "回应": """
元气挥手 wave grin -
害羞捂脸 shy blush heart
开心跃动 jump grin star
挠痒笑笑 shake laugh -
气鼓鼓 stamp mad steam
贴贴 hug blush heart
飞吻 kiss kiss heart
大大抱抱 hug happy -
接住来信 catch grin letter
偷偷探头 peek curious -
撞晕啦 wobble dizzy star
抖抖耳朵 shake curious -
""",
    "日常": """
待机呼吸 idle calm -
东张西望 look curious -
超大伸懒腰 stretch closed -
哈欠连天 stretch yawn moon
打瞌睡 nod closed z
被惊醒 startled curious z
午睡 nap closed z
深夜赶工 type calm laptop
敲键盘 type mad laptop
写情书 write blush letter
读晚安故事 read calm book
照镜子 mirror curious mirror
刷牙 brush grin brush
扇风 fan happy fan
吹泡泡 blow kiss bubble
泡泡浴 bath closed foam
蹲蹲马桶 sit blush paper
等你回家 look sad moon
抱枕发呆 hug calm pillow
顶着小雨 idle sad rain
揉揉眼睛 shy closed tear
委屈巴巴 nod sad tear
""",
    "玩耍": """
玩魔方 toss curious cube
推小汽车 push happy car
追着气球跑 run grin balloon
放风筝 wave happy kite
抛接三球 juggle grin ball
拍皮球 bounce calm ball
顶足球 head curious soccer
踢毽子 kick happy shuttle
抽陀螺 spin calm top
举哑铃 lift mad weight
打鼓 drum grin drum
弹吉他 strum happy guitar
摇沙锤 shake laugh bell
吹笛子 play kiss flute
魔术变花 magic curious flower
拆礼物 open grin gift
荡秋千 swing happy swing
接星星 catch curious star
追蝴蝶 look grin butterfly
转风车 wave happy mill
折纸飞机 launch calm plane
滑滑板 skate grin board
""",
    "律动": """
螃蟹步 crab grin -
漂浮踏步 float calm bubble
小跑步 run happy -
左右摇摆 sway closed note
转个圈 turn grin -
蹲下起立 squat calm -
原地蹦迪 jump laugh note
鞠躬行礼 bow closed -
踮脚芭蕾 ballet blush -
侧身飞扑 leap grin -
原地翻滚 roll grin -
哼小曲 sway happy note
比心 heart blush heart
扭扭腰 twist happy -
跳绳 skip happy rope
倒立 handstand grin -
""",
    "吃点什么": """
吃冰淇淋 lick happy ice
咬西瓜 bite grin melon
喝珍珠奶茶 sip kiss tea
大口扒饭 spoon grin rice
吃长寿面 noodle kiss noodle
吃糖葫芦 lick grin candy
涮火锅 cook happy pot
咬甜甜圈 bite happy donut
啃苹果 bite grin apple
分享蛋糕 offer blush cake
喝热可可 sip closed mug
喂糖 offer happy candy
偷吃饼干 nibble curious cookie
吃煎蛋 spoon calm egg
捧着饭团 bite blush onigiri
掰开橘子 open grin orange
""",
    "四季": """
春风开花 stretch happy petal
送你一朵花 offer blush flower
采蘑菇 squat curious mushroom
端午粽子 bite happy leaf
夏夜萤火 look calm firefly
冰镇汽水 sip happy soda
海边玩水 jump grin water
中秋赏月 sit happy moon
落叶纷飞 wave closed autumn
南瓜灯 hug grin pumpkin
堆雪人 push happy snowman
初雪伸手 catch blush snow
圣诞树 open grin tree
平安夜礼物 offer closed gift
放烟花 look grin fireworks
接红包 catch laugh redbag
点亮灯笼 lift happy lantern
一碗汤圆 spoon happy tangyuan
生日许愿 bow closed cake
放飞心愿 launch blush balloon
""",
    "两个人": """
抱抱 together happy heart
碰一碰 bump curious star
并肩看月亮 duet calm moon
一起跳舞 dance laugh note
牵手散步 stroll happy -
你追我赶 chase grin -
一起淋雨 duet sad rain
隔空亲亲 smooch kiss heart
一起看烟花 cheer grin fireworks
分享一颗糖 share blush candy
互抛爱心 pass happy heart
一起睡觉 sleep closed z
""",
}
SCENES = {
    name: (group, gesture, face, prop)
    for group, lines in SCORE.items()
    for name, gesture, face, prop in (
        line.split() for line in lines.strip().splitlines()
    )
}
GROUPS = {
    group: [name for name, cue in SCENES.items() if cue[0] == group] for group in SCORE
}
CLICKS = GROUPS["回应"][:7]
STATUS = {
    "打招呼": ["元气挥手", "偷偷探头"],
    "开心": GROUPS["玩耍"] + GROUPS["律动"],
    "工作": ["深夜赶工", "敲键盘", "写情书", "读晚安故事"],
    "无聊": ["待机呼吸", "东张西望", "哼小曲", "抖抖耳朵", "玩魔方", "拍皮球"],
    "吃饭": GROUPS["吃点什么"],
    "睡觉": ["午睡", "打瞌睡", "一起睡觉"],
    "难过": ["顶着小雨", "揉揉眼睛", "委屈巴巴"],
    "生气": ["气鼓鼓"],
    "甜蜜": ["贴贴", "飞吻", "比心", "抱抱", "隔空亲亲", "送你一朵花"],
    "洗澡": ["泡泡浴"],
    "上厕所": ["蹲蹲马桶"],
}

INK, WHITE, RED, GOLD, BLUE = "#41232a", "#fff9ed", "#ed365c", "#ffbf27", "#57b5dc"
TAU = pi * 2


@lru_cache(maxsize=128)
def oval(w, h, light, mid, dark):
    # Off-centre highlights give the limbs a soft, rounded silhouette.
    gradient = Image.radial_gradient("L").resize((w * 2, h * 2))
    x, y = round(w * 0.63), round(h * 0.73)
    patch = ImageOps.colorize(
        gradient.crop((x, y, x + w, y + h)),
        light,
        dark,
        mid,
        blackpoint=0,
        midpoint=101,
        whitepoint=211,
    ).convert("RGBA")
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).ellipse((0, 0, w - 1, h - 1), 255)
    patch.putalpha(mask)
    return patch


def dot(d, x, y, r, color, h=None):
    h = r if h is None else h
    d.ellipse((x - r, y - h, x + r, y + h), fill=color)


def heart(d, x, y, r, color):
    for s in (-1, 1):
        dot(d, x + s * r * 0.44, y - r * 0.26, r * 0.56, color)
    d.polygon([(x - r * 0.93, y), (x, y + r), (x + r * 0.93, y)], color)


def star(d, x, y, r, color, a=0):
    d.polygon(
        [
            (
                x + sin(a + i * pi / 5) * r * (1 if i % 2 == 0 else 0.46),
                y - cos(a + i * pi / 5) * r * (1 if i % 2 == 0 else 0.46),
            )
            for i in range(10)
        ],
        color,
    )


def actor(pink, pose, face, t, blink):
    img = Image.new("RGBA", (360, 360))
    d = ImageDraw.Draw(img)
    fur = (
        ("#ffb3c7", "#ff6292", "#cd2458") if pink else ("#ffbd5a", "#ff7735", "#db3714")
    )
    cream = ("#fffef2", "#ffebd9", "#ecac98")

    def pad(x, y, w, h, colors=fur):
        img.alpha_composite(oval(w, h, *colors), (round(x - w / 2), round(y - h / 2)))

    a, b, u = sin(t), cos(t), sin(2 * t)
    walking = pose in (
        "run",
        "crab",
        "kick",
        "stroll",
        "chase",
        "skate",
        "skip",
        "float",
    )
    lean = (
        17 * a
        if pose in ("look", "sway", "twist", "wobble", "dance", "head", "shake")
        else 0
    )
    dip = (
        (1 - b) * 24
        if pose in ("squat", "bow", "nod", "stamp", "peek", "bubble")
        else 0
    )
    if pose in ("sit", "nap", "sleep", "bath"):
        dip = 35
    for s in (-1, 1):
        lift = 40 * max(0, s * a) if walking or pose == "stamp" else 0
        if pose in ("ballet", "kick") and s > 0:
            lift = 42 + 16 * a
        pad(180 + s * (49 + lift * 0.46), 312 - lift, 66, 56)
    pad(180 + lean * 0.45, 217 + dip * 0.54, 202, 205 - round(dip))
    cx, cy = 180 + lean, 132 + dip + 4 * a
    pad(cx, cy, 214, 214)
    pad(cx, cy + 14, 174, 145, cream)
    for s in (-1, 1):
        pad(cx + s * 34, cy - 10, 95, 76, cream)
    if pink:
        for s in (-1, 1):
            pad(
                cx + 47 + s * 29,
                cy - 96 + s * 6,
                63,
                51,
                ("#ff587e", "#c81140", "#8f0b2a"),
            )
        pad(cx + 47, cy - 96, 30, 32, ("#ff7e90", "#d82850", "#a00c32"))
    for s in (-1, 1):
        x, y = cx + s * 37, cy + 8
        if face == "dizzy":
            star(d, x, y, 18, GOLD, t)
        elif blink or face in ("closed", "laugh"):
            d.arc(
                (x - 15, y - 9, x + 15, y + 7),
                0 if face != "laugh" else 180,
                180 if face != "laugh" else 360,
                INK,
                5,
            )
        else:
            if pose == "look":
                x += 8 * a
            dot(d, x, y, 12, INK, 15)
            dot(d, x - 3, y - 6, 4, WHITE)
            dot(d, x + 5, y + 6, 2, "#af663a")
            if face in ("mad", "sad"):
                d.line(
                    (x - 15 * s, y - 15, x + 15 * s, y - (30 if face == "mad" else 6)),
                    INK,
                    6,
                )
        if face in ("blush", "kiss", "happy", "laugh"):
            dot(d, cx + 57 * s, y + 27, 16, "#ff9d94", 8)
    y = cy + 45
    if face in ("grin", "yawn", "curious", "laugh", "kiss"):
        r = {"grin": 28, "laugh": 30, "kiss": 7, "curious": 11, "yawn": 22}[face]
        h = round(r * (0.75 + 0.17 * b))
        dot(d, cx, y, r, INK, h)
        if r > 15:
            dot(d, cx, y + h * 0.54, r * 0.62, "#fc7779", h * 0.3)
    elif face in ("sad", "mad"):
        d.arc((cx - 17, y, cx + 17, y + 18), 180, 360, INK, 4)
    else:
        d.arc((cx - 21, y - 13, cx + 21, y + 6), 5, 175, INK, 4)
    for s in (-1, 1):
        x, y = 102, 249 + 5 * a
        if pose in ("wave", "fan", "mirror", "launch", "magic", "play") and s > 0:
            x, y = 130 + 17 * u, 119 + 23 * a
        elif pose in (
            "stretch",
            "jump",
            "cheer",
            "startled",
            "lift",
            "catch",
            "ballet",
            "head",
            "drag",
        ):
            x, y = 124, 93 + 36 * b
        elif pose in ("shy", "kiss", "brush", "blow", "wobble"):
            x, y = 64 + 7 * a, 184 + 16 * s * u
        elif pose in ("sway", "crab", "dance", "swing", "skip", "stroll", "flight"):
            x, y = 134, 198 + s * 50 * a
        elif pose in (
            "type",
            "drum",
            "juggle",
            "shake",
            "write",
            "bounce",
            "spin",
            "strum",
            "cook",
            "toss",
        ):
            x, y = 66 + 12 * u, 215 + 36 * s * u
        elif pose in ("bite", "lick", "sip", "noodle", "spoon", "nibble"):
            x, y = 52, 204 + 22 * b
        elif pose in (
            "hug",
            "together",
            "heart",
            "offer",
            "read",
            "open",
            "share",
            "pass",
            "push",
            "smooch",
            "bump",
        ):
            x, y = 43 + 22 * b, 226 + 6 * a
        elif walking:
            x, y = 106, 214 + s * 42 * a
        d.line((180 + s * 86, 213, 180 + s * x, y), fur[1], 54)
        pad(180 + s * x, y, 64, 66)
    return img


def prop_image(kind, t):
    im = Image.new("RGBA", (128, 128))
    d = ImageDraw.Draw(im)
    line = d.line

    def box(x, y, r, b, c, rad=7):
        d.rounded_rectangle((x, y, r, b), rad, c)

    def ball(x, y, r, c, h=None):
        dot(d, x, y, r, c, h)

    green, brown, pink = "#4dbe82", "#984735", "#ff92a7"
    if kind == "heart":
        heart(d, 64, 60, 56, RED)
    elif kind == "star":
        star(d, 64, 64, 61, GOLD, t)
    elif kind == "letter":
        box(4, 23, 124, 105, "#ffdad0")
        line((7, 28, 64, 70, 121, 28), RED, 4)
        heart(d, 64, 65, 20, RED)
    elif kind == "laptop":
        box(8, 17, 120, 100, "#596484")
        box(11, 17, 117, 94, "#8395ad")
        heart(d, 64, 56, 16, WHITE)
        box(0, 94, 127, 105, "#414455")
    elif kind == "book":
        for x in (5, 64):
            box(x, 22, x + 59, 107, BLUE)
            box(x + 3, 13, x + 56, 98, WHITE)
            for j in range(4):
                line((x + 10, 31 + j * 14, x + 45, 31 + j * 14), "#8395ad", 4)
    elif kind == "mirror":
        box(56, 64, 72, 125, RED)
        ball(64, 48, 45, RED, 47)
        ball(64, 48, 37, "#a2e6ff", 39)
        line((42, 56, 70, 23), WHITE, 8)
    elif kind == "brush":
        box(15, 58, 119, 74, BLUE)
        for x in range(19, 55, 7):
            box(x, 38, x + 6, 62, WHITE)
    elif kind == "fan":
        d.pieslice((0, 7, 128, 141), 190, 350, pink)
        for i in range(5):
            line((64, 99, 6 + 29 * i, 53 - 24 * sin(pi * i / 4)), brown, 4)
    elif kind == "pillow":
        box(1, 20, 127, 112, "#a9e2ff", 23)
        star(d, 64, 65, 31, WHITE)
    elif kind == "paper":
        box(19, 16, 105, 106, WHITE)
        ball(62, 21, 43, "#ddd3c9", 15)
        ball(62, 21, 19, brown, 8)
        box(82, 42, 118, 124, "#e7f3fc")
    elif kind == "cube":
        for i in range(9):
            x, y = 12 + 35 * (i % 3), 12 + 35 * (i // 3)
            box(x, y, x + 34, y + 34, INK, 4)
            box(
                x + 3,
                y + 3,
                x + 31,
                y + 31,
                [RED, GOLD, BLUE, WHITE, green][(i + int(t * 2)) % 5],
                3,
            )
    elif kind == "car":
        box(21, 31, 93, 83, RED, 16)
        box(35, 39, 80, 63, WHITE)
        box(3, 62, 124, 94, RED, 12)
        for x in (29, 98):
            ball(x, 94, 17, INK)
            ball(x, 94, 7, WHITE)
    elif kind == "balloon":
        ball(64, 54, 48, RED, 54)
        ball(44, 31, 10, WHITE, 15)
        d.polygon([(64, 104), (52, 121), (76, 121)], RED)
    elif kind == "kite":
        d.polygon([(64, 3), (123, 48), (64, 123), (6, 48)], GOLD)
        d.polygon([(64, 3), (64, 123), (6, 48)], RED)
        line((6, 48, 122, 48), WHITE, 4)
    elif kind in (
        "ball",
        "soccer",
        "orange",
        "apple",
        "cookie",
        "donut",
        "melon",
        "pumpkin",
        "onigiri",
        "egg",
    ):
        ball(
            64,
            65,
            54,
            dict(
                apple=RED,
                soccer=WHITE,
                cookie="#cd8345",
                egg=WHITE,
                onigiri=WHITE,
                melon=green,
            ).get(kind, "#ff9023"),
        )
        if kind == "ball":
            line((10, 65, 117, 65), INK, 5)
            d.arc((44, 11, 84, 119), 0, 360, INK, 5)
        elif kind == "soccer":
            for i in range(5):
                ball(64 + 44 * sin(i * TAU / 5), 64 + 44 * cos(i * TAU / 5), 11, INK)
            ball(64, 64, 19, INK)
        elif kind in ("apple", "orange", "pumpkin"):
            ball(76, 12, 18, green, 9)
            if kind == "pumpkin":
                for x in (42, 86):
                    star(d, x, 56, 15, INK)
                d.arc((36, 64, 92, 96), 0, 180, INK, 7)
        elif kind == "egg":
            ball(64, 65, 27, GOLD)
        elif kind == "onigiri":
            box(42, 68, 86, 120, "#204a45")
        elif kind == "donut":
            ball(64, 65, 47, pink)
            ball(64, 65, 18, brown)
            ball(64, 65, 13, "#00000000")
        else:
            if kind == "melon":
                ball(64, 65, 46, RED)
            for i in range(8):
                ball(64 + 32 * sin(i * pi / 4), 65 + 32 * cos(i * pi / 4), 5, brown)
    elif kind == "shuttle":
        for i in range(3):
            ball(35 + 30 * i, 52, 15, [RED, GOLD, BLUE][i], 41)
        box(33, 85, 95, 110, INK)
    elif kind == "top":
        d.polygon([(8, 56), (120, 56), (64, 121)], BLUE)
        ball(64, 56, 56, GOLD, 17)
        box(55, 13, 73, 55, RED)
    elif kind == "weight":
        box(4, 57, 124, 71, INK)
        for x in (9, 93):
            box(x, 24, x + 26, 105, "#54698e")
    elif kind == "drum":
        box(10, 40, 118, 112, RED)
        ball(64, 41, 55, WHITE, 18)
        star(d, 64, 83, 19, GOLD)
    elif kind == "guitar":
        ball(38, 87, 36, brown)
        ball(60, 66, 26, brown)
        line((61, 66, 119, 8), GOLD, 13)
        ball(47, 78, 16, INK)
        line((28, 97, 119, 8), WHITE, 3)
    elif kind == "bell":
        box(57, 49, 71, 123, brown)
        ball(64, 40, 32, RED, 39)
        box(30, 34, 98, 49, GOLD)
    elif kind == "flute":
        box(0, 55, 127, 73, GOLD)
        for i in range(6):
            ball(14 + 18 * i, 64, 4, INK)
    elif kind in ("flower", "mill"):
        line((64, 45, 64, 127), green, 10)
        for i in range(6):
            v = i * pi / 3 + (t * 3 if kind == "mill" else 0)
            ball(
                64 + 31 * sin(v),
                50 + 31 * cos(v),
                18,
                [RED, BLUE, GOLD][i % 3] if kind == "mill" else pink,
            )
        ball(64, 50, 19, GOLD)
    elif kind in ("gift", "redbag", "lantern"):
        box(12, 13, 116, 114, RED, 38 if kind == "lantern" else 10)
        if kind == "gift":
            box(2, 12, 126, 44, pink)
            box(53, 9, 75, 114, GOLD)
        elif kind == "redbag":
            ball(64, 43, 20, GOLD)
        else:
            for y in (5, 106):
                box(39, y, 89, y + 13, GOLD)
            line((64, 33, 64, 95), GOLD, 8)
    elif kind == "plane":
        d.polygon([(0, 25), (127, 4), (55, 117), (46, 61)], "#ccedff")
        d.polygon([(46, 61), (127, 4), (65, 75), (55, 117)], BLUE)
    elif kind == "board":
        for x in (30, 98):
            ball(x, 83, 10, INK)
        box(0, 53, 127, 73, green)
    elif kind in ("ice", "candy"):
        if kind == "ice":
            d.polygon([(20, 45), (108, 45), (64, 127)], GOLD)
        else:
            line((64, 12, 64, 126), brown, 7)
        for i in range(3):
            ball(
                64,
                25 + 23 * i,
                26 if kind == "ice" else 18,
                [pink, WHITE, pink][i] if kind == "ice" else RED,
            )
    elif kind in ("tea", "mug", "soda"):
        if kind == "mug":
            ball(98, 70, 26, RED)
        else:
            line((67, 60, 81, 1), RED, 8)
        box(20, 31, 105, 118, {"tea": "#e8ad75", "soda": BLUE, "mug": RED}[kind], 17)
        ball(62, 34, 43, brown if kind == "mug" else WHITE, 10)
        if kind == "tea":
            for i in range(5):
                ball(34 + 14 * i, 96 + i % 2 * 9, 6, INK)
        else:
            heart(d, 62, 75, 18, WHITE)
    elif kind in ("rice", "noodle", "pot", "tangyuan"):
        ball(64, 60, 57, RED if kind == "pot" else BLUE, 50)
        ball(64, 58, 57, WHITE if kind == "rice" else GOLD, 22)
        for i in range(4):
            if kind == "noodle":
                line((46 + 10 * i, 55, 46 + 10 * i, 14 + 12 * sin(t * 2)), WHITE, 5)
            else:
                ball(
                    28 + i * 23,
                    49 + 8 * cos(i * 3),
                    12,
                    green if kind == "pot" else WHITE,
                )
    elif kind == "cake":
        box(11, 57, 117, 111, pink)
        box(9, 49, 119, 74, WHITE)
        line((64, 30, 64, 53), BLUE, 9)
        ball(64, 17, 7, GOLD, 12)
    elif kind == "leaf":
        d.polygon([(64, 2), (125, 100), (33, 119), (3, 86)], green)
        line((26, 50, 87, 104, 97, 61, 34, 111), WHITE, 5)
    elif kind == "mushroom":
        box(43, 43, 85, 116, WHITE)
        ball(64, 44, 60, RED, 34)
        for x in (32, 66, 98):
            ball(x, 41, 9, WHITE)
    elif kind == "snowman":
        ball(64, 85, 40, WHITE)
        ball(64, 39, 32, WHITE)
        box(32, 57, 99, 71, RED)
        for x in (53, 75):
            ball(x, 37, 4, INK)
    elif kind == "tree":
        box(53, 82, 75, 127, brown)
        for i in range(3):
            d.polygon(
                [
                    (64, 6 + i * 22),
                    (26 - i * 10, 60 + i * 22),
                    (102 + i * 10, 60 + i * 22),
                ],
                green,
            )
            ball(52 + i * 10, 41 + i * 23, 6, RED)
        star(d, 64, 15, 14, GOLD)
    else:
        raise ValueError(kind)
    return im


def frame(name, pink, phase, size=228):
    group, pose, face, item = SCENES[name]
    stage = Image.new("RGBA", (480, 480))
    d = ImageDraw.Draw(stage)
    t = phase * TAU
    a, b, u = sin(t), cos(t), sin(2 * t)

    def place(img, x, y, w, angle=0):
        w = max(2, round(w))
        img = img.resize((w, w), Image.Resampling.BILINEAR)
        if angle:
            img = img.rotate(angle, Image.Resampling.BILINEAR, expand=True)
        stage.alpha_composite(
            img, (round(x - img.width / 2), round(y - img.height / 2))
        )

    def prop(x, y, w=106, angle=0):
        place(prop_image(item, t), x, y, w, angle)

    if item == "moon":
        dot(d, 92, 72, 53, GOLD)
        dot(d, 114, 52, 44, "#00000000")
        for i in range(5):
            star(d, 175 + 65 * i, 53 + 21 * sin(t + i), 10 + 4 * cos(i + t), GOLD)
    if item == "rain":
        for i in range(15):
            x = 28 + 30 * i
            y = (i * 171 + phase * 960) % 460
            d.line((x, y, x - 9, y + 22), BLUE, 6)
    if item == "fireworks":
        for i in range(3):
            v = (phase + i / 3) % 1
            for j in range(12):
                star(
                    d,
                    93 + i * 146 + 89 * v * cos(j * pi / 6),
                    97 + 83 * v * sin(j * pi / 6),
                    10 * (1 - v),
                    [GOLD, RED, BLUE][i],
                )
    duo = group == "两个人"
    for k in range(2 if duo else 1):
        s = 1 if k else -1
        x, y, w, angle = 240, 269, 338, 0
        if duo:
            w, y = 231, 295
            x += s * 111
            if pose in ("smooch", "together", "bump"):
                x -= s * (31 + 29 * b)
            if pose == "dance":
                y -= s * 45 * a
                angle = 16 * u
            if pose == "cheer":
                y -= 70 * abs(a)
            if pose in ("stroll", "chase"):
                x += 46 * a
                y -= 24 * abs(u)
            if pose == "sleep":
                angle = s * 22
        elif pose in ("jump", "skip", "startled"):
            y -= abs(a) * 96
            angle = 9 * a
        elif pose in ("leap", "float", "run", "crab", "skate"):
            x += 70 * a
            y -= abs(u) * 42
            angle = 14 * b
        elif pose == "turn":
            w = round(255 + 83 * abs(b))
            angle = 18 * a
        elif pose == "roll":
            angle = 360 * phase
        elif pose == "handstand":
            angle = 180 + 11 * a
        elif pose == "swing":
            x += 70 * a
            y -= 25 * a * a
            for dx in (-136, 136):
                d.line((240 + dx, 0, x + dx, y + 102), "#ad7140", 9)
            d.line((x - 150, y + 103, x + 150, y + 103), "#ad7140", 21)
        elif pose in (
            "wobble",
            "shake",
            "sway",
            "twist",
            "ballet",
            "bow",
            "nap",
            "stamp",
        ):
            angle = 23 * a if pose != "nap" else 56 + 4 * a
        elif pose == "peek":
            x += 67 * a
            y += 50 * b
        elif pose == "idle":
            w += round(6 * a)
        if pose == "drag":
            y -= 40
            angle = 12 * a
        if pose == "flight":
            angle = 35 * u
        body = actor(pink ^ bool(k), pose, face, t + k * pi, 0.44 < phase < 0.49)
        if pose == "turn":
            body = body.resize((max(40, round(360 * abs(b))), 360))
            narrow = Image.new("RGBA", (360, 360))
            narrow.alpha_composite(body, ((360 - body.width) // 2, 0))
            body = narrow
        place(body, x, y, w, angle)
    if item in ("-", "moon", "rain", "fireworks", "swing"):
        pass
    elif pose == "pass":
        prop(240 + 99 * a, 235 - 94 * b * b, 81)
    elif pose == "share":
        prop(240 + 50 * a, 300, 86, 10 * a)
    elif pose == "heart":
        prop(240, 306, 114 + 20 * a)
    elif item in (
        "star",
        "heart",
        "petal",
        "snow",
        "autumn",
        "butterfly",
        "water",
        "bubble",
        "firefly",
        "note",
        "z",
        "steam",
        "tear",
    ):
        for i in range(7 if item != "tear" else 2):
            v = (phase + i / 7) % 1
            x = 240 + (-1 if i % 2 else 1) * (150 + 52 * sin(2 * i + t))
            y = 319 - 270 * v
            r = 6 + 16 * sin(pi * v)
            if item == "heart":
                heart(d, x, y, r, RED)
            elif item == "star":
                star(d, x, y, r, GOLD, t)
            elif item == "note":
                dot(d, x, y, r * 0.6, INK, r * 0.43)
                d.line(
                    (x + r * 0.45, y, x + r * 0.45, y - r * 1.6, x + r, y - r), INK, 5
                )
            elif item == "bubble":
                d.ellipse((x - r, y - r, x + r, y + r), "#adeaff", "#56b9ee", 3)
                dot(d, x - r * 0.35, y - r * 0.35, 4, WHITE)
            elif item == "z":
                d.line(
                    (x - r, y - r, x + r, y - r, x - r, y + r, x + r, y + r), BLUE, 5
                )
            elif item == "steam":
                d.arc((x - r, y - r, x + r, y + r), 195, 350, RED, 6)
            elif item == "tear":
                dot(d, 240 + (i * 2 - 1) * 48, 271 + 92 * v, 8, BLUE, 13)
            elif item == "butterfly":
                for side in (-1, 1):
                    dot(d, x + side * r * 0.5, y, r * (0.4 + 0.3 * u), RED, r)
            else:
                colors = {
                    "snow": "#ccefff",
                    "autumn": "#df7f15",
                    "water": BLUE,
                    "firefly": GOLD,
                    "petal": "#ff9eb5",
                }
                dot(d, x, 340 - y, r * 0.48, colors[item], r * 0.76)
    elif item == "foam":
        d.rounded_rectangle((53, 336, 427, 445), 48, "#89d4ed")
        for i in range(14):
            dot(d, 70 + i * 26, 335 + 10 * sin(i + t), 23, WHITE)
    elif item == "rope":
        d.arc(
            (70, 240 - 192 * b, 410, 251 + 192 * abs(b)),
            0 if b > 0 else 180,
            180 if b > 0 else 360,
            RED,
            7,
        )
    elif item in ("kite", "balloon"):
        px = 109 + 60 * a if pose != "launch" else 238 + 87 * a
        py = 85 + 20 * b if pose != "launch" else 305 - 255 * phase
        if pose != "launch":
            px = 386 + 21 * a
        d.line((px, py, 352 if pose != "launch" else 240, 223), INK, 3)
        prop(px, py, 127, 16 * a)
    elif pose == "juggle":
        for i in range(3):
            v = t + TAU * i / 3
            dot(d, 240 + 128 * sin(v), 184 - 133 * cos(v), 27, [GOLD, BLUE, RED][i])
    elif pose == "bounce":
        prop(365, 384 - 139 * abs(a), 94, 360 * phase)
    elif pose == "head":
        prop(240 + 36 * a, 67 - 19 * abs(u), 99, t * 35)
    elif pose == "kick":
        prop(359, 321 - 186 * abs(a), 99, 25 * b)
    elif pose == "toss":
        prop(240 + 143 * u, 313 - 246 * b * b, 104, phase * 360)
    elif pose == "launch":
        prop(49 + 385 * phase, 226 - 172 * phase, 94, -10 * a)
    elif pose == "spin":
        prop(240 + 89 * a, 386, 103, 21 * u)
    elif pose == "push":
        prop(189 + 90 * a, 379, 169)
    elif pose == "skate":
        prop(x, y + 131, 168, angle)
    elif pose == "lift":
        prop(240, 76 + 14 * b, 148)
    elif pose in ("mirror", "fan", "magic", "wave"):
        prop(378, 177 + 24 * u, 130, 24 * u)
    elif pose == "open":
        prop(240, 323 + 14 * b, 132 + 43 * a, 12 * u)
    elif pose == "catch":
        prop(240 + 145 * a, 65 + 110 * (1 - b), 105, 10 * b)
    elif pose == "type":
        prop(240, 353, 210)
    elif pose == "drum":
        prop(240, 363, 163)
        for side in (-1, 1):
            tip = (240 + 34 * side, 286 + 27 * u * side)
            d.line((240 + 80 * side, 275 + 25 * u * side, *tip), INK, 8)
            dot(d, *tip, 11, GOLD)
    elif pose == "write":
        prop(240, 344, 144)
        d.line((270 + 21 * a, 318 + 7 * u, 327 + 21 * a, 257 + 7 * u), INK, 12)
    elif pose == "cook":
        prop(240, 354, 160)
        for i in (0, 1):
            d.line((278 + 20 * a + i * 10, 349, 333 + 13 * u + i * 10, 261), INK, 5)
    elif pose == "sit":
        prop(358, 321, 94, 9 * a)
    elif pose == "shake":
        for side in (-1, 1):
            prop(240 + 120 * side, 290 + 49 * u * side, 108, 24 * b)
    elif pose == "strum":
        prop(240, 311, 166, 12 * u)
    elif pose in ("play", "brush"):
        prop(290 + 29 * u, 263, 147, 8 * a)
    elif pose == "spoon":
        prop(223, 347, 130)
        tip = (257 + 17 * a, 292 + 33 * b)
        d.line((*tip, 342, 302 + 26 * b), INK, 9)
        dot(d, *tip, 16, WHITE, 10)
    elif pose in ("sip", "nibble", "lick", "bite", "noodle"):
        prop(240 + 9 * a, 312 + 21 * b, 108, 10 * u)
    else:
        prop(240, 317 + 12 * b, 153 + 13 * a, 6 * a)
    out = stage.resize((size, size), Image.Resampling.LANCZOS)
    out.putalpha(out.getchannel("A").point(lambda v: 255 if v >= 128 else 0))
    return out


SCENES.update(
    {
        "悬空": ("系统", "drag", "curious", "-"),
        "飞行": ("系统", "flight", "curious", "-"),
    }
)
