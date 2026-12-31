"""BOSS 机制数据 + 俯视图场景构建（纯 Python，不依赖 Qt，方便测试）。

坐标约定：俯视 2D，BOSS 在原点 (0, 0)，面向 +y（屏幕下方 = 玩家一侧）；
单位 = 尺（游戏内距离）。场景每帧由 build_scene(mech, t) 算出：
  - shapes   : 技能范围（扇形/圆/矩形/环/护盾/小怪…）
  - players  : 3 个玩家点的位置、拖尾、起跳高度、状态
  - marks    : 安全点
  - arrows   : 起点 → 安全点 的躲避方向
  - badges   : 文字气泡（停手/减伤/打断/驱散/扶摇…）
  - bar      : 读条条（读条中/已打断/已结束）
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import yaml

ARENA_R = 24.0          # 场地半径（尺）
CYCLE = 5.2             # 一轮动画时长（秒）

# 3 个玩家初始站位（BOSS 正面 / 南侧）
STARTS = [(0.0, 13.0), (-9.0, 15.0), (9.0, 15.0)]

TYPE_INFO = {
    "cone": {
        "label": "扇形",
        "desc": "BOSS 面向的扇形范围重击，站在里面会吃满伤害或被推飞。",
        "dodge": "绕到 BOSS 背后，或侧移出扇形；别把面向带向队友。",
    },
    "circle": {
        "label": "圆形",
        "desc": "以 BOSS（或点名玩家）为中心的圆形范围伤害。",
        "dodge": "离开红圈到圈外，远程可以卡在圈边继续输出。",
    },
    "rect": {
        "label": "直线",
        "desc": "沿直线冲撞/贯穿的路径伤害。",
        "dodge": "向左右两侧闪开，离开路径后再回位。",
    },
    "donut": {
        "label": "环形",
        "desc": "外圈爆炸、贴身安全（或相反）的环形范围。",
        "dodge": "看到外圈就贴近 BOSS 进内圈。",
    },
    "spread": {
        "label": "点名分散",
        "desc": "多名玩家脚下出现红圈，重叠会互相炸到。",
        "dodge": "被点名的人互相拉开距离，出人群，炸完再回。",
    },
    "stack": {
        "label": "分摊",
        "desc": "需要多人共同站进圈里分担的伤害。",
        "dodge": "全队进圈分摊，别单人硬吃。",
    },
    "raid": {
        "label": "全团",
        "desc": "全团范围伤害，躲不掉只能减伤。",
        "dodge": "开减伤/无敌，治疗抬血，血量不健康先别硬吃。",
    },
    "jump": {
        "label": "跳跃",
        "desc": "地面扩散的伤害/击飞圈，需要跳起来规避。",
        "dodge": "读条到点扶摇或二段跳，别提前也别跳晚。",
    },
    "interrupt": {
        "label": "打断",
        "desc": "BOSS 读条，不打断会出大事（群体掉精/秒人/召唤）。",
        "dodge": "用控制/打断技能在读条结束前打断。",
    },
    "dispel": {
        "label": "驱散",
        "desc": "BOSS 增益或队友减益（流血/减疗/反伤）。",
        "dodge": "阴阳术退散/特制金创药等驱散技能及时驱散。",
    },
    "reflect": {
        "label": "反伤",
        "desc": "BOSS 带反伤护盾，打它等于打自己。",
        "dodge": "停手等护盾消失，别让持续伤害把自己弹死。",
    },
    "adds": {
        "label": "小怪",
        "desc": "BOSS 召唤小怪，不处理会叠伤害/回血。",
        "dodge": "转火/群攻清掉，别让它们叠起来。",
    },
    "heal": {
        "label": "回血",
        "desc": "BOSS 持续回血/叠减伤，需要把精神打空压制。",
        "dodge": "多带打精技能，优先把精神打空，否则一直回血。",
    },
    "cart": {
        "label": "马车巡逻",
        "desc": "马车从门口出现，逆时针绕圈，每一圈放出一只小怪（弓-弓-甲士-甲士）。",
        "dodge": "带散阵枪的人用散阵枪秒马车；失败则由弓手冲炎枪清精力，第一波甲士第一个人落黑煞、第二波第二个人落黑煞。",
    },
    "leap": {
        "label": "击退+跳圈",
        "desc": "先击退玩家，再选远程脚下出圈并跳过去造成伤害（高阶留下残留圈）。",
        "dodge": "被击退先远离；出圈后读天珠，别站在圈里。",
    },
    "solo_jump": {
        "label": "单人接圈/跳",
        "desc": "只需要 1 名玩家进圈跳起/接住（如阿依努尔油罐），其他人在圈外待命，不需要跟着跳。",
        "dodge": "指定 1 人进圈二段跳接住；其他人留在圈外别跳（如油罐：1 人接住，引燃读条时选中 BOSS 二段跳丢罐）。",
    },
    "wolf": {
        "label": "黑煞落贪狼（点名圈→白破→波纹→地裂）",
        "desc": "点名一名玩家脚下出红圈，秦雷跳向圈内落地击倒并出现白破；没进真元连闪的话，落地后放 3 道定向波纹（碰到受伤），波纹结束后点名地裂追人。",
        "dodge": "被点名先走出红圈，同时趁白破打技能（白2天诛/阴阳，白3可帝骖+黑煞进真元）；没进真元就躲开 3 道波纹；波纹结束被地裂点名的人带着绕场溜或滞空躲。",
    },
    "chase": {
        "label": "点名追击",
        "desc": "点名一名玩家后持续追击，被追上吃高额伤害。",
        "dodge": "被点名的人带着绕场跑，或跳到空中滞空躲避。",
    },
    "quad_circle": {
        "label": "四方向圈",
        "desc": "场地按四个方向出现多个圈，BOSS 依次进入其中几个圈并召唤小怪/转阶段；需按正确顺序处理。",
        "dodge": "先按蓝破顺序击杀小怪，再按提示踩正确白圈；看动图里高亮的方向，别站错圈。",
    },
    "disarm": {
        "label": "巧蛛八手（隐身缴械·真身判断）",
        "desc": "卫栖梧喊话后隐身再出现，依次点名最近玩家造成缴械并把武器打落到周围；需先停手看普攻伤害判断真身/假身，真身用蓝3破。",
        "dodge": "第一时间停手，看伤害数字判定真身/假身；真身由指挥打蓝3破，被缴械者站到自己掉落的武器上拾回。",
    },
    "named_dash": {
        "label": "返首刀（连续点名冲刺3/5次）",
        "desc": "BOSS 依次点名玩家并冲刺到其位置，落地对7尺范围造成伤害并大量扣耐力，连续释放3/5次，每人都会被点到。",
        "dodge": "被点名的人提前离开原位，冲刺落点 circle 出现后侧移躲开；耐力空时无需在意。",
    },
}

# 身后站位自动识别（除主T外站 BOSS 背后）
_STANCE_RE = re.compile(
    r"(?:一仇|主T)[^。；\n]{0,12}(?:拉背对|背对)|"
    r"(?:都)?(?:要)?去(?:boss|BOSS)?背后(?:规避|抱团|输出)|"
    r"(?:其他|另外|其余)[^。；\n]{0,12}(?:背后|身后)(?:抱团|规避|输出)|"
    r"(?:站|站在|让boss面朝场外)[^。；\n]{0,10}背后|"
    r"面朝场外[^。；\n]{0,10}背后"
)


def detect_stance(mech: dict) -> str:
    """从机制/躲避文本识别『除主T外站 BOSS 身后』类站位要求。"""
    blob = " ".join(str((mech or {}).get(k) or "") for k in ("text", "dodge", "extra"))
    if _STANCE_RE.search(blob):
        return "除主T外站 BOSS 身后（主T拉背对，其余人背后抱团/输出）"
    return ""

STD_PHASES = [("stand", "① 站位"), ("telegraph", "② 预警"), ("move", "③ 躲避"), ("safe", "④ 安全")]
DURATION = {"cart": 16.0, "leap": 7.6, "chase": 7.6, "wolf": 11.0,
            "disarm": 8.4, "named_dash": 9.0}


def duration_of(mech) -> float:
    """该机制一段动图的循环时长（秒）。"""
    return float(DURATION.get((mech or {}).get("type"), CYCLE))

# 阶段：站位 → 预警 → 躲避 → 安全
PHASES = (
    ("stand", "站位", 0.0, 1.0),
    ("telegraph", "预警", 1.0, 2.2),
    ("move", "躲避", 2.2, 3.4),
    ("safe", "安全", 3.4, CYCLE),
)

MOVE_TYPES = {"cone", "circle", "rect", "donut", "spread", "stack"}
MARK_TEXT = {
    "cone": "绕背", "circle": "圈外", "rect": "离开路径",
    "donut": "贴身", "spread": "分散", "stack": "分摊点",
}


def _load_yaml(path):
    p = Path(path)
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def normalize_mech(it: dict) -> dict:
    """把一条机制 dict 补全默认值（text/dodge 缺省取类型说明）。"""
    mtype = it.get("type", "circle")
    info = TYPE_INFO.get(mtype, TYPE_INFO["circle"])
    return {
        "name": it.get("name", "机制"),
        "type": mtype,
        "params": dict(it.get("params") or {}),
        "cast": it.get("cast"),
        "text": it.get("text") or info["desc"],
        "dodge": it.get("dodge") or info["dodge"],
        "extra": it.get("extra") or "",
        "verify": bool(it.get("verify", False)),
        "stance": it.get("stance") or detect_stance(it),
    }


def load_mechanics(path) -> dict:
    """读取 data/mechanics.yaml -> {boss名: [机制, ...]}。"""
    data = _load_yaml(path)
    out = {}
    for boss_name, items in (data.get("bosses") or {}).items():
        out[boss_name] = [normalize_mech(it) for it in (items or [])]
    return out


def resolve_route_mechanics(route: dict, boss_mechanics: list) -> list:
    """按打法解析机制列表。

    route["mechanics"] 可以是：
      - 省略 / 空：用该 BOSS 全部机制；
      - 字符串：引用 mechanics.yaml 里同名的机制；
      - dict：内联机制（可只写 name/type/params/text/dodge）。
    route["extra_mechanics"] 里的内联机制会追加在后面。
    """
    base = list(boss_mechanics or [])
    by_name = {m["name"]: m for m in base}
    refs = (route or {}).get("mechanics")
    if not refs:
        out = list(base)
    else:
        out = []
        for ref in refs:
            if isinstance(ref, str):
                m = by_name.get(ref)
                if m:
                    out.append(m)
            elif isinstance(ref, dict):
                out.append(normalize_mech(ref))
    seen = {m["name"] for m in out}
    for it in (route or {}).get("extra_mechanics") or []:
        m = normalize_mech(it)
        if m["name"] not in seen:
            out.append(m)
            seen.add(m["name"])
    return out


def phase_at(t: float):
    tt = float(t) % CYCLE
    for key, label, a, b in PHASES:
        if a <= tt < b:
            return key, label, (tt - a) / (b - a), tt
    return "safe", "安全", 1.0, tt


def _clamp(x: float, y: float, r: float = ARENA_R - 2.0):
    d = math.hypot(x, y)
    if d > r and d > 0:
        x, y = x * r / d, y * r / d
    return (x, y)


def _lerp(a, b, e: float):
    return (a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e)


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _safe_points(mtype: str, params: dict):
    """返回 3 个安全点；不需要走位的类型返回 None。"""
    if mtype == "cone":
        return [(-6.0, -9.0), (6.0, -9.0), (0.0, -12.0)]
    if mtype == "circle":
        R = float(params.get("radius", 10))
        if params.get("target") == "player":
            tx, ty = STARTS[0]
            return [
                _clamp(tx + 9.0, ty + 7.0),
                _clamp(-(R + 9), 19.0),
                _clamp(R + 9, 19.0),
            ]
        d = min(R + 6.5, ARENA_R - 2.0)
        return [(-d * 0.62, d * 0.78), (d * 0.62, d * 0.78), (0.0, d)]
    if mtype == "rect":
        w = float(params.get("width", 6))
        sx = w / 2 + 5.0
        return [(-sx, 9.0), (sx, 9.0), (-sx - 4.0, 15.0)]
    if mtype == "donut":
        inner = float(params.get("inner", 8))
        d = max(4.2, inner - 3.0)
        return [(d, 0.0), (-d * 0.5, d * 0.87), (-d * 0.5, -d * 0.87)]
    if mtype == "spread":
        return [(-13.0, 18.5), (0.0, 21.0), (13.0, 18.5)]
    if mtype == "stack":
        tx, ty = STARTS[0]
        return [(tx - 1.6, ty), (tx + 1.6, ty), (tx, ty + 2.4)]
    if mtype == "quad_circle":
        # 安全点落在四个圈之间的斜向空隙
        return [(-14.0, -14.0), (14.0, -14.0), (0.0, -19.0)]
    return None


def _route(mtype: str, params: dict, i: int, start, safe) -> list:
    """从 start 到 safe 的折线路径（含起终点）。扇形需要先侧移出范围再绕背。"""
    if mtype == "cone":
        R = float(params.get("radius", 14))
        side = -1.0 if i in (0, 1) else 1.0
        if i == 0:
            return [start, (side * (R + 4.0), start[1]), safe]
        return [start, (side * (R + 4.0), start[1] - 2.0), safe]
    return [start, safe]


def _route_pos(route: list, e: float):
    e = max(0.0, min(1.0, e))
    n = len(route) - 1
    if n <= 1:
        return _lerp(route[0], route[-1], e)
    seg = min(n - 1, int(e * n))
    local = e * n - seg
    return _lerp(route[seg], route[seg + 1], local)


def _shapes(mtype: str, params: dict) -> list:
    shapes = []
    if mtype == "cone":
        shapes.append({
            "kind": "sector", "center": (0.0, 0.0),
            "dir": float(params.get("dir", 90)),
            "angle": float(params.get("angle", 120)),
            "radius": float(params.get("radius", 14)),
        })
    elif mtype == "circle":
        center = STARTS[0] if params.get("target") == "player" else (0.0, 0.0)
        shapes.append({"kind": "circle", "center": center, "radius": float(params.get("radius", 10))})
    elif mtype == "rect":
        shapes.append({
            "kind": "rect", "origin": (0.0, 0.0),
            "dir": float(params.get("dir", 90)),
            "width": float(params.get("width", 6)),
            "length": min(float(params.get("length", 24)), ARENA_R),
        })
    elif mtype == "donut":
        shapes.append({
            "kind": "ring", "center": (0.0, 0.0),
            "inner": float(params.get("inner", 8)),
            "outer": float(params.get("outer", 18)),
        })
    elif mtype == "spread":
        R = float(params.get("radius", 5))
        for p in STARTS:
            shapes.append({"kind": "circle", "center": p, "radius": R, "owner": "player"})
    elif mtype == "stack":
        shapes.append({
            "kind": "circle", "center": STARTS[0],
            "radius": float(params.get("radius", 6)), "owner": "player", "stack": True,
        })
    elif mtype == "jump":
        shapes.append({"kind": "circle", "center": STARTS[0], "radius": float(params.get("radius", 7)), "jump": True})
    elif mtype == "raid":
        shapes.append({"kind": "circle", "center": (0.0, 0.0), "radius": ARENA_R})
    elif mtype == "reflect":
        shapes.append({"kind": "shield", "center": (0.0, 0.0), "radius": 4.6})
    elif mtype == "dispel":
        shapes.append({"kind": "debuff", "center": STARTS[0], "radius": 2.6})
    elif mtype == "adds":
        n = int(params.get("count", 3))
        for k in range(n):
            ang = math.radians(90 + (k - (n - 1) / 2.0) * 55.0)
            shapes.append({
                "kind": "add", "center": (math.cos(ang) * 9.5, math.sin(ang) * 9.5),
                "radius": 1.7, "idx": k,
            })
    elif mtype == "heal":
        shapes.append({"kind": "heal", "center": (0.0, 0.0), "radius": 5.2})
    elif mtype == "quad_circle":
        n = int(params.get("count", 4))
        R = float(params.get("radius", 6.5))
        dist = float(params.get("distance", 13.0))
        active = int(params.get("active", 0))
        for k in range(n):
            ang = math.radians(90.0 + k * 360.0 / n)
            shapes.append({
                "kind": "circle",
                "center": (math.cos(ang) * dist, math.sin(ang) * dist),
                "radius": R,
                "color": "warn" if k == active else "info",
                "dashed": k != active,
                "label": str(k + 1),
            })
    return shapes


def _scene_standard(mech: dict, t: float, names=None) -> dict:
    """通用类型（cone/circle/...）的一帧场景。"""
    names = list(names or ["你", "队友A", "队友B"])[:3]
    while len(names) < 3:
        names.append(f"玩家{len(names) + 1}")
    mtype = (mech or {}).get("type", "circle")
    params = (mech or {}).get("params") or {}
    info = TYPE_INFO.get(mtype, TYPE_INFO["circle"])
    phase, label, frac, tt = phase_at(t)

    starts = list(STARTS)
    safes = _safe_points(mtype, params)
    shapes = _shapes(mtype, params)
    stance = bool(mech.get("stance"))
    # 需要「除主T外站 BOSS 身后」：主T留正面，另外两名玩家真实跑动到背后安全区
    if stance:
        shapes.append({"kind": "behind", "center": (0.0, 0.0), "radius": 11.0, "dir": 90.0})
        safes = [starts[0], (-6.2, -9.2), (6.2, -9.2)]
    # 四方向圈按时间依次高亮 BOSS 进入的圈
    if mtype == "quad_circle":
        n = int(params.get("count", 4))
        active = int(frac * n) % n
        for sh in shapes:
            if "label" in sh:
                k = int(sh["label"]) - 1
                sh["color"] = "warn" if k == active else "info"
                sh["dashed"] = k != active

    pulse = 0.5 + 0.5 * math.sin(tt * 13.0)
    if phase == "stand":
        shape_alpha = 0.0
    elif phase == "telegraph":
        shape_alpha = 0.62 + 0.38 * pulse
    elif phase == "move":
        if mtype in ("interrupt", "dispel", "reflect", "adds", "raid", "jump", "heal"):
            shape_alpha = 0.7
        else:
            shape_alpha = max(0.0, 0.75 * (1.0 - frac))
    else:
        if mtype == "reflect":
            shape_alpha = 0.0 if ("驱散" in str((mech or {}).get("dodge") or "")) else 0.4
        elif mtype == "adds":
            shape_alpha = 0.0
        elif mtype == "heal":
            shape_alpha = 0.45
        else:
            shape_alpha = 0.1

    adds_alpha = 0.0
    if mtype == "adds":
        if phase == "telegraph":
            adds_alpha = 1.0
        elif phase == "move":
            adds_alpha = max(0.0, 1.0 - frac)
        elif phase == "safe":
            adds_alpha = 0.0
        elif phase == "stand":
            adds_alpha = 0.0

    # ---- 玩家 ----
    players = []
    arrows = []
    marks = []
    badges = []
    moved = False
    for i in range(3):
        start = starts[i]
        route = None
        if safes:
            if math.hypot(safes[i][0] - start[0], safes[i][1] - start[1]) > 0.5:
                moved = True
            route = _route(mtype, params, i, start, safes[i])
        lift = 0.0
        trail = []
        if safes:
            if phase in ("stand", "telegraph"):
                pos = start
                state = "idle" if phase == "stand" else "danger"
            elif phase == "move":
                e = _ease(frac)
                pos = _route_pos(route, e)
                state = "moving"
                trail = [_route_pos(route, e * k / 4.0) for k in range(4)]
            else:
                pos = safes[i]
                state = "safe"
        else:
            pos = start
            if mtype == "jump":
                if phase in ("stand", "telegraph"):
                    state = "idle" if phase == "stand" else "danger"
                elif phase == "move":
                    u = min(1.0, frac / 0.7)
                    lift = math.sin(math.pi * u)
                    state = "jumping"
                else:
                    state = "safe"
            else:
                state = "idle" if phase == "stand" else ("danger" if phase == "telegraph" else "safe")
        players.append({
            "name": names[i], "pos": pos, "start": start, "safe": safes[i] if safes else start,
            "trail": trail, "lift": lift, "state": state,
        })

    # ---- 安全点 / 箭头 ----
    if safes and moved:
        if phase in ("telegraph", "move", "safe"):
            for i in range(3):
                txt = MARK_TEXT.get(mtype, "安全")
                if stance:
                    txt = "主T拉背对" if i == 0 else "站BOSS身后"
                elif mtype == "circle" and params.get("target") == "player":
                    txt = "带出人群" if i == 0 else "远离点名"
                marks.append({"pos": safes[i], "text": txt, "alpha": 0.5 if phase == "telegraph" else 1.0})
                if phase == "move":
                    arrows.append({"pts": _route(mtype, params, i, starts[i], safes[i]),
                                   "alpha": max(0.0, 1.0 - frac * 0.6)})
                elif phase == "telegraph":
                    arrows.append({"pts": _route(mtype, params, i, starts[i], safes[i]), "alpha": 0.35})

    # ---- 文字气泡 ----
    def _player_badges(text, kind):
        for k, pl in enumerate(players):
            badges.append({
                "pos": (pl["pos"][0], pl["pos"][1] - 2.6 - (k % 2) * 2.0),
                "text": text, "kind": kind,
            })

    if stance:
        badges.append({"pos": (players[0]["pos"][0], players[0]["pos"][1] - 2.6),
                       "text": "主T", "kind": "warn"})
        for pl in players[1:]:
            badges.append({"pos": (pl["pos"][0], pl["pos"][1] - 2.6),
                           "text": "背后", "kind": "ok"})
    if mtype == "raid" and phase in ("move", "safe"):
        _player_badges("减伤/无敌", "info")
    elif mtype == "reflect":
        # 破剑八刀：可驱散，必须明确画出驱散动作而不是笼统「停手」
        dispellable = "驱散" in str((mech or {}).get("dodge") or "")
        if dispellable:
            if phase == "telegraph":
                badges.append({"pos": (0.0, -5.2), "text": "BOSS反伤盾 → 驱散", "kind": "warn"})
            elif phase in ("move", "safe"):
                shapes.append({"kind": "heal", "center": (0.0, 0.0), "radius": 5.6})
                badges.append({"pos": (0.0, -5.2), "text": "阴阳术驱散 ✓", "kind": "ok"})
                badges.append({"pos": (players[0]["pos"][0], players[0]["pos"][1] - 2.6),
                               "text": "驱散", "kind": "ok"})
        elif phase in ("move", "safe"):
            _player_badges("停手", "warn")
    elif mtype == "jump" and phase == "move":
        _player_badges("扶摇/二段跳", "info")
    elif mtype == "interrupt":
        if phase == "telegraph":
            badges.append({"pos": (0.0, -5.0), "text": "读条中…", "kind": "warn"})
        elif phase in ("move", "safe"):
            badges.append({"pos": (0.0, -5.0), "text": "已打断 ✓", "kind": "ok"})
            badges.append({"pos": (players[0]["pos"][0], players[0]["pos"][1] - 2.6), "text": "打断!", "kind": "ok"})
    elif mtype == "dispel":
        if phase == "telegraph":
            badges.append({"pos": (players[0]["pos"][0], players[0]["pos"][1] - 2.6), "text": "中debuff", "kind": "warn"})
        elif phase in ("move", "safe"):
            badges.append({"pos": (players[0]["pos"][0], players[0]["pos"][1] - 2.6), "text": "驱散 ✓", "kind": "ok"})
    elif mtype == "adds":
        if phase == "telegraph":
            badges.append({"pos": (0.0, -4.4), "text": "召唤小怪", "kind": "warn"})
        elif phase == "move":
            badges.append({"pos": (0.0, -4.4), "text": "转火/群攻", "kind": "info"})
    elif mtype == "heal":
        if phase in ("telegraph", "move", "safe"):
            badges.append({"pos": (0.0, -5.6), "text": "回血中 → 打空精", "kind": "warn"})

    # ---- 读条条 ----
    bar = None
    cast = (mech or {}).get("cast")
    if mtype == "interrupt":
        cast = float(cast or params.get("cast") or 2.5)
    if cast:
        cast = float(cast)
        if phase == "stand":
            bar = {"value": 0.0, "state": "idle", "label": f"读条 {cast:g}s"}
        elif phase == "telegraph":
            bar = {"value": frac, "state": "casting", "label": f"读条 {cast:g}s"}
        elif mtype == "interrupt":
            bar = {"value": 1.0, "state": "interrupted", "label": "已打断"}
        else:
            bar = None

    return {
        "type": mtype, "label": info["label"], "desc": info["desc"], "dodge": info["dodge"],
        "t": tt, "phase": phase, "phase_label": label, "phase_frac": frac,
        "arena_r": ARENA_R, "boss": (0.0, 0.0),
        "shapes": shapes, "shape_alpha": round(shape_alpha, 3), "pulse": round(pulse, 3),
        "adds_alpha": round(adds_alpha, 3),
        "players": players, "marks": marks, "arrows": arrows, "badges": badges, "bar": bar,
        "moved": moved, "duration": CYCLE, "phases": list(STD_PHASES),
    }


# =====================================================================
# 专用动图：马车（cart）/ 暗狼蚀日（leap）/ 地裂（chase）
# 说明：同一套 scene 结构（shapes / players / badges / phases / duration），由 canvas 统一绘制。
# =====================================================================

def _pt(deg: float, r: float):
    a = math.radians(deg)
    return (math.cos(a) * r, math.sin(a) * r)


def _names3(names):
    out = [str(n) for n in (names or []) if n][:3]
    while len(out) < 3:
        out.append(f"玩家{len(out) + 1}")
    return out


def _mk_player(name, pos, state="idle", start=None, safe=None, trail=None, lift=0.0):
    return {"name": name, "pos": pos, "start": start or pos, "safe": safe or pos,
            "trail": trail or [], "lift": lift, "state": state}


def _scene_wrap(mtype, tt, dur, key, label, frac, phases, shapes, players, badges,
                boss=(0.0, 0.0), marks=None, arrows=None, bar=None, shape_alpha=1.0, pulse=0.5,
                moved=True, adds_alpha=1.0):
    info = TYPE_INFO.get(mtype, TYPE_INFO["circle"])
    return {
        "type": mtype, "label": info["label"], "desc": info["desc"], "dodge": info["dodge"],
        "t": tt, "duration": dur, "phase": key, "phase_label": label, "phase_frac": frac,
        "phases": phases, "arena_r": ARENA_R, "boss": boss,
        "shapes": shapes, "shape_alpha": shape_alpha, "pulse": round(pulse, 3),
        "adds_alpha": adds_alpha, "players": players, "marks": marks or [],
        "arrows": arrows or [], "badges": badges or [], "bar": bar, "moved": moved,
    }


def _scene_cart(mech, t, names=None):
    """秦雷·马车：门口出车 → 逆时针绕圈，每圈放一只小怪（弓-弓-甲士-甲士）→ 散阵枪秒车 → 失败兜底。"""
    params = (mech or {}).get("params") or {}
    names = _names3(names)
    laps = int(params.get("laps", 4) or 4)
    add_names = [str(x) for x in (params.get("adds") or ["弓手", "弓手", "甲士", "甲士"])]
    while len(add_names) < laps:
        add_names.append("小怪")
    add_names = add_names[:laps]

    RING = 13.0
    T_GATE, LAP = 1.4, 2.5
    T_PATROL = T_GATE + laps * LAP            # 11.4
    T_SPEAR = T_PATROL + 2.2                  # 13.6
    T_DESTROY = T_PATROL + 1.2                # 12.6
    DUR = 16.0
    tt = float(t) % DUR
    phases = [("gate", "① 门口出车"), ("patrol", "② 绕圈·每圈出怪"),
              ("spear", "③ 散阵枪秒车"), ("fail", "④ 失败兜底")]
    if tt < T_GATE:
        key, label, frac = "gate", phases[0][1], tt / T_GATE
    elif tt < T_PATROL:
        key, label, frac = "patrol", phases[1][1], (tt - T_GATE) / (T_PATROL - T_GATE)
    elif tt < T_SPEAR:
        key, label, frac = "spear", phases[2][1], (tt - T_PATROL) / (T_SPEAR - T_PATROL)
    else:
        key, label, frac = "fail", phases[3][1], (tt - T_SPEAR) / (DUR - T_SPEAR)
    pulse = 0.5 + 0.5 * math.sin(tt * 9.0)

    shapes = [{"kind": "gate", "center": (0.0, -ARENA_R + 1.8), "width": 7.5},
              {"kind": "route", "radius": RING, "start_deg": -90.0, "ccw": True}]

    gate_in = (0.0, -ARENA_R + 2.8)
    ring_top = (0.0, -RING)
    cart_pos = None
    cart_lap = -1
    if key == "gate":
        cart_pos = _lerp(gate_in, ring_top, _ease(frac))
    elif key == "patrol":
        prog = (tt - T_GATE) / LAP            # 0..laps
        cart_lap = min(laps - 1, int(prog))
        cart_pos = _pt(-90.0 - 360.0 * prog, RING)
    elif key == "spear" and tt < T_DESTROY:
        cart_pos = ring_top
    if cart_pos is not None:
        shapes.append({"kind": "cart", "center": cart_pos, "radius": 2.4, "alpha": 1.0})

    spots = [(-10.6, -14.8), (10.6, -14.8), (-13.2, -7.6), (13.2, -7.6), (-4.2, -17.8), (4.2, -17.8)]
    adds = []
    seen = {}
    marks = "①②③④⑤⑥"   # 同名小怪按出场顺序编号
    for k in range(laps):
        t_spawn = T_GATE + (k + 1) * LAP
        if tt < t_spawn:
            continue
        pos = spots[k % len(spots)]
        nm = add_names[k]
        seen[nm] = seen.get(nm, 0) + 1
        tag = marks[(seen[nm] - 1) % len(marks)]
        shapes.append({"kind": "add", "center": pos, "radius": 2.1, "label": f"{nm}{tag}",
                       "alpha": 1.0, "pulse": pulse})
        adds.append((nm, pos, k))
        age = tt - t_spawn
        if age < 0.7:
            shapes.append({"kind": "burst", "center": pos, "radius": 2.0 + age * 6.0,
                           "alpha": max(0.0, 1.0 - age / 0.7), "color": "info"})

    caster_start = (-10.4, 6.4)
    caster_pos = (3.0, -7.0)
    if key == "spear":
        if 0.8 <= tt - T_PATROL < 1.2:
            a = (tt - T_PATROL - 0.8) / 0.4
            shapes.append({"kind": "beam", "p1": caster_pos, "p2": ring_top, "alpha": 0.35 + 0.65 * a})
        if tt >= T_DESTROY:
            age = tt - T_DESTROY
            shapes.append({"kind": "burst", "center": ring_top, "radius": 2.0 + age * 9.0,
                           "alpha": max(0.0, 1.0 - age / (T_SPEAR - T_DESTROY + 0.5)), "color": "ok"})

    players = []
    stand_you, stand_b = (0.0, 7.8), (10.4, 6.4)
    if key in ("gate", "patrol"):
        players = [_mk_player(names[0], stand_you, "idle"),
                   _mk_player(names[1], caster_start, "idle"),
                   _mk_player(names[2], stand_b, "idle")]
    elif key == "spear":
        if tt - T_PATROL < 0.8:
            e = _ease((tt - T_PATROL) / 0.8)
            cpos = _lerp(caster_start, caster_pos, e)
            trail = [_lerp(caster_start, caster_pos, e * k / 4.0) for k in range(4)]
            st = "moving"
        else:
            cpos, trail = caster_pos, []
            st = "safe" if tt >= T_DESTROY else "danger"
        players = [_mk_player(names[0], stand_you, "idle"),
                   _mk_player(names[1], cpos, st, start=caster_start, safe=caster_pos, trail=trail),
                   _mk_player(names[2], stand_b, "idle")]
    else:
        players = [_mk_player(names[0], stand_you, "idle"),
                   _mk_player(names[1], caster_pos, "safe", start=caster_start, safe=caster_pos),
                   _mk_player(names[2], stand_b, "idle")]

    badges = []
    if key in ("gate", "patrol"):
        badges.append({"pos": (caster_start[0], caster_start[1] - 3.2), "text": "带散阵枪", "kind": "info"})
    if key == "gate":
        badges.append({"pos": (0.0, -ARENA_R + 5.0), "text": "马车从门口出现", "kind": "warn"})
    if key == "patrol":
        if cart_pos is not None:
            badges.append({"pos": (0.0, -17.6), "text": f"第 {cart_lap + 1} 圈", "kind": "info"})
        age = (tt - T_GATE) % LAP
        if age < 0.9:
            idx_sp = min(laps - 1, int((tt - T_GATE) / LAP))
            nm_sp = add_names[idx_sp]
            tag_sp = marks[(add_names[:idx_sp + 1].count(nm_sp) - 1) % len(marks)]
            badges.append({"pos": (0.0, -ARENA_R + 5.0), "text": f"放出：{nm_sp}{tag_sp}", "kind": "warn"})
    if key == "spear":
        badges.append({"pos": (caster_pos[0], caster_pos[1] - 3.4), "text": "散阵枪！", "kind": "warn"})
        if tt >= T_DESTROY:
            badges.append({"pos": (ring_top[0], ring_top[1] - 4.8), "text": "马车秒杀 ✓", "kind": "ok"})
    if key == "fail":
        for nm, pos, k in adds:
            bx = -12.0 if pos[0] < 0 else 12.0
            if nm == "弓手":
                badges.append({"pos": (bx, pos[1] - 4.6), "text": "冲炎枪清精力", "kind": "info"})
            else:
                who = "①→1号落黑煞" if k == 2 else ("②→2号落黑煞" if k == 3 else "落黑煞")
                badges.append({"pos": (bx, pos[1] - 4.6), "text": who, "kind": "warn"})

    return _scene_wrap("cart", tt, DUR, key, label, frac, phases, shapes, players, badges,
                       boss=None, pulse=pulse)


def _scene_leap(mech, t, names=None):
    """暗狼蚀日：先击退 → 优先选远程脚下出圈 → 跳过去造成伤害（5阶留残留圈）。"""
    params = (mech or {}).get("params") or {}
    names = _names3(names)
    R = float(params.get("radius", 8.0) or 8.0)
    residual = bool(params.get("residual", True))
    DUR = 7.6
    T1, T2, T3 = 1.8, 3.4, 4.6
    tt = float(t) % DUR
    phases = [("knock", "① 击退"), ("ring", "② 远程脚下出圈"), ("jump", "③ 跳过去"), ("land", "④ 落地伤害")]
    if tt < T1:
        key, label, frac = "knock", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "ring", phases[1][1], (tt - T1) / (T2 - T1)
    elif tt < T3:
        key, label, frac = "jump", phases[2][1], (tt - T2) / (T3 - T2)
    else:
        key, label, frac = "land", phases[3][1], (tt - T3) / (DUR - T3)
    pulse = 0.5 + 0.5 * math.sin(tt * 12.0)

    tgt = (10.0, 8.5)                   # 远程站位（脚下出圈）
    base = [(0.0, 13.0), (-9.0, 15.0), tgt]
    pushed = [(0.0, 18.6), (-11.6, 18.2), (10.0, 14.5)]
    out_spot = (17.5, 15.0)             # 远程出圈后的落点
    if key == "jump":
        boss = _lerp((0.0, 0.0), tgt, _ease(frac))
    elif key == "land":
        boss = tgt
    else:
        boss = (0.0, 0.0)

    shapes, players, badges = [], [], []
    for i in range(3):
        trail = []
        if key == "knock":
            e = _ease(frac)
            pos = _lerp(base[i], pushed[i], e)
            st = "danger" if frac > 0.25 else "idle"
            trail = [_lerp(base[i], pushed[i], e * k / 4.0) for k in range(4)]
        elif key == "ring":
            if i == 2:
                e = _ease(frac)
                pos = _lerp(pushed[2], out_spot, e)
                st = "moving"
                trail = [_lerp(pushed[2], out_spot, e * k / 4.0) for k in range(4)]
            else:
                pos, st = pushed[i], "idle"
        else:
            pos = out_spot if i == 2 else pushed[i]
            st = "safe"
        players.append(_mk_player(names[i], pos, st, start=base[i], safe=pos, trail=trail))

    if key == "knock":
        shapes.append({"kind": "burst", "center": (0.0, 0.0), "radius": 5.0 + 5.0 * frac,
                       "alpha": 0.9 * (1.0 - frac), "color": "warn"})
        badges.append({"pos": (0.0, -4.6), "text": "击退", "kind": "warn"})
    elif key == "ring":
        shapes.append({"kind": "circle", "center": tgt, "radius": R, "alpha": 0.28 + 0.22 * (0.5 + 0.5 * pulse)})
        badges.append({"pos": (tgt[0], tgt[1] - R - 1.4), "text": "远程脚下出圈", "kind": "warn"})
    elif key == "jump":
        shapes.append({"kind": "circle", "center": tgt, "radius": R, "alpha": 0.5})
        badges.append({"pos": (boss[0], boss[1] - 4.4), "text": "跳过去", "kind": "warn"})
    else:
        age = tt - T3
        shapes.append({"kind": "burst", "center": tgt, "radius": R * (0.4 + 0.6 * min(1.0, age / 0.3)),
                       "alpha": max(0.0, 0.85 - age / 0.9), "color": "danger"})
        if residual:
            shapes.append({"kind": "circle", "center": tgt, "radius": R * 0.55, "alpha": 0.20, "dashed": True})
        badges.append({"pos": (tgt[0], tgt[1] - R - 1.4),
                       "text": "落地伤害" + ("（5阶留残圈）" if residual else ""), "kind": "warn"})

    return _scene_wrap("leap", tt, DUR, key, label, frac, phases, shapes, players, badges,
                       boss=boss, pulse=pulse)


def _scene_chase(mech, t, names=None):
    """地裂：推人白破 → 随机点名 → 地裂追击 → 被点名的人带着溜/滞空。"""
    params = (mech or {}).get("params") or {}
    names = _names3(names)
    R = float(params.get("radius", 6.0) or 6.0)
    DUR = 7.6
    T1, T2, T3 = 1.5, 2.9, 5.9
    tt = float(t) % DUR
    phases = [("push", "① 推人白破"), ("mark", "② 随机点名"), ("chase", "③ 地裂追击"), ("dodge", "④ 带着溜 / 滞空")]
    if tt < T1:
        key, label, frac = "push", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "mark", phases[1][1], (tt - T1) / (T2 - T1)
    elif tt < T3:
        key, label, frac = "chase", phases[2][1], (tt - T2) / (T3 - T2)
    else:
        key, label, frac = "dodge", phases[3][1], (tt - T3) / (DUR - T3)
    pulse = 0.5 + 0.5 * math.sin(tt * 12.0)

    base = [(0.0, 13.0), (-9.0, 15.0), (9.0, 15.0)]
    pushed = (0.0, 19.0)
    path = [(0.0, 19.0), (11.0, 19.0), (18.5, 10.5), (18.5, -2.0)]

    def path_at(u):
        u = max(0.0, min(1.0, u))
        n = len(path) - 1
        seg = min(n - 1, int(u * n))
        return _lerp(path[seg], path[seg + 1], u * n - seg)

    shapes, players, badges = [], [], []
    lift = 0.0
    if key == "push":
        p0 = _lerp(base[0], pushed, _ease(frac))
        shapes.append({"kind": "sector", "center": (0.0, 0.0), "dir": 90.0, "angle": 80.0,
                       "radius": 13.0, "alpha": 0.30 + 0.25 * pulse})
        badges.append({"pos": (0.0, -4.6), "text": "推人 · 白破", "kind": "warn"})
    elif key == "mark":
        p0 = pushed
        shapes.append({"kind": "circle", "center": p0, "radius": R, "alpha": 0.30 + 0.22 * pulse})
        badges.append({"pos": (p0[0], p0[1] - 4.6), "text": "随机点名", "kind": "warn"})
    elif key == "chase":
        e = _ease(frac)
        p0 = path_at(e)
        lead = path_at(max(0.0, e - 0.22))
        shapes.append({"kind": "circle", "center": lead, "radius": R, "alpha": 0.40})
        shapes.append({"kind": "circle", "center": lead, "radius": R * 0.45, "alpha": 0.55, "color": "warn"})
        badges.append({"pos": (lead[0], lead[1] - R - 1.4), "text": "地裂追击", "kind": "warn"})
    else:
        p0 = path_at(1.0)
        u = max(0.0, min(1.0, (tt - T3) / 1.1))
        lift = math.sin(math.pi * u)
        age = tt - T3
        shapes.append({"kind": "circle", "center": path_at(0.95), "radius": R * 0.5,
                       "alpha": max(0.0, 0.35 - age * 0.15)})
        badges.append({"pos": (p0[0], p0[1] - 4.8), "text": "滞空 / 继续溜", "kind": "ok"})

    st0 = {"push": "danger" if frac > 0.2 else "idle", "mark": "danger",
           "chase": "moving", "dodge": "jumping" if lift > 0.05 else "safe"}[key]
    trail0 = []
    if key == "chase":
        e = _ease(frac)
        trail0 = [path_at(e * k / 4.0) for k in range(4)]
    players.append(_mk_player(names[0], p0, st0, start=base[0], safe=p0, trail=trail0, lift=lift))
    players.append(_mk_player(names[1], base[1], "idle" if key != "dodge" else "safe"))
    players.append(_mk_player(names[2], base[2], "idle" if key != "dodge" else "safe"))

    return _scene_wrap("chase", tt, DUR, key, label, frac, phases, shapes, players, badges,
                       boss=(0.0, 0.0), pulse=pulse)


def _scene_solo_jump(mech, t, names=None):
    """单人接圈/跳（如 阿依努尔·油罐）：黄圈只由 1 名玩家进圈跳起接住，其他人原地不用跳。"""
    nm = _names3(names)
    params = (mech or {}).get("params") or {}
    R = float(params.get("radius", 5.0))
    center = (float(params.get("cx", 1.5)), float(params.get("cy", 9.0)))
    dur = CYCLE
    tt = t % dur
    T1, T2, T3 = 1.0, 2.1, 3.5
    phases = [("stand", "① 站位"), ("circle", "② 黄圈出现"), ("solo", "③ 1人进圈二段跳"), ("done", "④ 接住 ✓")]
    if tt < T1:
        key, label, frac = "stand", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "circle", phases[1][1], (tt - T1) / (T2 - T1)
    elif tt < T3:
        key, label, frac = "solo", phases[2][1], (tt - T2) / (T3 - T2)
    else:
        key, label, frac = "done", phases[3][1], (tt - T3) / (dur - T3)
    pulse = 0.5 + 0.5 * math.sin(tt * 13.0)
    shapes = [{"kind": "circle", "center": center, "radius": R, "color": "info"}]
    if key == "stand":
        sa = 0.0
    elif key == "circle":
        sa = 0.62 + 0.38 * pulse
    elif key == "solo":
        sa = 0.55
    else:
        sa = 0.22
    players, badges, arrows = [], [], []
    # 你：进圈
    start0 = STARTS[0]
    inside = (center[0], center[1] - 0.2)
    if key in ("stand",):
        pos0, lift0, st0, trail0 = start0, 0.0, "idle", []
    elif key == "circle":
        e = _ease(frac)
        pos0 = _lerp(start0, inside, e)
        lift0, st0 = 0.0, "moving"
        trail0 = [_lerp(start0, inside, e * k / 4.0) for k in range(4)]
        arrows.append({"pts": [start0, inside], "alpha": 0.75})
    elif key == "solo":
        u = min(1.0, frac / 0.75)
        pos0, lift0, st0, trail0 = inside, math.sin(math.pi * u), "jumping", []
    else:
        pos0, lift0, st0, trail0 = inside, 0.0, "safe", []
    players.append(_mk_player(nm[0], pos0, st0, start=start0, safe=inside, trail=trail0, lift=lift0))
    # 其他两人：原地不跳
    for k in (1, 2):
        players.append(_mk_player(nm[k], STARTS[k], "idle", start=STARTS[k], safe=STARTS[k]))
    if key == "circle":
        badges.append({"pos": (pos0[0], pos0[1] - 2.8), "text": "1人进圈", "kind": "info"})
        for k in (1, 2):
            badges.append({"pos": (STARTS[k][0], STARTS[k][1] - 2.8), "text": "圈外待命", "kind": "info"})
    elif key == "solo":
        badges.append({"pos": (pos0[0], pos0[1] - 3.4), "text": "二段跳接住", "kind": "info"})
        for k in (1, 2):
            badges.append({"pos": (STARTS[k][0], STARTS[k][1] - 2.8), "text": "不用跳", "kind": "ok"})
    elif key == "done":
        badges.append({"pos": (pos0[0], pos0[1] - 2.8), "text": "接住 ✓", "kind": "ok"})
        badges.append({"pos": (0.0, -5.4), "text": "引燃时选中BOSS二段跳丢罐", "kind": "warn"})
    marks = [{"pos": inside, "text": "接圈位", "alpha": 0.9}] if key != "stand" else []
    return _scene_wrap("solo_jump", tt, dur, key, label, frac, phases, shapes, players, badges,
                       marks=marks, arrows=arrows, shape_alpha=sa, pulse=pulse, moved=True)




def _path_at(path, e):
    """折线路径上按 0~1 取点。"""
    e = max(0.0, min(1.0, e))
    n = len(path) - 1
    if n <= 0:
        return path[0]
    seg = min(n - 1, int(e * n))
    return _lerp(path[seg], path[seg + 1], e * n - seg)


def _scene_wolf(mech, t, names=None):
    """秦雷·黑煞落贪狼：点名脚下红圈 → 落地白破 → 未进真元出 3 道定向波纹 → 波纹结束地裂追人。"""
    nm = _names3(names)
    params = (mech or {}).get("params") or {}
    R = float(params.get("radius", 5.0))
    T = (0.0, 9.0)
    dur = DURATION["wolf"]
    tt = t % dur
    T1, T2, T3 = 2.2, 4.6, 7.6
    phases = [("mark", "① 点名·脚下出圈"), ("break", "② 落地白破"), ("wave", "③ 3道定向波纹"), ("chase", "④ 地裂追击")]
    if tt < T1:
        key, label, frac = "mark", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "break", phases[1][1], (tt - T1) / (T2 - T1)
    elif tt < T3:
        key, label, frac = "wave", phases[2][1], (tt - T2) / (T3 - T2)
    else:
        key, label, frac = "chase", phases[3][1], (tt - T3) / (dur - T3)
    pulse = 0.5 + 0.5 * math.sin(tt * 13.0)
    shapes, badges, marks, arrows = [], [], [], []
    sa = 0.85
    p0_start = (0.0, 13.5)
    out_pos = (11.0, 12.8)
    path = [(11.0, 12.8), (15.5, 4.0), (11.0, -8.0), (-2.0, -15.0), (-13.0, -9.0), (-15.0, 3.0), (-9.0, 12.0)]
    players = []
    if key == "mark":
        sa = 0.75 + 0.25 * pulse
        shapes.append({"kind": "circle", "center": T, "radius": R, "color": "warn"})
        badges.append({"pos": (T[0], T[1] - 2.8), "text": "点名：脚下红圈", "kind": "warn"})
        arrows.append({"pts": [(0.0, 1.2), T], "alpha": 0.7})
        marks.append({"pos": out_pos, "text": "走出红圈", "alpha": 0.6})
        players.append(_mk_player(nm[0], p0_start, "danger", start=p0_start, safe=out_pos))
        players.append(_mk_player(nm[1], STARTS[1], "idle", start=STARTS[1], safe=STARTS[1]))
        players.append(_mk_player(nm[2], STARTS[2], "idle", start=STARTS[2], safe=STARTS[2]))
    elif key == "break":
        e = _ease(frac)
        pos0 = _lerp(p0_start, out_pos, e)
        trail0 = [_lerp(p0_start, out_pos, e * k / 4.0) for k in range(4)]
        shapes.append({"kind": "circle", "center": T, "radius": R, "color": "warn"})
        badges.append({"pos": (T[0], T[1] - 3.2), "text": "白破！打技能（可进真元）", "kind": "ok"})
        badges.append({"pos": (pos0[0], pos0[1] - 2.8), "text": "先出圈", "kind": "info"})
        marks.append({"pos": T, "text": "落点", "alpha": 0.9})
        players.append(_mk_player(nm[0], pos0, "moving", start=p0_start, safe=out_pos, trail=trail0))
        players.append(_mk_player(nm[1], STARTS[1], "idle", start=STARTS[1], safe=STARTS[1]))
        players.append(_mk_player(nm[2], STARTS[2], "idle", start=STARTS[2], safe=STARTS[2]))
    elif key == "wave":
        sa = 1.0
        L = 5.0 + 12.0 * frac
        for deg in (50.0, 90.0, 130.0):
            shapes.append({"kind": "rect", "origin": T, "dir": deg, "width": 4.0, "length": L})
        badges.append({"pos": (T[0], T[1] - 3.4), "text": "3道定向波纹：碰到受伤，躲开", "kind": "warn"})
        p0pos = out_pos if frac < 0.5 else (13.5, 9.0)
        players.append(_mk_player(nm[0], p0pos, "moving", start=out_pos, safe=p0pos))
        players.append(_mk_player(nm[1], (-11.0, 15.5), "idle", start=STARTS[1], safe=(-11.0, 15.5)))
        players.append(_mk_player(nm[2], (11.5, 16.5), "idle", start=STARTS[2], safe=(11.5, 16.5)))
    else:
        sa = 0.85
        e = _ease(frac)
        pos0 = _path_at(path, e)
        hpos = _path_at(path, max(0.0, e - 0.16))
        trail0 = [_path_at(path, max(0.0, e - 0.12 * k)) for k in (1, 2, 3)]
        shapes.append({"kind": "circle", "center": hpos, "radius": 4.2, "color": "warn"})
        badges.append({"pos": (hpos[0], hpos[1] + 3.2), "text": "地裂追人", "kind": "warn"})
        badges.append({"pos": (pos0[0], pos0[1] - 3.2), "text": "带着溜 / 滞空躲", "kind": "info"})
        players.append(_mk_player(nm[0], pos0, "moving", start=out_pos, safe=pos0, trail=trail0))
        players.append(_mk_player(nm[1], (-13.0, 17.0), "idle", start=STARTS[1], safe=(-13.0, 17.0)))
        players.append(_mk_player(nm[2], (13.5, 17.0), "idle", start=STARTS[2], safe=(13.5, 17.0)))
    return _scene_wrap("wolf", tt, dur, key, label, frac, phases, shapes, players, badges,
                       marks=marks, arrows=arrows, shape_alpha=sa, pulse=pulse, moved=True)

def _scene_disarm(mech, t, names=None):
    """卫栖梧·巧蛛八手：喊话隐身 → 现身依次缴械打落武器 → 停手判真假 → 真身蓝3破/捡武器。"""
    params = (mech or {}).get("params") or {}
    nm = _names3(names)
    dur = float(params.get("duration", 8.4))
    tt = float(t) % dur
    phases = [("hide", "① 喊话隐身"), ("disarm", "② 现身·依次缴械"), ("judge", "③ 停手判真假·蓝3破")]
    T1, T2 = dur * 0.22, dur * 0.66
    if tt < T1:
        key, label, frac = "hide", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "disarm", phases[1][1], (tt - T1) / (T2 - T1)
    else:
        key, label, frac = "judge", phases[2][1], (tt - T2) / (dur - T2)
    pulse = 0.5 + 0.5 * math.sin(tt * 10.0)
    shapes, badges, marks, arrows = [], [], [], []
    players = []
    boss = (0.0, -4.0)
    for i, p in enumerate(STARTS):
        players.append(_mk_player(nm[i], p, "idle", start=p, safe=p))

    if key == "hide":
        badges.append({"pos": (0.0, -6.5), "text": "喊话：移花接木 → 隐身", "kind": "warn"})
        badges.append({"pos": (0.0, 5.2), "text": "所有人第一时间停手", "kind": "info"})
    else:
        boss = (-1.0, 6.0)
        dropped = 3 if key == "judge" else max(1, int(frac * 3.2) + 1)
        for i in range(dropped):
            wx, wy = STARTS[i][0] + (-2.2 if i % 2 == 0 else 2.2), STARTS[i][1] + 2.4
            shapes.append({"kind": "add", "center": (wx, wy), "radius": 1.4,
                           "label": f"{nm[i]}武器", "pulse": pulse})
            marks.append({"pos": (wx, wy), "text": "拾回武器", "alpha": 0.8})
        if key == "disarm":
            cur = min(2, dropped - 1)
            shapes.append({"kind": "circle", "center": STARTS[cur], "radius": 5.5,
                           "color": "warn", "dashed": True})
            badges.append({"pos": (STARTS[cur][0], STARTS[cur][1] - 3.0),
                           "text": f"缴械 {nm[cur]}", "kind": "warn"})
            badges.append({"pos": (0.0, -6.5), "text": "停手看普攻伤害 · 判真身/假身", "kind": "info"})
        else:
            badges.append({"pos": (0.0, -6.5), "text": "真身 → 蓝3破；假身 → 全员停手", "kind": "ok"})
            badges.append({"pos": (boss[0], boss[1] - 3.0), "text": "蓝3", "kind": "ok"})
            players[0] = _mk_player(nm[0], (STARTS[0][0] - 2.2, STARTS[0][1] + 2.0), "moving",
                                    start=STARTS[0], safe=STARTS[0])
            arrows.append({"pts": [STARTS[0], (STARTS[0][0] - 2.2, STARTS[0][1] + 2.0)], "alpha": 0.8})
    return _scene_wrap("disarm", tt, dur, key, label, frac, phases, shapes, players, badges,
                       boss=boss, marks=marks, arrows=arrows, shape_alpha=1.0, pulse=pulse, moved=True)


def _scene_named_dash(mech, t, names=None):
    """卫栖梧·返首刀：依次点名每人，BOSS 冲刺落地 7 尺圈并大量扣耐力，连续 3/5 次。"""
    params = (mech or {}).get("params") or {}
    nm = _names3(names)
    hits = int(params.get("hits", 5) or 5)
    dur = float(params.get("duration", 9.0))
    tt = float(t) % dur
    phases = [("call", "① 点名"), ("dash", f"② 连续冲刺{hits}次"), ("end", "③ 耐力打击结束")]
    T1, T2 = 1.0, dur - 1.2
    if tt < T1:
        key, label, frac = "call", phases[0][1], tt / T1
    elif tt < T2:
        key, label, frac = "dash", phases[1][1], (tt - T1) / (T2 - T1)
    else:
        key, label, frac = "end", phases[2][1], (tt - T2) / (dur - T2)
    pulse = 0.5 + 0.5 * math.sin(tt * 11.0)
    shapes, badges, marks, arrows = [], [], [], []
    idx = min(hits - 1, int(frac * hits)) if key == "dash" else 0
    target = nm[idx % 3]
    tp = STARTS[idx % 3]
    boss = (0.0, 0.0)
    players = []
    for i, p in enumerate(STARTS):
        state = "danger" if (key == "dash" and i == idx % 3) else "idle"
        players.append(_mk_player(nm[i], p, state, start=p, safe=p))

    if key == "call":
        shapes.append({"kind": "circle", "center": tp, "radius": 7.0, "color": "warn", "dashed": True})
        badges.append({"pos": (tp[0], tp[1] - 3.4), "text": f"点名 ① {target}", "kind": "warn"})
        badges.append({"pos": (0.0, -5.5), "text": f"连续 {hits} 次 · 每人都会被点到", "kind": "info"})
    elif key == "dash":
        local = (frac * hits) - idx
        # BOSS 从场地中心冲向目标，落地 7 尺圈
        if local < 0.45:
            boss = _lerp((0.0, 0.0), tp, _ease(local / 0.45))
            shapes.append({"kind": "rect", "origin": (0.0, 0.0),
                           "dir": math.degrees(math.atan2(tp[0], tp[1])),
                           "width": 3.2, "length": min(18.0, math.hypot(*tp))})
        else:
            boss = tp
            shapes.append({"kind": "circle", "center": tp, "radius": 7.0, "color": "warn"})
        badges.append({"pos": (tp[0], tp[1] - 3.4),
                       "text": f"第{idx + 1}/{hits}次 · 点名 {target}", "kind": "warn"})
        marks.append({"pos": tp, "text": "离开落点", "alpha": 0.9})
        arrows.append({"pts": [(0.0, 0.0), tp], "alpha": 0.55})
        badges.append({"pos": (0.0, -5.5), "text": "被点名者提前侧移躲落点", "kind": "info"})
    else:
        badges.append({"pos": (0.0, -5.5), "text": "连续点名结束 · 耐力空则无需在意", "kind": "ok"})
    return _scene_wrap("named_dash", tt, dur, key, label, frac, phases, shapes, players, badges,
                       boss=boss, marks=marks, arrows=arrows, shape_alpha=1.0, pulse=pulse, moved=True)


def build_scene(mech: dict, t: float, names=None) -> dict:
    """按时间 t 生成一帧场景（按 type 分派）。"""
    mtype = (mech or {}).get("type", "circle")
    if mtype == "cart":
        return _scene_cart(mech, t, names)
    if mtype == "leap":
        return _scene_leap(mech, t, names)
    if mtype == "chase":
        return _scene_chase(mech, t, names)
    if mtype == "solo_jump":
        return _scene_solo_jump(mech, t, names)
    if mtype == "wolf":
        return _scene_wolf(mech, t, names)
    if mtype == "disarm":
        return _scene_disarm(mech, t, names)
    if mtype == "named_dash":
        return _scene_named_dash(mech, t, names)
    return _scene_standard(mech, t, names)
