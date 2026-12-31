# -*- coding: utf-8 -*-
"""多攻略合并生成 data/mechanics.yaml（择优展示 + 拆开的机制合并）。

数据源（均为魔盒攻略正文，tools/jx3box_<id>.md；由 scripts 抓取缓存）：
  - 49421 《(3人档)百战异闻录详细机制》      = 玩法/处理方式（dodge）
  - 62265 《╯百战异闻录·后后╰》              = 精准技能描述（数值/破绽/层数/51+改动）
  - 109492 130赛季BOSS血量/精耐记录           = BOSS 分类与基础精耐（由 build_boss_meta.py 用）
  - 103161 3人百战谋攻篇                      = 打法思路（可选摘要，暂存 tools/）

合并规则（择优）：
  1. 同一个 BOSS 下按技能名对齐（去括号/去 @/去 ·）；
  2. 两边都有：主文案取信息量更高的一份（新版 62265 优先，其次 49421），
     另一份作为「补充」保留（extra），处理方式（dodge）取 49421；
  3. 只有 62265 有的（51层+/第二期改动）→ 追加为新机制；
  4. COMBINE 里的拆分项合并成一条（如 秦雷：烈焰 + 地裂 = 同一次点名追击）。

用法： python tools/build_mechanics.py [--dry]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
S1 = ROOT / "tools" / "jx3box_49421.md"
S2 = ROOT / "tools" / "jx3box_62265.md"
S3 = ROOT / "tools" / "jx3box_30159.md"      # 第一期 BOSS 技能全解（官方口径完整机制）
OUT = ROOT / "data" / "mechanics.yaml"

NAME_MAP = {
    "上衫勇刀": "上杉勇刀",
    "钱宗龙、杜姬欣": "钱宗龙",
    "胡鞑、武逸青、萧沙": "武逸青",
    "青年谢云流": "谢云流·青年",
}
SKIP_49421 = {"恶战"}
# 62265 里的 BOSS 小节标题
BOSS_62265 = {
    "精英·阿基修斯": "阿基修斯",
    "钱南撰": "钱南撰",
    "程沐华": "程沐华",
    "方宇谦": "方宇谦",
    "冯度": "冯度",
    "鬼影小次郎": "鬼影小次郎",
    "华鹤炎": "华鹤炎",
    "陆寻": "陆寻",
    "罗翼": "罗翼",
    "钱宗龙·杜姬欣": "钱宗龙",
    "秦雷": "秦雷",
    "上衫勇刀": "上杉勇刀",
    "韦柔丝": "韦柔丝",
    "源明雅": "源明雅",
    "肖童": "肖童",
    "精英·牡丹": "牡丹",
    "精英·提多罗吒": "提多罗吒",
    "精英·卫栖梧": "卫栖梧",
    "精英·谢云流": "谢云流",
    "精英·萧沙": "武逸青",
}
PHASE_NAMES = {
    "50+": "50+阶段",
    "水下": "水下阶段",
    "木筏阶段（60+）": "木筏阶段",
    "木筏阶段": "木筏阶段",
}
# 拆开写的机制：合并为一条（[主名, 被并入名]）
COMBINE = {
    "秦雷": [("烈焰", "地裂")],
}
# 特殊：合并后的动图类型 & 描述前缀
COMBINE_OVERRIDE = {
    ("秦雷", "烈焰 + 地裂"): {"type": "chase", "params": {"radius": 6}},
}

# 人工校对：关键词推断容易把「只有一个人跳」「面向」「读条惩罚」等判错，这里按 (BOSS, 技能名) 覆盖
P = lambda **kw: kw
TYPE_OVERRIDES = {
    ("源明雅", "龙蛟道符"): ("cone", {"angle": 120, "radius": 16, "dir": 90}),
    ("源明雅", "地热"): ("raid", {}),
    ("上杉勇刀", "蝎闪尾"): ("solo_jump", {"radius": 6}),
    ("上杉勇刀", "枪法铁林"): ("solo_jump", {"radius": 7}),
    ("上杉勇刀", "枪法·掠阵"): ("rect", {"width": 6, "length": 22, "dir": 90}),
    ("冯度", "千金散尽"): ("adds", {"count": 3}),
    ("冯度", "臭鸡蛋"): ("circle", {"radius": 6, "target": "player"}),
    ("冯度", "香蕉皮"): ("circle", {"radius": 4, "target": "player"}),
    ("陆寻", "枪断晴川"): ("cone", {"angle": 90, "radius": 8, "dir": 90}),
    ("钱南撰", "疯狸疾走"): ("rect", {"width": 4, "length": 22, "dir": 90}),
    ("钱南撰", "流星抛投"): ("circle", {"radius": 8, "target": "player"}),
    ("钱南撰", "物超所值"): ("adds", {"count": 1}),
    ("钱南撰", "乾坤一掷"): ("spread", {"radius": 6}),
    ("阿依努尔", "油罐"): ("solo_jump", {"radius": 5, "cx": 1.5, "cy": 9.0}),
    ("提多罗吒", "陀罗曲·音震"): ("circle", {"radius": 6, "target": "player"}),
    ("提多罗吒", "天国镇魂曲"): ("circle", {"radius": 8, "target": "boss"}),
    ("武逸青", "土崩炸弹"): ("solo_jump", {"radius": 7}),
    ("武逸青", "血牙沙尘"): ("cone", {"angle": 120, "radius": 15, "dir": 90}),
    ("武逸青", "血龙出渊"): ("spread", {"radius": 4}),
    ("武逸青", "暴风尘流"): ("raid", {}),
    ("武逸青", "沙啸苍炎风"): ("rect", {"width": 6, "length": 24, "dir": 90}),
    ("武逸青", "狂鲨鳌卡"): ("chase", {"radius": 6}),
    ("谢云流", "落石"): ("circle", {"radius": 5, "target": "player"}),
    ("谢云流", "飞转回云刀"): ("donut", {"inner": 8, "outer": 20}),
    ("谢云流", "居合·贯诚"): ("rect", {"width": 6, "length": 20, "dir": 90}),
    ("卫栖梧", "飞转回云刀"): ("donut", {"inner": 8, "outer": 20}),
    ("卫栖梧", "气势八刀"): ("spread", {"radius": 5}),
    ("悉达罗摩", "飞蛇蛊"): ("solo_jump", {"radius": 6}),
    ("悉达罗摩", "灵虫蛊"): ("circle", {"radius": 6, "target": "player"}),
    ("悉达罗摩", "灵虫蛊召回"): ("circle", {"radius": 6, "target": "player"}),
    ("悉达罗摩", "灵虫召集"): ("adds", {"count": 1}),
    ("萧武宗", "云湖天葬"): ("circle", {"radius": 8, "target": "boss"}),
    ("萧武宗", "匡庐见魔"): ("cone", {"angle": 180, "radius": 16, "dir": 90}),
    ("迟驻", "倚剑而歌"): ("rect", {"width": 6, "length": 22, "dir": 90}),
    ("迟驻", "看破"): ("circle", {"radius": 6, "target": "player"}),
    ("罗伊客", "横绝八荒"): ("circle", {"radius": 8, "target": "boss"}),
    ("程沐华", "伤寒刺骨针"): ("circle", {"radius": 6, "target": "player"}),
    ("程沐华", "双月长针"): ("circle", {"radius": 6, "target": "boss"}),
    ("程沐华·青年", "五禽指"): ("circle", {"radius": 6, "target": "player"}),
    ("程沐华·青年", "麻沸散"): ("circle", {"radius": 8, "target": "boss"}),
    ("程沐华·青年", "双月长针"): ("circle", {"radius": 6, "target": "player"}),
    ("钱宗龙", "雷霆震怒·逆练"): ("dispel", {}),
    ("哈桑", "巨刃撼地"): ("jump", {"radius": 7}),
    ("哈桑", "巨刃碾压"): ("circle", {"radius": 8, "target": "player"}),
    ("牡丹", "撩阴指"): ("circle", {"radius": 8, "target": "boss"}),
    ("韦柔丝", "血龙甩尾"): ("cone", {"angle": 120, "radius": 16, "dir": 90}),
    ("韦柔丝", "兔死狐悲"): ("circle", {"radius": 10, "target": "boss"}),
    ("韦柔丝·困境", "血龙甩尾"): ("cone", {"angle": 120, "radius": 16, "dir": 90}),
    ("拓跋思南", "震岳式+坠金乌"): ("circle", {"radius": 6, "target": "player"}),
    ("华鹤炎", "暗龙火冲"): ("circle", {"radius": 6, "target": "player"}),
    ("华鹤炎", "弓手"): ("adds", {"count": 2}),
    ("华鹤炎", "五行术·雷震"): ("circle", {"radius": 8, "target": "boss"}),
    ("阿基修斯", "海潮涌动"): ("raid", {}),
    ("罗翼", "散阵枪"): ("circle", {"radius": 15, "target": "boss"}),
    ("罗翼", "重压"): ("circle", {"radius": 6, "target": "player"}),
    ("源明雅", "龙蛟道符"): ("cone", {"angle": 120, "radius": 16, "dir": 90}),
    ("方宇谦", "流云剑"): ("adds", {"count": 1}),
    # ---- 30159 完整机制新增条目的类型校对 ----
    ("卫栖梧", "傲然刀式"): ("dispel", {}),
    ("源明雅", "尸鬼封烬"): ("circle", {"radius": 6, "target": "player"}),
    ("上杉勇刀", "一刀·锤柄"): ("reflect", {}),
    ("上杉勇刀", "枪法·铁林"): ("solo_jump", {"radius": 7}),
    ("提多罗吒", "九音陀罗曲·刚震"): ("jump", {"radius": 6}),
    ("提多罗吒", "碎岩弹"): ("circle", {"radius": 2, "target": "player"}),
    ("程沐华", "天养生息法"): ("interrupt", {}),
    ("程沐华", "华佗天灵切"): ("cone", {"angle": 120, "radius": 14, "dir": 90}),
    ("陆寻", "奔狼踏月式"): ("jump", {"radius": 7}),
    ("陆寻", "横戈平潮·潮涌"): ("cone", {"angle": 120, "radius": 14, "dir": 90}),
    ("武逸青", "暗龙火冲"): ("circle", {"radius": 6, "target": "player"}),
    ("武逸青", "葬魂血爪"): ("cone", {"angle": 120, "radius": 14, "dir": 90}),
    ("方宇谦", "漾剑式"): ("circle", {"radius": 6, "target": "player"}),
    ("方宇谦", "霞月长针"): ("heal", {}),
    ("阿基修斯", "狂鲨鳌卡"): ("chase", {"radius": 6}),
    ("肖童", "踩踏"): ("cone", {"angle": 90, "radius": 10, "dir": 90}),
}

HEADER = """# 百战 BOSS 机制与躲避图解（v0.8 多攻略合并版）
# 数据来源：
#   ① 魔盒《(3人档)百战异闻录详细机制》 https://www.jx3box.com/fb/49421  —— 处理方式/躲法
#   ② 魔盒《╯百战异闻录·后后╰》        https://www.jx3box.com/fb/62265  —— 精准技能描述（数值/层数/51+改动）
#   tools/build_mechanics.py 自动合并 + 人工校对；随版本改动请核对，游戏内为准
# 每条机制含：
#   name    技能名（括号里是攻略标注的破绽颜色/等级）
#   type    俯视动图类型（见下）
#   text    机制主文案（择优：信息更全的一份）
#   extra   另一份攻略的补充描述（没有则为空）
#   dodge   处理方式
# 俯视动图类型：
#   cone 扇形 / circle 圆形 / rect 直线 / donut 环形 / spread 点名分散 / stack 分摊
#   raid 全团 / jump 跳跃 / interrupt 打断 / dispel 驱散 / reflect 反伤 / adds 小怪 / heal 回血
#   cart 马车（从门口出现、逆时针绕圈、每圈放小怪、散阵枪秒杀/失败兜底）
#   leap 跳击（先击退，再选远程脚下出圈并跳过去） / chase 地裂追击（点名带着溜/滞空）
# params 只影响示意图几何（单位=尺，角度=度，dir: 90=朝向玩家/屏幕下方）
"""

# 秦雷：手写覆盖（文字更准确、动图参数更全）
QINLEI = [
    {
        "name": "小怪（弓手/甲士）",
        "type": "adds",
        "params": {"count": 4},
        "text": "开场有弓手/甲士小怪：弓手精力越高读条伤害越高、满则秒人；甲士耐力越高伤害越高，不空点名冲锋秒人。",
        "dodge": "3 黑煞坐死；伤害不够可 1 人先天珠再黑煞。",
    },
    {
        "name": "马车",
        "type": "cart",
        "params": {"laps": 4, "adds": ["弓手", "弓手", "甲士", "甲士"]},
        "text": "马车从门口出现，逆时针绕圈，每一圈放一只小怪（弓-弓-甲士-甲士）；出现时携带 1/x/10 层「牢固」，每被散阵枪命中减 1 层，归零立即被摧毁；完整移动 4 圈后消失，共留下 2 弓手 2 甲士。",
        "dodge": "带散阵枪的人用散阵枪秒杀马车。若处理失败：弓手用冲炎枪清精力；第一波甲士由第一个人落黑煞，第二波甲士由第二个人落黑煞。",
    },
    {
        "name": "积气法门（黄1）",
        "type": "dispel",
        "cast": 3,
        "text": "给自身叠一层积气法门（最多 3 层）：外功伤害提高、受到伤害降低，并回复耐力；层数越高越硬。",
        "dodge": "用冲炎枪/阴阳术退散驱散减伤 buff，否则百战技能打不动；黄破顺手打飞刀/雷震。",
    },
    {
        "name": "暗狼蚀日（白2/3）",
        "type": "leap",
        "params": {"radius": 8},
        "text": "先把身边玩家击退，随后点名一名玩家（优先远程）脚下出圈并跳过去，落地造成 5 尺范围伤害并击倒，同时出现白破（怒气≥50% 为白3，可进真元）；落地约 0.8 秒后朝点名方向放暗狼爪袭。",
        "dodge": "被击退先远离；被点名的人走出红圈，白破立刻打技能（白2 天诛/阴阳，白3 可帝骖+黑煞进真元）。",
    },
    {
        "name": "暗狼爪袭（白2/3）",
        "type": "cone",
        "cast": 3,
        "params": {"angle": 180, "radius": 18, "dir": 90},
        "text": "从上一技能落点朝被点名玩家方向放出 180° 缓慢刀气（多道），高额伤害；被爪袭命中的玩家会在脚下生成持续伤害圈（烈焰）。",
        "dodge": "扶摇跳过刀气 / 远离，或从刀气间隙走；被爪袭命中的人离开人群别把烈焰圈排在队友脚下。",
    },
    {
        "name": "黑煞落贪狼（白2/3）",
        "type": "wolf",
        "params": {"radius": 5},
        "text": "点名一名玩家，在其脚下出红圈，秦雷跳向圈内落地造成 5 尺范围外功并击倒，落地瞬间出现白破（白2；怒气≥50% 为白3，可触发真元连闪）。若未进入真元连闪：落地后还会向 3 个方向放出定向波纹，玩家触碰会受到伤害；波纹结束后，还会出现地裂追击一名玩家（从秦雷位置出发、持续追击 15 秒，碰到掉血并叠易伤）。",
        "dodge": "被点名的人先走出红圈，同时所有人趁白破打技能（白2 天诛/阴阳，白3 可帝骖+黑煞进真元连闪）；没进真元就躲开 3 道定向波纹（别站在波纹路径上）；波纹结束被地裂点名的人带着绕场溜，或跳起滞空躲。",
    },
    {
        "name": "七煞崩拳",
        "type": "cone",
        "params": {"angle": 120, "radius": 6, "dir": 90},
        "text": "对一仇面向 6 尺 120° 范围造成百战伤害并击退、大量扣精神；目标耐力低于 50% 时附带震伤持续掉血。",
        "dodge": "一仇穿过 BOSS 或反向聂云/迎风回浪远离，别把面向带给队友；掉血及时抬血。",
    },
    {
        "name": "虚体（白3）",
        "type": "circle",
        "params": {"radius": 8, "target": "boss"},
        "text": "秦雷耐力被打空（或特定阶段结束）后获得「虚体」：受到外功伤害提高 30%，并出现白3 破绽。",
        "dodge": "耐力打空后立刻准备打白3（天诛/飞刀等），这是主要爆发窗口。",
    },
    {
        "name": "心眼泯灭（红2）",
        "type": "interrupt",
        "cast": 3,
        "text": "蓄力 3 秒，使自身受到的内功伤害降低 20%，持续 15 秒；可以被打断。",
        "dodge": "带百战打断技能在读条内打断；漏断则内功技能伤害降低，等 buff 结束。",
    },
]


NON_SKILL_PREFIX = ("当", "若", "对", "每", "在", "该", "此", "同", "随", "蓄", "立", "朝", "给", "使", "回",
                    "并", "但", "玩", "首", "以", "如", "由", "因", "则", "就", "可", "不", "没", "击", "命",
                    "被", "受", "获", "额", "附", "造", "移", "持", "选", "跳", "冲", "等", "只", "无", "有",
                    "以", "进", "结束", "开始", "（", "(", "①", "②", "③", "④")


def clean(text: str) -> str:
    t = (text or "").replace("\u00a0", " ").replace("**", "")
    t = re.sub(r"\[\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([，。；：、）】])", r"\1", t)
    # 清掉原攻略里作者不确定的占位（？？？？ / （?） / 4？-10人 / 1分50秒/？/3分10秒）
    t = t.replace("？？？？", "").replace("？？", "").replace("（?）", "").replace("(?)", "")
    t = re.sub(r"(\d+)w？", r"\1w", t)
    t = re.sub(r"？-", "-", t)
    t = re.sub(r"/？/", "/", t)
    t = re.sub(r"？+", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    return t.strip()


def split_mark(name: str):
    """'积气法门（黄1）@' -> ('积气法门', '黄1')；保留破绽/会心等有效标记。"""
    name = (name or "").strip().rstrip("@＠").strip()
    marks = re.findall(r"[（(]([^）)]*)[）)]", name)
    base = re.sub(r"[（(][^）)]*[）)]", "", name).strip()
    base = base.replace(" ", "")
    mark = ""
    for m in reversed(marks):
        m = m.strip()
        if not m:
            continue
        if re.search(r"[黄红蓝白黑紫绿无]", m) or "会心" in m or "结束" in m or "开始" in m or "破" in m:
            mark = m
            break
    return base, mark


def disp_name(base: str, mark: str) -> str:
    if mark and len(mark) <= 10:
        return f"{base}（{mark}）"
    return base


ALIAS_KEYS = {
    "傲然刀势": "傲然刀式",
    "飞转回云刀": "飞云回转刀",
    "软皮鞭": "软蝮鞭",
    "暗狼袭爪": "暗狼爪袭",
    "特质止血钳": "特制止血钳",
    "霞月长针": "霞月长针",
    "百步缠丝手": "百步缠丝手",
    "金宏击殿": "金虹击殿",
    "五行术雷震": "震雷",
    "五行术惠土": "惠土",
    "五行术土盾": "惠土",
    "天绝华曲散": "天绝华散曲",
    "找钱袋": "找不同钱袋",
    "骰子": "博弈",
    "一刀柄锤": "一刀·锤柄",
    "蝎闪尾": "蝎尾闪",
}


def _norm_key(x: str) -> str:
    return re.sub(r"[\s·•\-—]", "", x or "").lower()


_ALIAS_NORM = {_norm_key(k): _norm_key(v) for k, v in ALIAS_KEYS.items()}


def key_of(name: str) -> str:
    base, _ = split_mark(name)
    k = _norm_key(base)
    return _ALIAS_NORM.get(k, k)


def _is_mark_only(s: str) -> bool:
    return bool(re.fullmatch(r"[\d%\-–~～\s—]+", s or ""))


# ---------------------------------------------------------------------------
# 源 1：49421（行内「技能名（黄2）：描述（处理）」）
# ---------------------------------------------------------------------------

def parse_49421() -> dict:
    lines = [l.replace("\u00a0", " ").strip() for l in S1.read_text(encoding="utf-8").splitlines()]
    out: dict[str, dict] = {}
    order: list[str] = []
    cat = None
    cur = None
    in_tips = False
    cat_map = {"普通首领": "普通", "异象首领": "异象", "精英首领": "精英"}
    head_re = re.compile(r"^([\u4e00-\u9fa5·、]{2,10})\s*[（(](?:已\d*|本赛季不出现)?[）)]\s*$")
    for l in lines:
        if not l:
            continue
        if l in cat_map:
            cat = cat_map[l]
            cur = None
            in_tips = False
            continue
        if l.startswith("====") or l.startswith("========"):
            continue
        m = head_re.match(l)
        if m and cat:
            nm = NAME_MAP.get(m.group(1), m.group(1))
            if nm in SKIP_49421:
                cur = None
                in_tips = False
                continue
            cur = {"category": cat, "entries": [], "tips": []}
            if nm not in out:
                order.append(nm)
            out[nm] = cur
            in_tips = False
            continue
        if cur is None:
            continue
        if "技能携带以及打法" in l or l.startswith("打法推荐") or l.startswith("9/10阶"):
            in_tips = True
            continue
        if re.match(r"^思考[：:]?", l):
            in_tips = True
        if in_tips:
            if l.startswith("==========") or re.match(r"^={5,}", l):
                continue
            if len(cur["tips"]) < 8 and len(l) <= 300:
                cur["tips"].append(clean(l))
            continue
        if _is_mark_only(l) or re.match(r"^\d+%\s*[-–]\s*\d+%", l):
            continue          # 阶段百分比（100% - 50%）
        if l.startswith("【"):
            continue
        mm = re.match(r"^([^：:]{1,24}?)[：:]\s*(.*)$", l)
        if mm:
            nm, desc = mm.group(1).strip(), mm.group(2).strip()
            base, mark = split_mark(nm)
            if not base or len(base) > 14 or re.search(r"[，。；、]", base):
                if cur["entries"]:
                    cur["entries"][-1]["_raw"] += " " + l
                continue
            cur["entries"].append({"name": disp_name(base, mark), "base": base, "mark": mark,
                                    "raw": desc, "_raw": desc})
        else:
            if cur["entries"]:
                cur["entries"][-1]["_raw"] += " " + l
    # 拆分 text / dodge
    for b in out.values():
        for e in b["entries"]:
            raw = clean(e.pop("_raw"))
            if e["raw"] and raw.startswith(clean(e["raw"])) is False:
                pass
            e["raw"] = raw
    return {"order": order, "bosses": out}


# ---------------------------------------------------------------------------
# 源 2：62265（技能名独占一行，下一行起为描述）
# ---------------------------------------------------------------------------

def _candidate_62265(s: str, nxt: str) -> bool:
    if not s or not nxt:
        return False
    if s in PHASE_NAMES:
        return True
    if len(s) < 2 or len(s) > 30:
        return False
    if s.startswith("普通攻击"):
        base = s
    else:
        base = s
    base_np = re.sub(r"[（(][^）)]*[）)]", "", s).strip()
    if not (2 <= len(base_np) <= 16):
        return False
    if re.search(r"[。，、；：:？！?%]", base_np):
        return False
    if re.search(r"\d", base_np):
        return False
    if base_np[0].isdigit() or base_np.startswith(NON_SKILL_PREFIX):
        return False
    if re.search(r"(秒|层|尺|重|阶段)$", base_np) and "阶段" not in base_np:
        return False
    if len(nxt) < 8:
        return False
    return True


def parse_62265() -> dict:
    lines = [l.replace("\u00a0", " ").strip() for l in S2.read_text(encoding="utf-8").splitlines()]
    out: dict[str, list] = {}
    cur_boss = None
    cur = None
    n = len(lines)
    started = False
    for i, l in enumerate(lines):
        if not l:
            continue
        if l == "精英·阿基修斯":
            started = True
        if not started:
            continue
        if l in BOSS_62265:
            cur_boss = BOSS_62265[l]
            out.setdefault(cur_boss, [])
            cur = None
            continue
        if cur_boss is None:
            continue
        if l.startswith("恶战"):
            cur_boss = None
            cur = None
            continue
        nxt = ""
        j = i + 1
        while j < n and not lines[j]:
            j += 1
        if j < n:
            nxt = lines[j]
        if l in PHASE_NAMES:
            base, mark = PHASE_NAMES[l], ""
        elif _candidate_62265(l, nxt):
            base, mark = split_mark(l)
        else:
            base = None
        if base:
            cur = {"name": disp_name(base, mark), "base": base, "mark": mark, "desc": ""}
            out[cur_boss].append(cur)
        elif cur is not None:
            cur["desc"] = (cur["desc"] + " " + l).strip()
    # 清理空条目
    for k in list(out):
        out[k] = [e for e in out[k] if clean(e["desc"])]
        for e in out[k]:
            e["desc"] = clean(e["desc"])
    return out


# ---------------------------------------------------------------------------
# 源 3：30159《百战异闻录·后》（官方口径 BOSS 技能全解：完整基础机制）
# ---------------------------------------------------------------------------

BOSS_30159 = {
    "上杉勇刀": "上杉勇刀", "上杉勇刀": "上杉勇刀", "上衫勇刀": "上杉勇刀",
    "源明雅": "源明雅", "方宇谦": "方宇谦", "秦雷": "秦雷", "罗翼": "罗翼",
    "钱宗龙·杜姬欣": "钱宗龙", "鬼影小次郎": "鬼影小次郎", "韦柔丝": "韦柔丝",
    "肖童": "肖童", "陆寻": "陆寻", "程沐华": "程沐华", "华鹤炎": "华鹤炎",
    "冯度": "冯度", "精英·卫栖梧": "卫栖梧", "精英·武逸青与胡鞑、萧沙": "武逸青",
    "精英·谢云流": "谢云流", "精英·牡丹": "牡丹", "精英·提多罗吒": "提多罗吒",
    "阿基修斯": "阿基修斯", "悉达罗摩": "悉达罗摩", "萧武宗": "萧武宗",
    "迟驻": "迟驻", "武雪散": "武雪散", "拓跋思南": "拓跋思南", "公孙二娘": "公孙二娘",
    "谢云流·青年": "谢云流·青年", "青年谢云流": "谢云流·青年", "罗伊客": "罗伊客",
    "哈桑": "哈桑", "雨卓承": "雨卓承", "雨卓承·隐居": "雨卓承·隐居",
    "程沐华·青年": "程沐华·青年", "韦柔丝·困境": "韦柔丝·困境", "肖红": "肖红",
    "钱南撰": "钱南撰", "阿依努尔": "阿依努尔", "牡丹": "牡丹", "提多罗吒": "提多罗吒",
    "卫栖梧": "卫栖梧", "谢云流": "谢云流", "武逸青": "武逸青",
}


def parse_30159() -> dict:
    """解析 30159：每个 BOSS 取「自己的技能块」（含 普通攻击 的那块，跳过前面的友方 NPC 块）。"""
    lines = [l.replace("\u00a0", " ").strip() for l in S3.read_text(encoding="utf-8").splitlines()]
    n = len(lines)
    cands: dict[str, list] = {}
    for i, l in enumerate(lines):
        if not l:
            continue
        canon = BOSS_30159.get(l)
        if not canon:
            continue
        nxt = ""
        j = i + 1
        while j < n and not lines[j]:
            j += 1
        if j < n:
            nxt = lines[j]
        if nxt.startswith("原始来源") or nxt.startswith("普通攻击") or "原始来源" in nxt:
            cands.setdefault(canon, []).append((i, l, nxt))
    chosen = {}
    for canon, lst in cands.items():
        if canon == "武逸青":
            pick = next((x for x in lst if "精英·" in x[1]), lst[0])
        else:
            pick = next((x for x in lst if x[2].startswith("普通攻击")), None)
            if pick is None:
                pick = next((x for x in lst if "原始来源" in x[2]), lst[0])
        chosen[canon] = pick[0]
    ordered = sorted((i, c) for c, i in chosen.items())
    out = {}
    for k, (i0, canon) in enumerate(ordered):
        i1 = ordered[k + 1][0] if k + 1 < len(ordered) else n
        cur = None
        entries = []
        for idx in range(i0 + 1, i1):
            l = lines[idx]
            if not l:
                continue
            nxt = ""
            j = idx + 1
            while j < i1 and not lines[j]:
                j += 1
            if j < i1:
                nxt = lines[j]
            base = None
            if l.startswith("普通攻击") or l.startswith("原始来源") or l.startswith("友方"):
                base = None
            elif 2 <= len(l) <= 28 and nxt and ("。" in nxt or re.match(r"^\d+层", nxt)):
                b = re.sub(r"[（(][^）)]*[）)]", "", l).strip()
                BAD_START = ("当", "若", "每", "对", "在", "该", "此", "同时", "如果", "被", "获得", "造成",
                             "选择", "随机", "使", "进入", "战斗开始", "技能结束", "期间", "之后", "此时",
                             "延迟", "立即", "召唤", "玩家", "所有", "普通", "以上", "以下", "并", "且",
                             "但", "而", "所", "与", "和", "或", "可", "不", "没", "有", "无", "只", "需",
                             "先", "再", "然", "后", "最", "更", "触发", "消耗", "持续", "命中", "击", "增",
                             "降", "提", "减", "回", "给", "附", "移", "拉", "推", "跳", "冲", "读", "蓄")
                if (2 <= len(b) <= 12 and not re.search(r"[。，、；：:？！?%\d]", b)
                        and not b.startswith(BAD_START) and "对应" not in b and "来源" not in b):
                    base, mark = split_mark(l)
                    if len(base) >= 2:
                        cur = {"name": disp_name(base, mark), "base": base, "mark": mark, "desc": ""}
                        entries.append(cur)
            if base is None and cur is not None:
                cur["desc"] = (cur["desc"] + " " + l).strip()
        entries = [e for e in entries if clean(e["desc"])]
        for e in entries:
            e["desc"] = clean(e["desc"])
        if entries:
            out[canon] = entries
    return out


# ---------------------------------------------------------------------------
# 合并
# ---------------------------------------------------------------------------

def _info_score(t: str) -> float:
    t = t or ""
    score = len(t)
    score += 6 * len(re.findall(r"\d", t))
    for kw in ("蓄力", "破绽", "debuff", "buff", "持续", "层", "秒", "尺", "刷新", "范围", "立即", "重伤", "穿透"):
        score += 4 * t.count(kw)
    return score


def _find_match(base: str, b_entries: list, used: set):
    k = key_of(base)
    for i, e in enumerate(b_entries):
        if i in used:
            continue
        if key_of(e["base"]) == k:
            return i
    # 包含匹配（长度 >= 2，且较短一方不短于 2 字）
    for i, e in enumerate(b_entries):
        if i in used:
            continue
        kb = key_of(e["base"])
        if len(k) >= 2 and len(kb) >= 2 and (k in kb or kb in k):
            return i
    return -1


def _split_dodge_from_49421(text: str):
    """49421 的括号处理说明：取末尾顶层括号组（保留括号）。"""
    d = (text or "").strip()
    depth = 0
    groups = []
    for i, ch in enumerate(d):
        if ch in "（(":
            if depth == 0:
                start = i
            depth += 1
        elif ch in "）)" and depth > 0:
            depth -= 1
            if depth == 0:
                groups.append((start, i))
    for st, en in reversed(groups):
        tail = d[en + 1:].strip(" 。；;!！")
        if not tail and st >= 6:
            head = d[:st].strip(" ，。；：、")
            inner = d[st + 1:en].strip()
            if head and len(inner) >= 3:
                return head, inner
            if head and inner:
                return head, inner
    return d, ""


def merge(s1: dict, s2: dict, s3: dict | None = None) -> dict:
    """三源合并：30159 完整机制为主；49421 提供躲法/实战补充；62265 提供 51+ 改动。"""
    s3 = s3 or {}
    out = {}
    all_bosses = []
    for b in list(s1["order"]) + list(s3.keys()) + list(s2.keys()):
        if b not in all_bosses and b != "恶战":
            all_bosses.append(b)
    for boss in all_bosses:
        a = (s1["bosses"].get(boss) or {}).get("entries") or []
        b = list(s2.get(boss) or [])
        c = list(s3.get(boss) or [])
        # 先准备 49421 的 (text, dodge)
        a_prep = []
        for e in a:
            raw = clean(e.get("raw", ""))
            text_a, dodge = _split_dodge_from_49421(raw)
            a_prep.append({"base": e["base"], "name": e["name"], "text": text_a, "dodge": dodge})
        used_a, used_b = set(), set()
        merged = []

        def mk_entry(nm, base, text, dodge="", extra="", mark=""):
            mtype, params, cast = guess_type(nm, text + " " + extra, dodge or "")
            m = {"name": nm, "type": mtype}
            if params:
                m["params"] = params
            if cast:
                m["cast"] = cast
            m["text"] = text
            if extra and len(extra) >= 4:
                m["extra"] = extra
            if dodge:
                m["dodge"] = dodge
            m["_base"] = base
            return m

        def match_idx(base, arr, used):
            k = key_of(base)
            for i, e in enumerate(arr):
                if i not in used and key_of(e["base"]) == k:
                    return i
            for i, e in enumerate(arr):
                if i in used:
                    continue
                kb = key_of(e["base"])
                if len(k) >= 2 and len(kb) >= 2 and (k in kb or kb in k):
                    return i
            return -1

        if c:
            # ---- 有 30159 完整机制：以它为主 ----
            for e in c:
                base = e["base"]
                ia = match_idx(base, a_prep, used_a)
                text_c = clean(e["desc"])
                dodge, extra = "", ""
                if ia >= 0:
                    used_a.add(ia)
                    ap = a_prep[ia]
                    dodge = ap["dodge"] or ""
                    if ap["text"] and _info_score(ap["text"]) > 0 and ap["text"] not in text_c:
                        extra = ap["text"]
                ib = match_idx(base, b, used_b)
                if ib >= 0:
                    used_b.add(ib)
                    tb = clean(b[ib]["desc"])
                    if tb and tb not in text_c:
                        extra = (extra + "　【51+/后续改动】" + tb).strip() if extra else "【51+/后续改动】" + tb
                merged.append(mk_entry(e["name"], base, text_c, dodge, extra, e.get("mark", "")))
            # 49421 里 30159 没写的（新机制/补充）
            for i, ap in enumerate(a_prep):
                if i in used_a:
                    continue
                if not ap["text"] and not ap["dodge"]:
                    continue
                nm = next((x["name"] for x in a if x["base"] == ap["base"]), disp_name(ap["base"], ""))
                ib = match_idx(ap["base"], b, used_b)
                extra = ""
                if ib >= 0:
                    used_b.add(ib)
                    tb = clean(b[ib]["desc"])
                    if tb and tb not in ap["text"]:
                        extra = "【51+/后续改动】" + tb
                merged.append(mk_entry(nm, ap["base"], ap["text"] or ap["dodge"], ap["dodge"], extra))
            # 62265 独有
            for i, e in enumerate(b):
                if i in used_b:
                    continue
                tb = clean(e["desc"])
                if not tb:
                    continue
                merged.append(mk_entry(e["name"], e["base"], tb))
        else:
            # ---- 没有 30159：沿用 49421 为主 + 62265 改动 ----
            for ap in a_prep:
                ia_text = ap["text"]
                ib = match_idx(ap["base"], b, used_b)
                text, extra = ia_text, ""
                if ib >= 0:
                    used_b.add(ib)
                    tb = clean(b[ib]["desc"])
                    if tb and tb not in ia_text:
                        extra = "【51+/后续改动】" + tb
                merged.append(mk_entry(disp_name(ap["base"], ""), ap["base"], text or ap["base"],
                                       ap["dodge"], extra))
            for i, e in enumerate(b):
                if i in used_b:
                    continue
                tb = clean(e["desc"])
                if not tb:
                    continue
                merged.append(mk_entry(e["name"], e["base"], tb))

        merged = [m for m in merged
                  if not (m.get("_base") == boss and len((m.get("text") or "").strip()) <= len(boss) + 6)
                  and not _is_junk(m)]
        merged = apply_combine(boss, merged)
        out[boss] = merged
    return out


JUNK_NAMES = {"机制", "注", "基础", "固定循环", "特殊机制", "机制技能", "随机抽取技能如下",
              "组合释放的技能", "破绽", "阶段", "说明", "小怪", "小怪名称", "注意事项",
              "固定技能", "循环阶段", "空蓝后", "第一次", "第二次", "第三次", "白雾", "球",
              "第二阶段", "追击", "白露对应瓶子", "朱云对应白鹤", "碧海对应小船", "黑洞对应灯",
              "平静", "火环", "分身"}


JUNK_NAMES |= {"胡鞑", "武逸青", "萧沙", "神策盾卫", "绞喉", "这个时间段需要依次处理", "操作",
               "相同时", "不同时", "普通攻击", "第一阶段", "第二阶段", "第三阶段", "第四阶段",
               "水下阶段", "木筏阶段", "若下30%", "总结", "原理", "（打法", "小怪阶段", "分身阶段",
               "循环阶段"}


def _is_junk(m: dict) -> bool:
    b = (m.get("_base") or "").strip()
    if b in JUNK_NAMES - {"小怪"}:
        return True
    if re.fullmatch(r"\d+%?.{0,3}", b) or re.fullmatch(r"第[一二三四五六七八九十]+次", b):
        return True
    if re.match(r"^[①②③④⑤⑥⑦⑧⑨⑩]", b):
        return True
    txt = (m.get("text") or "").strip()
    if len(txt) <= 1:
        return True
    # 小怪/侍从的普通攻击说明不是 BOSS 机制，过滤掉（保留带会心/debuff 的特殊普攻）
    if txt.startswith("普通攻击") and len(txt) < 55 and not any(k in txt for k in ("会心", "debuff", "效果")):
        return True
    return False


def apply_combine(boss: str, entries: list) -> list:
    groups = COMBINE.get(boss) or []
    if not groups:
        return entries
    for main_name, other_name in groups:
        ik = next((i for i, e in enumerate(entries) if e.get("_base") == other_name), -1)
        im = next((i for i, e in enumerate(entries) if e.get("_base") == main_name), -1)
        if ik < 0 or im < 0:
            continue
        a, b = entries[im], entries[ik]
        new_name = f"{main_name} + {other_name}"
        text = f"【{main_name}】{a.get('text','')}"
        if a.get("extra"):
            text += f"（补充：{a['extra']}）"
        text += f"　【{other_name}】{b.get('text','')}"
        if b.get("extra"):
            text += f"（补充：{b['extra']}）"
        dodge_parts = []
        for x in (a, b):
            if x.get("dodge") and x["dodge"] not in dodge_parts:
                dodge_parts.append(x["dodge"])
        name = disp_name(new_name.split(" + ")[0], "") + " + " + other_name
        # 保留主名的破绽标记
        if "（" in a.get("name", ""):
            mark = a["name"][a["name"].find("（") + 1:a["name"].rfind("）")]
            name = f"{main_name}（{mark}）+ {other_name}"
        m = {"name": name, "type": "chase", "params": {"radius": 6}, "text": text}
        if dodge_parts:
            m["dodge"] = "；".join(dodge_parts)
        ov = COMBINE_OVERRIDE.get((boss, new_name)) or {}
        m.update({k: v for k, v in ov.items() if k != "name"})
        m["_base"] = f"{main_name}+{other_name}"
        merged = []
        for i, e in enumerate(entries):
            if i == im:
                merged.append(m)
            elif i == ik:
                continue
            else:
                merged.append(e)
        entries = merged
    return entries


def guess_type(name: str, text: str, dodge: str):
    t = name + " " + text + " " + dodge
    cast = None
    mc = re.search(r"(?:读条|蓄力)\s*([\d.]+)\s*秒", t)
    if mc:
        try:
            cast = float(mc.group(1))
        except ValueError:
            cast = None
    if "马车" in name:
        return "cart", {"laps": 4, "adds": ["弓手", "弓手", "甲士", "甲士"]}, None
    if "地裂" in name:
        return "chase", {"radius": 6}, None
    if "暗狼蚀日" in name:
        return "leap", {"radius": 8}, None
    if "反弹" in t or "反伤" in t:
        return "reflect", {}, cast
    if "矩形" in t and "圈" not in name:
        return "rect", {"width": 6, "length": 24, "dir": 90}, cast
    if "扇形" in t or ("面向" in t and ("AOE" in t or "面向" in name)):
        return "cone", {"angle": 120, "radius": 14, "dir": 90}, cast
    if "打断" in t and ("读条" in t or "打断" in name):
        return "interrupt", {}, cast or 3.0
    if any(k in name for k in ("小怪", "分身", "甲人", "木人", "号令", "弟子", "铜钱会", "圣祭门",
                                "援兵", "灵虫", "傀儡", "机甲", "毒蛇", "蝮蛇", "木符", "火灵", "血球", "藤蔓")) or \
            any(k in t for k in ("召唤", "刷新", "小怪")):
        if "驱散" not in name and "打断" not in name:
            return "adds", {"count": 3}, cast
    if ("驱散" in name or "可驱散" in t or "驱散" in t and ("减伤" in t or "增益" in t or "护盾" in t)):
        return "dispel", {}, cast
    if any(k in t for k in ("全团", "所有目标", "全体", "大范围", "全场", "50尺", "60尺", "100尺")):
        return "raid", {}, cast
    if any(k in t for k in ("扶摇", "滞空", "跳过去", "跳起", "二段跳", "跳跃")) and "圈" not in name:
        return "jump", {"radius": 7}, cast
    if any(k in t for k in ("脚下", "点名", "随机", "目标位置")):
        return "circle", {"radius": 7, "target": "player"}, cast
    return "circle", {"radius": 8, "target": "boss"}, cast


def parse():
    s1 = parse_49421()
    s2 = parse_62265()
    s3 = parse_30159()
    data = merge(s1, s2, s3)
    for boss, entries in data.items():
        for e in entries:
            base = e.get("_base") or split_mark(e.get("name", ""))[0]
            ov = TYPE_OVERRIDES.get((boss, base))
            if ov:
                e["type"], e["params"] = ov[0], dict(ov[1])
            tx = TEXT_OVERRIDES.get((boss, base))
            if tx:
                e["text"] = tx
    # 同名机制（不同阶段/不同攻略写法）合并成一条，避免重复卡片
    for boss, entries in data.items():
        seen, ded = {}, []
        for e in entries:
            k = key_of(e.get("_base") or split_mark(e.get("name", ""))[0])
            if k in seen:
                old = seen[k]
                tx = (e.get("text") or "").strip()
                if tx and tx not in (old.get("text") or ""):
                    old["text"] = ((old.get("text") or "") + "　【另一种情况】" + tx).strip()
                dg = (e.get("dodge") or "").strip()
                if dg and dg not in (old.get("dodge") or ""):
                    old["dodge"] = ((old.get("dodge") or "") + "；" + dg).strip("；")
                continue
            seen[k] = e
            ded.append(e)
        data[boss] = ded
    data["秦雷"] = [dict(e) for e in QINLEI]
    tips = {b: (v.get("tips") or []) for b, v in s1["bosses"].items()}
    return data, tips


TEXT_OVERRIDES = {
    ("源明雅", "布阵"): "蓄力施法进行五行链接（施法时间由 3 秒提高到 5 秒），累计释放 5 次布阵后会在场地上形成完整的五行术阵法。",
}

CHANGE_HINTS = ("更改为", "不再", "新增", "破绽更改为", "施法时间从", "伤害提高", "持续到技能结束。")


def audit(data: dict):
    """自查：文字过短 / 只是改动说明 / 没有处理方式的条目（供人工复核）。"""
    short, change_only, no_dodge = [], [], []
    for b, lst in data.items():
        for e in lst:
            t = (e.get("text") or "").strip()
            if len(t) < 16:
                short.append((b, e["name"], t[:30]))
            if any(t.startswith(k) for k in CHANGE_HINTS) and len(t) < 80:
                change_only.append((b, e["name"], t[:40]))
            if not e.get("dodge"):
                no_dodge.append((b, e["name"]))
    print(f"自查：{len(short)} 条文字偏短，{len(change_only)} 条疑似只是改动说明，{len(no_dodge)} 条缺处理方式")
    for tag, arr in (("文字偏短", short), ("疑似改动说明", change_only)):
        if arr:
            print(f"--- {tag} ---")
            for b, n, t in arr[:30]:
                print(f"  {b} · {n} :: {t}")


def main(argv=None):
    data, tips = parse()
    if "--audit" in (argv or sys.argv):
        audit(data)
        return 0
    if "--dry" in (argv or sys.argv):
        for k, v in data.items():
            print(f"{k}: {len(v)}")
            for e in v[:4]:
                print("   ", e["name"], "|", e["type"], "|", e["text"][:40], "||", (e.get("extra") or "")[:30], "||", (e.get("dodge") or "")[:30])
        return 0
    clean_data = {}
    for boss, entries in data.items():
        out = []
        for e in entries:
            d = {k: v for k, v in e.items() if not k.startswith("_")}
            out.append(d)
        clean_data[boss] = out
    body = yaml.safe_dump({"bosses": clean_data}, allow_unicode=True, sort_keys=False, width=200)
    OUT.write_text(HEADER + body, encoding="utf-8")
    n = sum(len(v) for v in clean_data.values())
    print(f"已写入 {OUT}：{len(clean_data)} 个 BOSS / {n} 条机制")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
