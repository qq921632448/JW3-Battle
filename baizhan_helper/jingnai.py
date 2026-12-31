# -*- coding: utf-8 -*-
"""精耐（精神/耐力上限）估算 + 通本需求 + 提升建议。

公式参考社区工具 cyan77/baizhan-skill（部分数值为推算/待校准）：
  精神上限 = 10000
           + Σ_首领 ( 首领基础精神 × 该首领全部技能最低重数对应的倍率 )
           + 招式收集奖励（3/10/20 项累计 + 可收集满首领奖励）
  耐力上限同理（首领基础耐力）。
  某首领只要有一个技能没学（重数 0），该首领不提供基础加成。

  通本需求（升至 11 重）：0-8 重 → 9 重需 1 本；9 → 10 重需 2 本；10 → 11 重需 5 本。
  目标：110 层 = 36,000；120 层 = 49,500；130 层 = 72,000（精神、耐力分别达标）。
"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
META_PATH = ROOT / "data" / "boss_meta.yaml"

DEFAULT_MULT = {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0, 5: 5.0, 6: 7.0, 7: 10.0, 8: 15.0,
                9: 22.5, 10: 33.75, 11: 56.25, 12: 80.0, 13: 125.0}
TARGETS = [("110层", 36000), ("120层", 49500), ("130层", 72000)]
BOOK_TABLE = {0: 1, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 1, 9: 2, 10: 5}  # 升到下一档(9/10/11)所需
MAX_RANK = 13

_META_CACHE: dict | None = None


def load_meta(path=None) -> dict:
    global _META_CACHE
    if path is None and _META_CACHE is not None:
        return _META_CACHE
    p = Path(path) if path else META_PATH
    data = {}
    if p.exists():
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except Exception as e:
            print("[jingnai] 读取 boss_meta.yaml 失败:", e)
    if path is None:
        _META_CACHE = data
    return data


def reload_meta():
    _META_CACHE = None
    return load_meta()


def _mult(meta: dict, rank: int) -> float:
    m = ((meta.get("rules") or {}).get("rank_multipliers")) or DEFAULT_MULT
    m = {int(k): float(v) for k, v in m.items()}
    return float(m.get(int(rank), DEFAULT_MULT.get(int(rank), 0.0)))


def boss_min_rank(boss_meta: dict, skills: dict) -> int:
    lv = [int((skills or {}).get(s["name"], 0) or 0) for s in (boss_meta.get("skills") or [])]
    lv = [x for x in lv if x > 0]
    if not lv:
        return 0
    sk = boss_meta.get("skills") or []
    if len(lv) < len(sk):
        return 0
    return max(0, min(lv))


def boss_stat(meta: dict, name: str, gender: str = "女性") -> tuple[float, float]:
    b = (meta.get("bosses") or {}).get(name) or {}
    sp, st = float(b.get("spirit") or 0), float(b.get("stamina") or 0)
    if gender == "男性" and name in ("钱宗龙", "杜姬欣/钱宗龙"):
        return 24.0, 56.0
    return sp, st


def collection_bonus(meta: dict, skills: dict) -> dict:
    """3/10/20 项同重收集奖励（按重数分档，累计一次）。"""
    rules = meta.get("rules") or {}
    three = {int(k): float(v) for k, v in (rules.get("three_skill_bonuses") or {}).items()}
    ten = {int(k): float(v) for k, v in (rules.get("ten_skill_bonuses") or {}).items()}
    twenty = {int(k): float(v) for k, v in (rules.get("twenty_skill_bonuses") or {}).items()}
    # 统计每个重数的技能数（只统计 boss_meta 中列出的技能，与官方精耐计算一致）
    valid = set()
    for b in (meta.get("bosses") or {}).values():
        for s in b.get("skills") or []:
            valid.add(s["name"])
    lv = {k: int(v or 0) for k, v in (skills or {}).items() if k in valid and int(v or 0) > 0}
    r3 = r10 = r20 = 0.0
    detail = []
    for rank in range(1, MAX_RANK + 1):
        cnt = sum(1 for v in lv.values() if v == rank)
        if cnt >= 3 and three.get(rank):
            r3 += three[rank]
            detail.append(f"{rank}重×{cnt}：+{three[rank]:.0f}")
        if cnt >= 10 and ten.get(rank):
            r10 += ten[rank]
            detail.append(f"{rank}重≥10个：+{ten[rank]:.0f}")
        if cnt >= 20 and twenty.get(rank):
            r20 += twenty[rank]
            detail.append(f"{rank}重≥20个：+{twenty[rank]:.0f}")
    return {"three": r3, "ten": r10, "twenty": r20, "total": r3 + r10 + r20, "detail": detail}


def compute(skills: dict, meta: dict | None = None, gender: str = "女性") -> dict:
    meta = meta if meta is not None else load_meta()
    base = float(((meta.get("rules") or {}).get("base_stat")) or 10000)
    spirit = base
    stamina = base
    bosses = []
    for name, b in (meta.get("bosses") or {}).items():
        if not b.get("skills"):
            continue
        r = boss_min_rank(b, skills)
        sp, st = boss_stat(meta, name, gender)
        gs, gt = sp * _mult(meta, r), st * _mult(meta, r)
        spirit += gs
        stamina += gt
        bosses.append({
            "name": name, "category": b.get("category") or "普通",
            "rank": r, "spirit": gs, "stamina": gt,
            "base_spirit": sp, "base_stamina": st,
            "skills": b.get("skills") or [],
            "have": sum(1 for s in (b.get("skills") or []) if int((skills or {}).get(s["name"], 0) or 0) > 0),
            "total": len(b.get("skills") or []),
        })
    col = collection_bonus(meta, skills)
    spirit += col["total"]
    stamina += col["total"]
    learned = sum(1 for v in (skills or {}).values() if int(v or 0) > 0)
    book = book_need(skills, meta)
    return {
        "spirit": round(spirit, 1), "stamina": round(stamina, 1),
        "base": base, "bosses": bosses, "collection": col,
        "book": book, "learned": learned,
        "targets": target_status(spirit, stamina),
    }


def target_status(spirit: float, stamina: float) -> list[dict]:
    out = []
    for label, need in TARGETS:
        out.append({
            "label": label, "need": need,
            "ok": spirit >= need and stamina >= need,
            "spirit_gap": max(0.0, need - spirit),
            "stamina_gap": max(0.0, need - stamina),
        })
    return out


def book_need(skills: dict, meta: dict | None = None) -> int:
    """升到 11 重还需要多少本百战招式要诀通本·详解（按当前重数，0~10 重计入）。"""
    total = 0
    valid = set()
    for b in ((meta or load_meta()).get("bosses") or {}).values():
        for s in b.get("skills") or []:
            valid.add(s["name"])
    for name, v in (skills or {}).items():
        if valid and name not in valid:
            continue
        v = int(v or 0)
        if 0 <= v <= 10:
            total += BOOK_TABLE.get(v, 0)
    return total


def suggestions(skills: dict, meta: dict | None = None, limit: int = 8) -> list[dict]:
    """精耐提升建议：把某个首领的全部技能的最低重数提到 r+1 重，预计增加的 精神/耐力。"""
    meta = meta if meta is not None else load_meta()
    out = []
    for name, b in (meta.get("bosses") or {}).items():
        sk = b.get("skills") or []
        if not sk:
            continue
        lvs = [int((skills or {}).get(s["name"], 0) or 0) for s in sk]
        cur = min(lvs) if all(x > 0 for x in lvs) else 0
        if cur >= MAX_RANK:
            continue
        nxt = cur + 1
        sp, st = boss_stat(meta, name)
        g_sp = sp * (_mult(meta, nxt) - _mult(meta, cur))
        g_st = st * (_mult(meta, nxt) - _mult(meta, cur))
        if g_sp <= 0 and g_st <= 0:
            continue
        need = [{"name": s["name"], "cur": int((skills or {}).get(s["name"], 0) or 0),
                 "to": nxt} for s in sk if int((skills or {}).get(s["name"], 0) or 0) < nxt]
        out.append({
            "boss": name, "category": b.get("category") or "普通",
            "cur": cur, "to": nxt, "gain_spirit": g_sp, "gain_stamina": g_st,
            "need": need, "need_n": len(need),
        })
    out.sort(key=lambda x: (-(x["gain_spirit"] + x["gain_stamina"]), x["need_n"]))
    return out[:limit]


def tradable_set(meta: dict | None = None) -> set:
    meta = meta if meta is not None else load_meta()
    out = set()
    for b in (meta.get("bosses") or {}).values():
        for sk in b.get("skills") or []:
            if sk.get("tradable"):
                out.add(sk["name"])
    return out


def all_meta_skills(meta: dict | None = None) -> list[str]:
    meta = meta if meta is not None else load_meta()
    seen, out = set(), []
    for b in (meta.get("bosses") or {}).values():
        for sk in b.get("skills") or []:
            n = sk["name"]
            if n not in seen:
                seen.add(n)
                out.append(n)
    return out


def _plan_levels(skills: dict, meta: dict) -> dict:
    lv = {}
    for n in all_meta_skills(meta):
        lv[n] = max(0, min(MAX_RANK, int((skills or {}).get(n, 0) or 0)))
    return lv


def _frontier(lv: dict, meta: dict, weekly: set, trad: set):
    """每个首领当前的下一步升重动作（把最低重数的那批技能 +1）。"""
    acts = []
    for name, b in (meta.get("bosses") or {}).items():
        sk = [s["name"] for s in (b.get("skills") or []) if s["name"] in lv]
        if not sk:
            continue
        cur = min(lv[n] for n in sk)
        if cur >= MAX_RANK:
            continue
        need = [n for n in sk if lv[n] == cur]
        if not need:
            continue
        sp, st = boss_stat(meta, name)
        g_sp = sp * (_mult(meta, cur + 1) - _mult(meta, cur))
        g_st = st * (_mult(meta, cur + 1) - _mult(meta, cur))
        if g_sp <= 0 and g_st <= 0:
            continue
        tradable_need = [n for n in need if n in trad]
        acts.append({
            "boss": name, "category": b.get("category") or "普通",
            "cur": cur, "to": cur + 1, "need": need,
            "tradable": tradable_need, "weekly": name in weekly,
            "gain_spirit": g_sp, "gain_stamina": g_st,
            "kind": "紫书" if tradable_need else ("本周首领" if name in weekly else "其他"),
        })
    return acts


def plan_target(skills: dict, target_spirit: float, target_stamina: float,
                meta: dict | None = None, weekly: set | None = None,
                mode: str = "priority", max_steps: int = 18) -> dict:
    """估算达标方案：贪心挑「性价比最高」的首领升重，直到精神/耐力都达标（非穷举最优）。

    mode="priority"：可交易紫书优先，其次本周上班首领；
    mode="min_upgrade"：优先「升重数少」的动作（少升重备选）。
    """
    meta = meta if meta is not None else load_meta()
    weekly = set(weekly or [])
    trad = tradable_set(meta)
    lv = _plan_levels(skills, meta)
    res = compute(lv, meta)
    spirit, stamina = res["spirit"], res["stamina"]
    base_sp, base_st = spirit, stamina
    actions = []
    for _ in range(max_steps):
        if spirit >= target_spirit and stamina >= target_stamina:
            break
        acts = _frontier(lv, meta, weekly, trad)
        if not acts:
            break
        need_sp = max(0.0, target_spirit - spirit)
        need_st = max(0.0, target_stamina - stamina)
        tot_need = need_sp + need_st
        for a in acts:
            useful = min(a["gain_spirit"], need_sp) + min(a["gain_stamina"], need_st)
            base = (useful if tot_need > 0 else a["gain_spirit"] + a["gain_stamina"]) or (a["gain_spirit"] + a["gain_stamina"])
            n = max(1, len(a["need"]))
            if mode == "priority":
                w = 1.0
                if a["tradable"]:
                    w *= 1.35
                if a["weekly"]:
                    w *= 1.15
                a["score"] = base / n * w
            else:
                a["score"] = base / (n ** 1.35)
        best = max(acts, key=lambda x: (x["score"], x["gain_spirit"] + x["gain_stamina"]))
        for n in best["need"]:
            lv[n] = best["to"]
        spirit += best["gain_spirit"]
        stamina += best["gain_stamina"]
        actions.append(best)
    ok = spirit >= target_spirit and stamina >= target_stamina
    return {
        "mode": mode, "ok": ok, "actions": actions,
        "start_spirit": base_sp, "start_stamina": base_st,
        "result_spirit": round(spirit, 1), "result_stamina": round(stamina, 1),
        "target_spirit": target_spirit, "target_stamina": target_stamina,
        "raise_n": sum(len(a["need"]) for a in actions),
        "steps": len(actions),
        "gain_spirit": round(spirit - base_sp, 1),
        "gain_stamina": round(stamina - base_st, 1),
    }


if __name__ == "__main__":
    import json
    import yaml as _y
    accs = _y.safe_load((ROOT / "data" / "accounts.yaml").read_text(encoding="utf-8"))
    sk = (accs.get("accounts") or [{}])[0].get("skills") or {}
    res = compute(sk)
    print(json.dumps({k: v for k, v in res.items() if k != "bosses"}, ensure_ascii=False, indent=1))
    for b in [b for b in res["bosses"] if b["rank"] > 0]:
        print(" 收集:", b["name"], "最低", b["rank"], "重 → +精", b["spirit"], " +耐", b["stamina"])
    for s in suggestions(sk, limit=5):
        print(" 建议:", s["boss"], f'{s["cur"]}→{s["to"]}', "缺", s["need_n"], "个技能, +精", round(s["gain_spirit"]), "+耐", round(s["gain_stamina"]))
