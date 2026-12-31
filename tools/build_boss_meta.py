# -*- coding: utf-8 -*-
"""生成 data/boss_meta.yaml：BOSS 分类（普通/异象/精英）+ 基础精耐 + 精耐计算技能表 + 打法要点。

数据来源：
  - tools/baizhan_bosses.json  ：参考工具 cyan77/baizhan-skill 的 BOSS 基础资料（精神/耐力属性、分类、可交易标记）
                                 https://github.com/cyan77/baizhan-skill  （data/baizhan-bosses.json）
  - tools/jx3box_49421.md      ：BOSS 顺序、打法要点（tips）
  - data/weekly.json           ：本周地图（异象/精英标记校对）

用法： python tools/build_boss_meta.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_mechanics as BM  # noqa: E402

OUT = ROOT / "data" / "boss_meta.yaml"
REF = ROOT / "tools" / "baizhan_bosses.json"

BOSS_ALIAS = {
    "上衫勇刀": "上杉勇刀",
    "杜姬欣/钱宗龙": "钱宗龙",
    "青年谢云流": "谢云流·青年",
}
SKILL_FIX = {
    "孤傲战鰭": "孤傲战鳍",
    "电掣昆吾": "电挈昆吾",
    "无我无剑": "无我无剑式",
    "三环套月": "三环套月式",
}
CAT_FIX = {"上衫勇刀": "普通", "杜姬欣/钱宗龙": "普通"}


def main():
    ref = json.loads(REF.read_text(encoding="utf-8"))
    rules = ref.get("rules") or {}
    local_skills = {s["name"] for s in
                    (yaml.safe_load((ROOT / "data" / "skills_full.yaml").read_text(encoding="utf-8")).get("skills") or [])}
    s1 = BM.parse_49421()
    order = list(s1["order"])
    tips = {b: (v.get("tips") or []) for b, v in s1["bosses"].items()}
    cats_49421 = {b: v.get("category") for b, v in s1["bosses"].items()}

    bosses = {}
    for b in ref.get("bosses", []):
        raw_name = b["name"]
        name = BOSS_ALIAS.get(raw_name, raw_name)
        cat = CAT_FIX.get(raw_name) or b.get("type") or cats_49421.get(name) or "普通"
        skills = []
        for s in b.get("skills", []):
            sn = SKILL_FIX.get(s["name"], s["name"])
            if sn not in local_skills:
                print("[warn] 本地技能表缺少:", name, sn)
            skills.append({"name": sn, "tradable": bool(s.get("tradable"))})
        entry = {
            "category": cat,
            "spirit": float(b.get("spirit") or 0),
            "stamina": float(b.get("stamina") or 0),
            "icon": ("icons/%s.png" % name),
            "skills": skills,
        }
        t = tips.get(name) or []
        if t:
            entry["tips"] = t[:6]
        bosses[name] = entry

    # 49421 里有、但参考资料没有的 BOSS（补分类，精耐 0）
    for b in order:
        if b not in bosses and b != "恶战":
            bosses[b] = {
                "category": cats_49421.get(b) or "普通",
                "spirit": 0.0, "stamina": 0.0,
                "icon": "icons/%s.png" % b, "skills": [], "tips": (tips.get(b) or [])[:6],
            }

    # 排序：普通 → 异象 → 精英；组内按 49421 顺序，其余追加
    cat_rank = {"普通": 0, "异象": 1, "精英": 2}
    ordered_names = []
    for cat in ("普通", "异象", "精英"):
        grp = [b for b in order if b in bosses and bosses[b]["category"] == cat]
        for b in bosses:
            if bosses[b]["category"] == cat and b not in grp:
                grp.append(b)
        ordered_names.extend(grp)
    ordered = {k: bosses[k] for k in ordered_names}
    # 补上任何遗漏分类
    for k, v in bosses.items():
        if k not in ordered:
            ordered[k] = v

    data = {
        "source": "精耐/分类参考 cyan77/baizhan-skill（data/baizhan-bosses.json，部分为推算值）；要点/顺序来自魔盒 49421",
        "max_rank": int(ref.get("maxSkillRank") or 13),
        "rules": {
            "rank_multipliers": {int(k): float(v) for k, v in (rules.get("rankMultipliers") or {}).items()},
            "three_skill_bonuses": {int(k): float(v) for k, v in (rules.get("threeSkillBonuses") or {}).items()},
            "ten_skill_bonuses": {int(k): float(v) for k, v in (rules.get("tenSkillBonuses") or {}).items()},
            "twenty_skill_bonuses": {int(k): float(v) for k, v in (rules.get("twentySkillBonuses") or {}).items()},
            "base_stat": 10000,
        },
        "bosses": ordered,
    }
    OUT.write_text(
        "# BOSS 分类 / 基础精耐 / 精耐计算技能表 / 打法要点（tools/build_boss_meta.py 生成，勿手改）\n"
        + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200),
        encoding="utf-8",
    )
    byc = {}
    for v in ordered.values():
        byc[v["category"]] = byc.get(v["category"], 0) + 1
    print(f"已写入 {OUT}：{len(ordered)} 个 BOSS {byc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
