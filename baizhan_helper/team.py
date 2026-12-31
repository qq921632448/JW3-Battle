from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import SimpleNamespace

from .recommender import FUSION, recommend, required_chong

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
JING_RE = re.compile(r"精\s*[:：]?\s*(\d[\d,]*)")
NAI_RE = re.compile(r"耐\s*[:：]?\s*(\d[\d,]*)")
CHONG_RE = re.compile(r"([一二三四五六七八九十]|\d+)\s*重")
_USED = ("已释放", "已使用", "已施放", "✓", "√")
_UNUSED = ("未释放", "未使用", "未施放", "✗", "×")
_HEADER_WORDS = ("技能", "百战", "重数", "成员", "名字", "玩家", "精", "耐", "状态", "队伍")


def _to_int(g: str) -> int:
    return int(g) if g.isdigit() else _CN_NUM.get(g, 1)


@dataclass
class Member:
    name: str
    skills: dict = field(default_factory=dict)      # 拥有的百战技能 -> 重数（不一定是携带的）
    carry: dict | list = field(default_factory=dict)  # 实际携带的 3 个技能：{名:重数} 或 [名,...]
    jing: int | None = None
    nai: int | None = None
    source: str = "manual"                          # manual / ocr / clipboard

    def carry_map(self) -> dict:
        """当前携带的技能 -> 重数；未配置携带时返回空 dict。"""
        if isinstance(self.carry, dict):
            out = {}
            for n, c in self.carry.items():
                c = int(c or 0)
                if c <= 0:
                    c = int(self.skills.get(n, 0) or 0)
                if c > 0:
                    out[n] = c
            return out
        if isinstance(self.carry, (list, tuple, set)):
            return {
                n: int(self.skills.get(n, 0) or 0)
                for n in self.carry
                if int(self.skills.get(n, 0) or 0) > 0
            }
        return {}

    def effective_skills(self) -> dict:
        """战斗中实际能用的技能：知道携带就用携带，否则按拥有的全部技能算。"""
        cm = self.carry_map()
        if cm:
            return cm
        return {n: int(c or 0) for n, c in (self.skills or {}).items() if int(c or 0) > 0}


# ---------------------------------------------------------------------------
# 1) 团队破绽分配：每个破绽谁能打、最优人选、是否缺口/只能保底
# ---------------------------------------------------------------------------

def plan_team(boss, members, skills) -> list:
    rows = []
    for i, b in enumerate((boss or {}).get("breaks", [])):
        cands = []
        for m in members:
            r = recommend(b, SimpleNamespace(skills=m.effective_skills()), skills)
            if r["primary"]:
                top = r["primary"][0]
                cands.append({
                    "member": m.name,
                    "skill": top["name"],
                    "chong": top["chong"],
                    "score": top["score"],
                    "level_ok": top["level_ok"],
                    "control": top["control"],
                    "combo": False,
                })
            elif r.get("combos"):
                combo_txt = r["combos"][0]["text"].split(" → ")[0]
                cands.append({
                    "member": m.name,
                    "skill": "融合 " + combo_txt,
                    "chong": 0,
                    "score": 95.0,
                    "level_ok": True,
                    "control": False,
                    "combo": True,
                })
        cands.sort(key=lambda x: -x["score"])
        best = cands[0] if cands else None
        rows.append({
            "index": i,
            "break": b,
            "best": best,
            "cands": cands[:3],
            "gap": not cands,
            "weak": bool(cands) and not cands[0]["level_ok"],
        })
    return rows


# ---------------------------------------------------------------------------
# 2) 开怪前检查：破绽 -> 需要什么技能/多少重 -> 全队谁有 -> 是否达标
# ---------------------------------------------------------------------------

