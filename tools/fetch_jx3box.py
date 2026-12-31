# -*- coding: utf-8 -*-
"""从 JX3BOX(魔盒) 拉取百战数据，生成本地数据文件。

产出：
  data/weekly.json        本周 130 层 BOSS/词缀分布（每周一自动刷新，也可手动跑本脚本）
  data/skills_full.yaml   全部百战招式（167 条：颜色/占用/调息/效果/掉落首领/技能介绍）
  data/icons/*.png        BOSS 头像（与 weekly.json 对应的层数卡片用）

用法：python tools/fetch_jx3box.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ICONS = os.path.join(DATA, "icons")
SKILL_ICONS = os.path.join(DATA, "skill_icons")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) baizhan-helper/0.7"

API_MAP = "https://cms.jx3box.com/api/cms/app/monster/map"
API_BOSS = "https://node.jx3box.com/monster/boss"
API_SKILLS = "https://node.jx3box.com/monster/skills"
API_EFFECTS = "https://node.jx3box.com/monster/effects"
ICON_CDN = "https://img.jx3box.com/pve/baizhan/"
# 技能图标（魔盒 _Q() 拼法：iconPath + "icon/" + IconID + ".png"）
SKILL_ICON_CDN = "https://icon.jx3box.com/icon/"

# 与魔盒网页一致的枚举（来自其前端常量）
COLORS = {0: "无", 1: "无", 2: "黄", 3: "蓝", 4: "绿", 5: "红", 6: "紫", 7: "黑"}
TYPES = {
    1: "伤害", 2: "精神打击", 3: "耐力打击", 4: "伤害增益", 5: "打断",
    6: "驱散敌方增益", 7: "驱散友军减益", 8: "恢复精神", 9: "恢复耐力",
    10: "控制", 11: "生存", 12: "召唤", 13: "解除控制", 14: "其他",
}
# 层数特殊效果 → 展示用短标签 + 额外奖励印数（按效果名）
EFFECT_TAG = {
    "因陀罗的胜机": "",
    "阿修罗的悟性": "秒杀首领",
    "阿修罗的幸运": "稀有提高",
    "因陀罗的护佑": "随机前进",
    "因陀罗的策略": "后六翻倍",
    "因陀罗的战术": "前六减半",
    "阿修罗的本性": "",
    "阿修罗的愤怒": "后跃三步",
    "因陀罗的迂回": "逆向前进",
}
# 本赛季异象首领（异变）—— 来自官方 12/28 更新公告
VARIANT_BOSSES = {"程沐华·青年", "韦柔丝·困境", "肖红", "雨卓承·隐居"}


def get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.jx3box.com/fb/baizhan"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def get_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.jx3box.com/fb/baizhan"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def safe_name(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", s)


def icon_url(b: dict) -> str:
    path = (b.get("ImagePath") or "").replace("\\", "/")
    base = os.path.basename(path).split(".")[0].lower()
    if not base:
        return ""
    return f"{ICON_CDN}{base}_{b.get('ImageFrame')}.png"


def week_start_of(dt: datetime) -> datetime:
    d = dt - timedelta(days=dt.weekday())
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def build_skills(raw_skills):
    out = []
    for x in raw_skills:
        if x.get("bDeprecated"):
            continue
        parsed = x.get("ParsedSkill") or {}
        skill = x.get("Skill") or {}
        tip = json.dumps(parsed.get("tooltip") or [], ensure_ascii=False)
        m = re.search(r"(\d+)秒调息", tip)
        cd = int(m.group(1)) if m else 0
        icon_id = int(str(skill.get("IconID") or "0").strip() or 0) if str(skill.get("IconID") or "").strip().isdigit() else 0
        out.append({
            "name": x["szSkillName"],
            "id": x.get("dwInSkillID"),
            "icon": icon_id,
            "color": COLORS.get(x.get("nColor"), "无"),
            "cost": int(x.get("nCost") or 1),
            "cd": cd,
            "types": [TYPES.get(t, str(t)) for t in (x.get("szType") or [])],
            "source": x.get("szBossName") or "",
            "sex": int(x.get("nSex") or 0),
            "short": skill.get("HelpDesc") or skill.get("SimpleDesc") or "",
            "desc": parsed.get("desc") or skill.get("Desc") or "",
        })
    out.sort(key=lambda s: (s["source"], s["name"]))
    return out


def yaml_quote(s: str) -> str:
    if s is None:
        return "''"
    s = str(s).replace("\r", "")
    if s == "" or re.search(r'[:#\-\[\]{},&*!|>\'"%@`\n]|^\s|\s$', s):
        return json.dumps(s, ensure_ascii=False)
    return s


def dump_skills_yaml(skills) -> str:
    lines = [
        "# 百战招式全表（由 tools/fetch_jx3box.py 从 JX3BOX 魔盒数据生成，勿手改）",
        "# color 破绽颜色 / cost 占用(1-3) / cd 调息秒 / types 效果 / source 掉落首领 / desc 技能介绍（[a/b/..] 为 1-10 重数值）",
        "skills:",
    ]
    for s in skills:
        lines.append(f"  - name: {yaml_quote(s['name'])}")
        lines.append(f"    color: {yaml_quote(s['color'])}")
        lines.append(f"    cost: {s['cost']}")
        lines.append(f"    cd: {s['cd']}")
        if s.get("icon"):
            lines.append(f"    icon: {s['icon']}")
        lines.append("    types: [" + ", ".join(yaml_quote(t) for t in s["types"]) + "]")
        lines.append(f"    source: {yaml_quote(s['source'])}")
        if s["sex"]:
            lines.append(f"    sex: {s['sex']}")
        lines.append(f"    short: {yaml_quote(s['short'])}")
        lines.append(f"    desc: {yaml_quote(s['desc'])}")
    return "\n".join(lines) + "\n"


def main():
    os.makedirs(ICONS, exist_ok=True)
    print("拉取本周地图 ...")
    mp = get_json(API_MAP)["data"]
    floors_raw = mp["data"]
    print("拉取 BOSS 表 ...")
    bosses_raw = [b for b in get_json(API_BOSS)["data"] if b.get("dwNpcID")]
    print("拉取招式表 ...")
    skills_raw = get_json(API_SKILLS)["data"]["list"]
    print("拉取层效果 ...")
    effects = {e["nID"]: e for e in get_json(API_EFFECTS)["data"]}

    by_npc = {}
    for b in bosses_raw:
        by_npc.setdefault(b["dwNpcID"], b)

    # 技能表
    skills = build_skills(skills_raw)
    with open(os.path.join(DATA, "skills_full.yaml"), "w", encoding="utf-8") as f:
        f.write(dump_skills_yaml(skills))
    print(f"skills_full.yaml: {len(skills)} 条")

    # 技能图标（已存在则跳过）
    os.makedirs(SKILL_ICONS, exist_ok=True)
    got, miss_icon = 0, []
    for s in skills:
        iid = s.get("icon") or 0
        if not iid:
            continue
        dst = os.path.join(SKILL_ICONS, f"{iid}.png")
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            got += 1
            continue
        try:
            data_b = get_bytes(f"{SKILL_ICON_CDN}{iid}.png")
            if data_b[:4] == b"\x89PNG":
                with open(dst, "wb") as f:
                    f.write(data_b)
                got += 1
            else:
                miss_icon.append(s["name"])
        except Exception as e:
            print("  skill icon fail", s["name"], iid, e)
            miss_icon.append(s["name"])
    print(f"skill_icons: {got} 个, 失败 {miss_icon}")

    # 本周地图
    start = datetime.fromisoformat(mp["start"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=8)))
    week_start = week_start_of(start)
    boss_map, floors, missing_icons = {}, [], []
    for x in sorted(floors_raw, key=lambda i: i["level"]):
        b = by_npc.get(x["dwBossID"]) or {}
        name = b.get("szName") or f"未知首领{x['dwBossID']}"
        eff = effects.get(x.get("nEffectID") or 0) or {}
        ename = eff.get("szName") or ""
        desc = eff.get("szDescription") or eff.get("szDesc") or ""
        m = re.search(r"(\d+)个修罗之印", desc)
        reward = int(m.group(1)) if m else 0
        if name not in boss_map:
            url = icon_url(b)
            icon_rel = f"icons/{safe_name(name)}.png"
            boss_map[name] = {
                "npc": b.get("dwNpcID"),
                "icon": icon_rel,
                "skills": b.get("szSkill") or [],
                "variant": name in VARIANT_BOSSES,
                "icon_url": url,
            }
            if not url:
                missing_icons.append(name)
        lvl = int(x["level"])
        floors.append({
            "level": lvl,
            "boss": name,
            "effect": ename if x.get("nEffectID") else "",
            "tag": EFFECT_TAG.get(ename, "") if x.get("nEffectID") else "",
            "reward": reward,
            "desc": desc if x.get("nEffectID") else "",
            "elite": lvl % 10 == 0,
            "variant": name in VARIANT_BOSSES,
        })

    # 下载头像（已存在则跳过）
    for name, b in boss_map.items():
        url = b.pop("icon_url", "")
        if not url:
            continue
        dst = os.path.join(DATA, b["icon"].replace("/", os.sep))
        if not os.path.exists(dst):
            try:
                data = get_bytes(url)
                with open(dst, "wb") as f:
                    f.write(data)
            except Exception as e:
                print("  icon fail", name, e)
                missing_icons.append(name)

    weekly = {
        "week_start": week_start.strftime("%Y-%m-%d"),
        "week_end": (week_start + timedelta(days=6)).strftime("%Y-%m-%d"),
        "updated_at": mp.get("updated_at") or "",
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "JX3BOX 魔盒 · 百战地图",
        "source_url": "https://www.jx3box.com/fb/baizhan",
        "bosses": boss_map,
        "floors": floors,
    }
    with open(os.path.join(DATA, "weekly.json"), "w", encoding="utf-8") as f:
        json.dump(weekly, f, ensure_ascii=False, indent=1)
    print(f"weekly.json: {len(floors)} 层 / {len(boss_map)} 个 BOSS, 缺头像 {missing_icons}")


if __name__ == "__main__":
    main()
