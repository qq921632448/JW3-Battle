# -*- coding: utf-8 -*-
"""生成 data/phases.yaml：每个 BOSS 的阶段划分（阶段名 / 进入条件 / 该阶段技能）。

来源：
  - data/mechanics.yaml 的机制文本（自动提取「BOSS 气血低于 N%」「耐力打空」等转阶段条件）；
  - tools/jx3box_30159.md / 49421 / 62265 的阶段描述（人工覆盖 PHASE_OVERRIDES 校准）。

用法： python tools/build_phases.py
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MECH = ROOT / "data" / "mechanics.yaml"
OUT = ROOT / "data" / "phases.yaml"

# 人工校准（按攻略原文：30159 阶段标题 / 49421 阶段描述）
PHASE_OVERRIDES: dict[str, list[dict]] = {
    "上杉勇刀": [
        {"name": "第一阶段", "cond": "开场 · 100% 气血",
         "skills": ["隐忍", "钉刺", "一刀·破竹割（黄1）", "一刀·锤柄", "蝎尾闪"]},
        {"name": "第二阶段", "cond": "气血低于 50% 时更换武器为长枪（外功伤害 +20%，持续到战斗结束）",
         "skills": ["枪法·散阵（白色3+5-1）", "枪法·掠阵（黄色5）", "枪法·铁林（10白色8-2）"],
         "note": "41层及以上：低于50%额外刷新2个一刀流精英弟子（一刀·浮尘）"},
    ],
    "谢云流": [
        {"name": "第一阶段", "cond": "开场 · 100% 气血（气场阶段）",
         "skills": ["豪气剑空（紫色5）", "万剑归宗", "剑冲阴阳", "气场（紫色∞-1）", "凌太虚·霄风",
                    "碎星辰·返", "生太极", "吞日月·虚空", "韬光养晦", "融合", "纵断千浪", "千刃斩魔"]},
        {"name": "第二阶段", "cond": "气血低于 80% 时回到场地中间不再移动",
         "skills": ["坐忘无我", "九转归一", "居合·贯诚（黄色5-1）", "六合独尊", "气场（紫色∞-1）",
                    "纵断千浪", "灼烧"]},
        {"name": "第三阶段", "cond": "气血低于 60% 后（可缓慢移动，继承第二阶段除坐忘无我以外的技能）",
         "skills": ["渐影凝视（紫色14-2）", "一闪·幻狼", "剑气扩撒", "月流斩", "岩浆喷射",
                    "一闪·初景（黄色5）", "落石", "一闪·终", "幻歌"]},
    ],
    "谢云流·青年": [
        {"name": "第一阶段", "cond": "100%~30% 气血：缓慢朝玩家移动，单个技能（可强化）",
         "skills": ["剑冲阴阳", "三环套月", "八荒归元", "无我无剑", "万剑归宗", "月流斩"]},
        {"name": "第二阶段", "cond": "90% 以下：左右移动并连续释放 3 个组合技能（至少 1 个强化）；30% 以下：后退单个非强化",
         "skills": ["三环套月", "八荒归元", "无我无剑", "万剑归宗", "月流斩"]},
        {"name": "空蓝阶段", "cond": "空蓝后：凭虚御风 / 坐忘无我 / 梯云纵（白3），结束后 BOSS 满蓝重复阶段",
         "skills": ["凭虚御风", "坐忘无我", "梯云纵"]},
        {"name": "血量阶段", "cond": "60% 血：百刃斩魔；50% 以下梯云纵先出 空啸太玄剑；30% 血：纵断千浪",
         "skills": ["百刃斩魔", "空啸太玄剑", "纵断千浪"]},
    ],
    "公孙二娘": [
        {"name": "千影霓裳诀", "cond": "开场固定循环：千影霓裳诀 → 技能循环阶段（白破）→ 千影霓裳诀+小怪 → 技能循环阶段（蓝破）",
         "skills": ["千影霓裳诀", "剑舞三川", "袖转千华", "玉魄惊鸾", "云海听弦", "霞袖回春"]},
        {"name": "踩圈阶段", "cond": "击杀小怪后 5 个粉圈变白圈：踩对白圈转阶段；踩错循环并叠 buff（5 层团灭）",
         "skills": ["剑舞三川", "袖转千华", "玉魄惊鸾", "云海听弦", "霞袖回春"]},
        {"name": "分身阶段", "cond": "每两波循环出现一次分身（踩圈后）；分身死亡后攻击者获得剑破虚空",
         "skills": ["剑心通明debuff", "剑破虚空"]},
        {"name": "循环阶段", "cond": "随机释放 2-3 次技能：全员规避则出破绽（白破 4 秒），否则不出",
         "skills": ["帝骖龙翔", "玉魄惊鸾", "流云拂月", "霓裳踏云", "剑影留痕", "剑破虚空"]},
    ],
    "阿基修斯": [
        {"name": "第一阶段", "cond": "开场 · 气血 70% 以上",
         "skills": ["海魂破", "夺命突", "海潮涌动", "海魂波动", "夜叉探海", "深海之门", "海蛇投枪",
                    "狂鲨鳌卡", "脆弱的铁板", "钉板", "孤傲战鳍"]},
        {"name": "木筏阶段", "cond": "气血低于 70% 后进入木筏阶段（全员上木筏 20 秒，移速 +60%）",
         "skills": ["精华滋润", "怒涛翻涌", "水龙卷", "海啸山崩", "风暴之眼"],
         "note": "所有风暴之眼解除后转阶段"},
        {"name": "水下阶段", "cond": "约 40% 以下进入水下阶段（注意呼吸条；转阶段打掉脆弱的铁板）",
         "skills": ["磨刃撕裂（挣扎结束·蓝色-2）"],
         "note": "深海之门：第一时间贴墙，按住 W 往外走"},
    ],
    "秦雷": [
        {"name": "第一阶段", "cond": "开场 · 常规循环（100% 气血）",
         "skills": ["小怪（弓手/甲士）", "马车", "积气法门（黄1）", "暗狼蚀日（白2/3）",
                    "暗狼爪袭（白2/3）", "黑煞落贪狼（白2/3）", "七煞崩拳", "心眼泯灭（红2）"],
         "note": "白2/白3 破绽打真元连闪"},
        {"name": "虚体阶段", "cond": "秦雷耐力被打空（或特定阶段结束）→ 获得「虚体」",
         "skills": ["虚体（白3）"], "note": "受到外功伤害 +30%，白3 爆发窗口"},
    ],
    "阿依努尔": [
        {"name": "第一阶段", "cond": "开场 · 常规循环",
         "skills": ["绞首", "火焰吞吐", "火焰之种", "火浪翻涌", "引燃"]},
        {"name": "火云召唤", "cond": "火云召唤读条（油罐出现）",
         "skills": ["油罐", "火云召唤"], "note": "1 人接罐二段跳；引燃读条时选中 BOSS 二段跳丢罐"},
    ],
    "萧武宗": [
        {"name": "常规阶段", "cond": "开场 · 常规循环",
         "skills": ["明王侧目", "武夷殉葬", "匡庐见魔", "死城啸声", "九嶷环岳葬", "云湖天葬",
                    "神树夺珠", "生死戏龙", "嵩岳不动", "非天祭剑", "一剑·诔辞"]},
        {"name": "胧之生念", "cond": "BOSS 蓝量低于 10% 时必出（黄3），随后回满蓝量",
         "skills": ["胧之生念"]},
    ],
    "韦柔丝·困境": [
        {"name": "常规阶段", "cond": "开场 · 常规循环",
         "skills": ["葬魂血爪", "血龙甩尾", "葬魂钉", "三阳穿心掌", "血雾龙相", "赤龙瞪目",
                    "龙象般若功", "灵狐截刃"]},
        {"name": "内场阶段", "cond": "血狱隐杀：进入内场（矩形）", "skills": ["血狱隐杀"]},
    ],
    "肖红": [
        {"name": "常规阶段", "cond": "开场 · 常规循环",
         "skills": ["七荒黑牙", "软蝮鞭", "八擒", "万蛇骨", "迷心醉", "万毒缚身", "竹菱镖"]},
        {"name": "蛊毒阶段", "cond": "蛊毒召唤：BOSS 无敌并召唤 3 只蛇（赤炼金蛇/赤炼巨虿/赤炼天龙），未解除则团灭",
         "skills": ["蛊毒召唤", "赤炼金蛇", "赤炼巨虿", "赤炼天龙"], "note": "白3 杀死三只蛇后结束该阶段并出绿破"},
    ],
}


def base_name(n: str) -> str:
    return re.sub(r"[（(][^）)]*[）)]", "", n or "").strip()


def _self_hp_threshold(boss: str, text: str) -> int | None:
    """提取「BOSS 自身气血低于 N%」的转阶段阈值（排除玩家/目标/被命中）。"""
    t = text or ""
    pats = [
        r"(?:当|若|在)?(?:{b}|自身|其|BOSS)?\s*(?:气血|血量)(?:值)?(?:首次)?\s*低于\s*(\d+)\s*%",
        r"首次低于\s*(\d+)\s*%气血",
        r"气血(?:值)?首次低于\s*(\d+)\s*%",
    ]
    for pat in pats:
        for m in re.finditer(pat.format(b=re.escape(boss)), t):
            pre = t[max(0, m.start() - 12):m.start()]
            if any(k in pre for k in ("玩家", "目标", "被命中", "队友", "携带", "拥有", "该", "每")):
                continue
            try:
                v = int(m.group(1))
            except Exception:
                continue
            if 1 <= v <= 95:
                return v
    return None


def _self_rage_empty(boss: str, text: str) -> bool:
    t = text or ""
    return bool(re.search(r"耐力(?:值)?(?:为0|被打空|降到0|降为0|归零)", t)) or "耐力值为0时" in t


def auto_phases(boss: str, entries: list[dict]) -> list[dict]:
    groups: dict[int, list[str]] = {}
    base: list[str] = []
    for e in entries:
        nm = e.get("name", "")
        text = (e.get("text") or "") + " " + (e.get("extra") or "")
        thr = _self_hp_threshold(boss, text)
        if thr is None and _self_rage_empty(boss, text):
            thr = 0
        if thr is None:
            base.append(nm)
        else:
            groups.setdefault(thr, []).append(nm)
    if not groups:
        return [{
            "name": "单阶段",
            "cond": "开场 · 全程（无明确阶段转换，按破绽/技能循环处理）",
            "skills": base[:16],
        }]
    phases = [{"name": "第一阶段", "cond": "开场 · 100% 气血（常规循环）", "skills": base}]
    for k, thr in enumerate(sorted(groups.keys(), reverse=True), start=2):
        if thr == 0:
            phases.append({"name": f"第{_cn(k)}阶段（状态）", "cond": "BOSS 耐力被打空（或技能结束触发）",
                           "skills": groups[thr]})
        else:
            phases.append({"name": f"第{_cn(k)}阶段", "cond": f"BOSS 气血低于 {thr}% 时",
                           "skills": groups[thr]})
    return phases


_CN = "一二三四五六七八九十"


def _cn(n: int) -> str:
    return _CN[n - 1] if 1 <= n <= len(_CN) else str(n)


def main():
    mech = (yaml.safe_load(MECH.read_text(encoding="utf-8")) or {}).get("bosses") or {}
    out = {}
    for boss, entries in mech.items():
        ov = PHASE_OVERRIDES.get(boss)
        phases = ov if ov else auto_phases(boss, entries)
        # 只保留真实存在的技能名（避免手写覆盖里名字写错）
        names = {e.get("name", "") for e in entries}
        base_map = {}
        for n in names:
            base_map.setdefault(base_name(n), n)
        clean = []
        for ph in phases:
            sk = []
            for s in ph.get("skills") or []:
                if s in names:
                    sk.append(s)
                elif base_name(s) in base_map:
                    sk.append(base_map[base_name(s)])
            clean.append({"name": ph.get("name", ""), "cond": ph.get("cond", ""),
                          "skills": sk, **({"note": ph["note"]} if ph.get("note") else {})})
        out[boss] = {"phases": clean}
    data = {
        "source": "阶段划分由 tools/build_phases.py 生成：30159/49421 阶段描述人工校准 + 机制文本阈值条件自动提取",
        "bosses": out,
    }
    OUT.write_text(
        "# BOSS 阶段（阶段名 / 进入条件 / 该阶段技能）——tools/build_phases.py 生成，勿手改\n"
        + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200),
        encoding="utf-8",
    )
    multi = sum(1 for v in out.values() if len(v["phases"]) > 1)
    print(f"已写入 {OUT}：{len(out)} 个 BOSS，其中 {multi} 个有明确阶段划分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
