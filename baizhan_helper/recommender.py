from __future__ import annotations

from dataclasses import dataclass, field

# 破绽颜色（白破任意颜色可打；绿/紫/黑可由融合色打出）
COLORS = ["黄", "蓝", "红", "紫", "绿", "白", "黑"]
COLOR_ALIAS = {"金": "黄", "水": "蓝", "木": "绿", "火": "红", "土": "紫"}
COLOR_HEX = {
    "红": "#d9534f", "黄": "#d4a72c", "蓝": "#3f7fd4", "紫": "#9b59b6",
    "绿": "#3fa66b", "白": "#e6e6e6", "黑": "#4a4a4a",
}

# 融合破绽：目标色 -> 需要的技能颜色组合
FUSION = {
    "绿": [("黄", "蓝")],
    "紫": [("红", "蓝")],
    "黑": [("紫", "黄"), ("绿", "红"), ("红", "蓝", "黄")],
}


@dataclass
class Skill:
    name: str
    color: str
    cd: int
    break_level: int
    role: str
    cost: str = ""
    control: bool = False
    aliases: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    note: str = ""
    verify: bool = True


def _match_color(skill_color: str, break_color: str) -> bool:
    if break_color == "白":
        return True
    return skill_color == break_color


def _score(s: Skill, chong: int, break_color: str, level: int, zhenyuan: bool):
    if s.color == "无" or not _match_color(s.color, break_color):
        return None
    score = 100.0 if s.color == break_color else 82.0
    reasons = []
    if break_color == "白":
        reasons.append("白破：任意颜色可打，优先高重/长CD")
    else:
        reasons.append(f"{s.color}系命中{s.color}破")
    if s.break_level >= level:
        score += 18 + (6 if s.break_level == level else 0)
        reasons.append(f"破绽等级够（{s.break_level}级≥{level}级）")
    else:
        score *= 0.28
        reasons.append(f"等级不足（{s.break_level}级<{level}级）：破绽伤害保底、精耐打击无加成")
    score += chong * 3.0
    if zhenyuan and s.control:
        score += 30
        reasons.append("带控制，可触发真元连闪")
    elif s.control:
        score += 4
    return score, reasons


def _fusions(color: str, profile, skills, level: int, zhenyuan: bool):
    combos = []
    for combo in FUSION.get(color, []):
        chosen = []
        ok = True
        for c in combo:
            best = None
            for n, ch in (profile.skills or {}).items():
                ch = int(ch or 0)
                if ch <= 0 or n not in skills:
                    continue
                s = skills[n]
                if s.color != c:
                    continue
                key = (1 if s.break_level >= level else 0, ch)
                if best is None or key > best[0]:
                    best = (key, n, s, ch)
            if not best:
                ok = False
                break
            chosen.append((best[1], best[3], best[2]))
        if ok:
            has_ctrl = any(s.control for _, _, s in chosen)
            score = sum(ch for _, ch, _ in chosen) * 3 + 55 + (20 if zhenyuan and has_ctrl else 0)
            text = " + ".join(f"{n}({ch}重·{s.color})" for n, ch, s in chosen)
            text += f" → 融合{color}{level}破"
            if zhenyuan and has_ctrl:
                text += "（含控制，可进真元）"
            combos.append({"score": score, "text": text})
    combos.sort(key=lambda x: -x["score"])
    return combos


def _alt_suggestion(primary, color: str, level: int, profile, skills):
    if not primary:
        return None
    top = primary[0]
    if top["chong"] >= 8:
        return None
    cands = []
    for n, c in (profile.skills or {}).items():
        c = int(c or 0)
        if c > top["chong"] and n in skills and n != top["name"] and skills[n].color == color:
            cands.append((c, n, skills[n]))
    if not cands:
        return None
    cands.sort(key=lambda x: -x[0])
    c, n, s = cands[0]
    if s.break_level >= level:
        return f"{top['name']}仅{top['chong']}重，同色{n}有{c}重且等级够，优先用{n}"
    return (f"{top['name']}仅{top['chong']}重；同色{n}有{c}重但只有{s.break_level}级破，"
            f"等级不足，只适合空放打精/耐")