def _team_fusion(color: str, level: int, members, skills):
    """跨成员的融合方案：比如 紫破 = 红 + 蓝，你带红、队友带蓝也算。"""
    out = []
    for combo in FUSION.get(color, []):
        parts = []
        for cc in combo:
            pick = None
            for m in members:
                for n, ch in m.effective_skills().items():
                    s = skills.get(n)
                    ch = int(ch or 0)
                    if not s or s.color != cc or ch <= 0:
                        continue
                    key = (1 if s.break_level >= level else 0, ch)
                    if pick is None or key > pick[0]:
                        pick = (key, m.name, n, ch, cc)
            if not pick:
                parts = []
                break
            parts.append({"member": pick[1], "skill": pick[2], "chong": pick[3], "color": pick[4]})
        if parts:
            text = " + ".join(f'{p["member"]}({p["skill"]}·{p["color"]}{p["chong"]}重)' for p in parts)
            out.append({"parts": parts, "text": text + f" → 融合{color}{level}破"})
    return out[0] if out else None


def team_check(boss, members, skills, tier: int = 9, rules: dict | None = None) -> dict:
    """开怪前检查表：每个破绽需要什么（颜色/等级/最低重数），全队谁有、是否达标。"""
    req = required_chong(tier, rules)
    rows = []
    for i, b in enumerate((boss or {}).get("breaks", [])):
        color, level = b["color"], int(b["level"])
        cands = []
        for m in members:
            cm = m.carry_map()
            for n, c in m.effective_skills().items():
                s = skills.get(n)
                c = int(c or 0)
                if not s or s.color == "无" or c <= 0:
                    continue
                if color != "白" and s.color != color:
                    continue
                level_ok = s.break_level >= level
                chong_ok = c >= req
                score = (100 if level_ok else 35) + (30 if chong_ok else 0) + c + (5 if s.control else 0)
                if cm:
                    score += 6
                cands.append({
                    "member": m.name, "skill": n, "chong": c, "color": s.color,
                    "cd": s.cd, "level_ok": level_ok, "chong_ok": chong_ok,
                    "carry_known": bool(cm), "control": s.control, "score": score,
                })
        cands.sort(key=lambda x: -x["score"])
        ok = [c for c in cands if c["level_ok"] and c["chong_ok"]]
        fusion = _team_fusion(color, level, members, skills)
        if ok:
            status, best = "ok", ok[0]
        elif cands:
            status, best = "weak", cands[0]
        elif fusion:
            status, best = "ok", None
        else:
            status, best = "gap", None
        rows.append({
            "index": i, "break": b, "color": color, "level": level,
            "need_chong": req,
            "need_text": f"{'任意色' if color == '白' else color + '系'} · {level}级破 · ≥{req}重",
            "cands": cands[:4], "best": best, "fusion": fusion,
            "status": status, "gap": status == "gap", "weak": status == "weak",
        })
    return {
        "rows": rows,
        "req_chong": req,
        "gaps": [f'{r["color"]}{r["level"]}' for r in rows if r["status"] == "gap"],
        "weaks": [f'{r["color"]}{r["level"]}' for r in rows if r["status"] == "weak"],
    }


# ---------------------------------------------------------------------------
# 3) 团队携带建议：每人 3 格，覆盖 BOSS 破绽；并给出团队缺口
# ---------------------------------------------------------------------------

def _single_covers(skill, need) -> bool:
    if skill.color == "无":
        return False
    return need["color"] == "白" or skill.color == need["color"]


def _member_covers(member_skills: dict, need: dict, skills: dict) -> bool:
    color = need["color"]
    for n, c in (member_skills or {}).items():
        c = int(c or 0)
        if c <= 0 or n not in skills:
            continue
        s = skills[n]
        if _single_covers(s, {"color": color, "level": need["level"]}):
            return True
    for combo in FUSION.get(color, []):
        if all(
            any(int(c or 0) > 0 and n in skills and skills[n].color == cc for n, c in (member_skills or {}).items())
            for cc in combo
        ):
            return True
    return False