def recommend(break_info: dict, profile, skills, boss=None, cooldowns=None) -> dict:
    """根据当前破绽 + 自身技能重数 + 冷却，给出推荐释放顺序/替代/融合。"""
    color = break_info.get("color", "白")
    level = int(break_info.get("level", 1))
    zhenyuan = bool(break_info.get("zhenyuan"))

    primary = []
    offcolor = []
    for name, chong in (profile.skills or {}).items():
        chong = int(chong or 0)
        if chong <= 0 or name not in skills:
            continue
        s = skills[name]
        if s.color == "无":
            continue
        r = _score(s, chong, color, level, zhenyuan)
        if r is not None:
            score, reasons = r
            base_score = score
            cd_left = cooldowns.remaining(name) if cooldowns is not None else 0.0
            if cd_left > 0:
                score *= 0.12
                reasons.append(f"CD中（{int(cd_left) + 1}s）")
            primary.append({
                "name": name, "chong": chong, "color": s.color, "cd": s.cd,
                "break_level": s.break_level, "role": s.role, "control": s.control,
                "score": round(score, 1), "base_score": round(base_score, 1), "reasons": reasons,
                "level_ok": s.break_level >= level, "cd_left": int(cd_left + 0.5),
            })
        elif "打精" in s.role or "打耐" in s.role:
            offcolor.append((chong, name, s))

    primary.sort(key=lambda x: -x["score"])
    offcolor.sort(key=lambda x: -x[0])

    combos = _fusions(color, profile, skills, level, zhenyuan)

    warnings = []
    if primary:
        top = primary[0]
        level_ok_any = [x for x in primary if x["level_ok"]]
        if not level_ok_any:
            warnings.append("同色技能等级都不够：优先用融合破绽，或换等级更高的技能")
        if top.get("cd_left", 0) > 0:
            warnings.append(f"首选{top['name']}还在CD（{top['cd_left']}s），看下面备选")
        elif not top["level_ok"]:
            cd_ok = [x for x in level_ok_any if x.get("cd_left", 0) > 0]
            if cd_ok:
                b = max(cd_ok, key=lambda x: x["base_score"])
                warnings.append(f"等级够的{b['name']}还在CD（{b['cd_left']}s），暂时只能保底")
        if top["chong"] < 8 and level == 3:
            warnings.append(f"{top['name']}只有{top['chong']}重，3级破绽建议8重以上；看下方替代/融合")
        alt = _alt_suggestion(primary, color, level, profile, skills)
        if alt:
            warnings.append(alt)
    else:
        warnings.append("你还没有能打这个颜色的技能：考虑融合破绽，或用高重技能空放打精/耐")

    return {
        "break": {"color": color, "level": level, "zhenyuan": zhenyuan, "name": break_info.get("name", "")},
        "primary": primary[:4],
        "combos": combos[:2],
        "offcolor": [f"{n}({c}重)" for c, n, _ in offcolor[:3]],
        "warnings": warnings,
    }


def required_chong(tier: int, rules: dict | None = None) -> int:
    """按阶层给出建议最低重数（社区经验：9/10 阶建议 8 重以上）。"""
    if rules:
        for k, v in rules.items():
            if str(k) == str(tier):
                try:
                    return int(v)
                except Exception:
                    pass
        if "default" in rules:
            try:
                return int(rules["default"])
            except Exception:
                pass
    return 8 if tier >= 9 else 7 if tier >= 7 else 6


def suggest_loadout(boss: dict, profile, skills, tier: int = 9, rules: dict | None = None,
                    recommend=None) -> list:
    """按 BOSS（或当前打法）推荐携带 + 自身重数，给出缺/低重技能的替代建议。"""
    rows = []
    need = required_chong(tier, rules)
    want_list = recommend if recommend is not None else (boss or {}).get("recommend", [])
    for want in want_list:
        s = skills.get(want)
        if not s:
            continue
        have = int((profile.skills or {}).get(want, 0) or 0)
        alt = None
        if have < need:
            best = None
            for n, ch in (profile.skills or {}).items():
                ch = int(ch or 0)
                if n == want or ch <= have or n not in skills:
                    continue
                os_ = skills[n]
                if os_.color == s.color and set(os_.role.split("/")) & set(s.role.split("/")):
                    if best is None or ch > best[1]:
                        best = (n, ch)
            alt = best
        rows.append({
            "want": want, "have": have, "need": need, "low": 0 < have < need,
            "alt": alt[0] if alt else None,
            "alt_chong": alt[1] if alt else 0,
        })
    return rows