def suggest_team_loadout(boss, members, skills, recommend=None) -> dict:
    breaks = (boss or {}).get("breaks", [])
    need_keys = []
    for b in breaks:
        k = (b["color"], b["level"])
        if k not in need_keys:
            need_keys.append(k)
    rec = set(recommend if recommend is not None else (boss or {}).get("recommend", []))

    plan = []
    for m in members:
        owned = {n: int(c or 0) for n, c in (m.skills or {}).items() if int(c or 0) > 0 and n in skills}

        def score(n):
            s = skills[n]
            ch = owned[n]
            v = ch * 1.0
            for color, level in need_keys:
                if color == "白" or s.color == color:
                    v += 15 if s.break_level >= level else 4
            if n in rec:
                v += 8
            return v

        picks = sorted(owned, key=lambda n: -score(n))[:3]
        plan.append({"member": m.name, "picks": [(n, owned[n]) for n in picks]})

    covered = set()
    for color, level in need_keys:
        need = {"color": color, "level": level}
        if any(_member_covers(m.skills, need, skills) for m in members):
            covered.add((color, level))
    uncovered = [f"{c}{l}" for c, l in need_keys if (c, l) not in covered]
    return {"plan": plan, "uncovered": uncovered}


# ---------------------------------------------------------------------------
# 4) 文本解析：手工输入 / 剪贴板 / 枫影面板 OCR
# ---------------------------------------------------------------------------

def _alias_pairs(skills: dict):
    pairs = []
    for sname, s in skills.items():
        for a in [sname, *s.aliases]:
            if a:
                pairs.append((a, sname))
    pairs.sort(key=lambda x: -len(x[0]))
    return pairs


def parse_skills_text(text: str, skills: dict) -> dict:
    """解析手工输入：'引燃8 黑煞9 天诛:9重' 或 '引燃 8重，黑煞 9重' -> {技能名: 重数}。"""
    pairs = _alias_pairs(skills)
    s = re.sub(r"[，,、;；/|]+", " ", str(text or ""))
    tokens = s.split()
    found = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        hit = None
        for a, n in pairs:
            if tok.startswith(a):
                hit = (a, n)
                break
        if hit:
            a, n = hit
            rest = tok[len(a):].strip(" :：")
            ch = None
            m = re.match(r"^(\d+|[一二三四五六七八九十])\s*重?$", rest)
            if m:
                ch = _to_int(m.group(1))
            elif not rest and i + 1 < len(tokens):
                m2 = re.match(r"^(\d+|[一二三四五六七八九十])\s*重?$", tokens[i + 1])
                if m2:
                    ch = _to_int(m2.group(1))
                    i += 1
            found[n] = ch if ch is not None else 1
        i += 1
    return found


def parse_team_text(text: str, skills: dict, member_names=None) -> list:
    """把枫影/茗伊面板的文本（或剪贴板文本）按行解析成 [{name, jing, nai, skills, usage}]。"""
    alias_pairs = _alias_pairs(skills)
    out = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        jm, nm = JING_RE.search(line), NAI_RE.search(line)

        name = None
        if member_names:
            name = next((mn for mn in member_names if mn and mn in line), None)
        if not name and jm:
            name = line[:jm.start()].strip(" :：|")[-8:]
        if not name:
            cut = len(line)
            for a, _ in alias_pairs:
                idx = line.find(a)
                if 0 <= idx < cut:
                    cut = idx
            head = line[:cut].strip(" :：|,，")
            name = (head.split()[0] if head.split() else "")[:8]
        if not name:
            continue

        found = {}
        for a, sname in alias_pairs:
            idx = line.find(a)
            if idx < 0:
                continue
            seg = line[idx + len(a): idx + len(a) + 6]
            cm = CHONG_RE.search(seg)
            ch = _to_int(cm.group(1)) if cm else 1
            found.setdefault(sname, ch)

        usage = "unknown"
        if any(k in line for k in _USED):
            usage = "used"
        if any(k in line for k in _UNUSED):
            usage = "unused"

        out.append({
            "name": name,
            "jing": int(jm.group(1).replace(",", "")) if jm else None,
            "nai": int(nm.group(1).replace(",", "")) if nm else None,
            "skills": found,
            "usage": usage,
        })
    return out


def _norm_boxes(raw) -> list:
    """把 RapidOCR 结果 [[box4点, text, score], ...] 归一化成带坐标的列表。"""
    out = []
    for it in raw or []:
        try:
            box, text = it[0], it[1]
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
        except Exception:
            continue
        text = str(text or "").strip()
        if not text:
            continue
        out.append({
            "text": text, "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
            "cy": (min(ys) + max(ys)) / 2.0, "h": max(ys) - min(ys),
        })
    return out


def _group_rows(items: list) -> list:
    if not items:
        return []
    hs = sorted(x["h"] for x in items)
    med_h = hs[len(hs) // 2] or 12.0
    rows = []
    for it in sorted(items, key=lambda x: x["cy"]):
        target = None
        best = 1e9
        for row in rows:
            d = abs(it["cy"] - row["cy"])
            if d <= med_h * 0.6 and d < best:
                target, best = row, d
        if target is None:
            rows.append({"cy": it["cy"], "items": [it]})
        else:
            target["items"].append(it)
            target["cy"] = sum(x["cy"] for x in target["items"]) / len(target["items"])
    rows.sort(key=lambda r: r["cy"])
    for r in rows:
        r["items"].sort(key=lambda x: x["x0"])
    return rows


def parse_team_boxes(raw, skills: dict, member_names=None) -> list:
    """按文字框坐标解析枫影「百战信息」面板：先按行分组，再在行内按框取技能与重数。

    能处理「技能名一列、9重一列」的表格排版；也兼容名字独占一行、技能在下一行的情况。
    """
    items = _norm_boxes(raw)
    rows = _group_rows(items)
    pairs = _alias_pairs(skills)
    out = []
    pending_name = None

    for r in rows:
        its = r["items"]
        line = " ".join(x["text"] for x in its)
        if len(line.strip()) < 2:
            continue
        jm, nm = JING_RE.search(line), NAI_RE.search(line)
        base = parse_team_text(line, skills, member_names)

        found = {}
        for idx, it in enumerate(its):
            t = it["text"]
            for a, sname in pairs:
                if a not in t:
                    continue
                ch = None
                tail = t[t.find(a) + len(a):]
                m = CHONG_RE.search(tail)
                if m:
                    ch = _to_int(m.group(1))
                elif idx + 1 < len(its):
                    m2 = re.match(r"^\s*(\d+|[一二三四五六七八九十])\s*重?\s*$", its[idx + 1]["text"])
                    if m2:
                        ch = _to_int(m2.group(1))
                found.setdefault(sname, ch if ch is not None else 1)
                break
        if not found and base:
            found = dict(base[0]["skills"])

        name = None
        if member_names:
            name = next((mn for mn in member_names if mn and mn in line), None)
        if not name and found and pending_name:
            name = pending_name
        if not name and not found:
            for it in its:
                t = it["text"].strip()
                if len(t) > 10 or JING_RE.search(t) or NAI_RE.search(t) or CHONG_RE.search(t):
                    continue
                if any(a in t for a, _ in pairs):
                    continue
                if any(t.startswith(w) for w in _HEADER_WORDS):
                    continue
                if any(k in t for k in _USED + _UNUSED):
                    continue
                name = t[:8]
                break
        if not name and base and (jm or nm):
            name = base[0]["name"]

        usage = "unknown"
        if any(k in line for k in _USED):
            usage = "used"
        if any(k in line for k in _UNUSED):
            usage = "unused"

        if not name and pending_name and (found or jm or nm):
            name = pending_name
        if not name:
            continue
        if name and not found:
            pending_name = name
        if not found and not jm and not nm and not pending_name:
            continue

        # 同名多行（名字一行、技能下一行）合并成一条
        entry = next((x for x in out if x["name"] == name), None)
        if entry is None:
            entry = {"name": name, "jing": None, "nai": None, "skills": {}, "usage": "unknown"}
            out.append(entry)
        if jm:
            entry["jing"] = int(jm.group(1).replace(",", ""))
        if nm:
            entry["nai"] = int(nm.group(1).replace(",", ""))
        for k, v in found.items():
            entry["skills"].setdefault(k, v)
        if usage != "unknown":
            entry["usage"] = usage
    return out
