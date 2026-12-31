"""多打法库：按玩家/队伍技能重数评估每种打法的适配度，给出推荐打法。

设计目标：
  - 一个 BOSS 有多种打法（普遍/高重速刷/低配保底…），没有唯一最优解；
  - 默认推荐「普遍打法」，但如果当前技能重数更适合别的打法（或普遍打法门槛不够），
    自动推荐最适合的那套，同时保留所有打法供切换查看。
"""
from __future__ import annotations

from pathlib import Path

import yaml

VERDICT_RANK = {"fit": 4, "ok": 3, "near": 2, "partial": 1, "poor": 0}
VERDICT_TEXT = {
    "fit": "适合",
    "ok": "基本可用",
    "near": "差一点",
    "partial": "勉强可用",
    "poor": "不适合",
}
VERDICT_COLOR = {
    "fit": "#7ee787",
    "ok": "#9be28a",
    "near": "#ffd166",
    "partial": "#ff9f6b",
    "poor": "#ff7b72",
}


def _load_yaml(path):
    p = Path(path)
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_routes(path) -> dict:
    """读取 data/routes.yaml -> {boss名: {"sources": [...], "routes": [...]}}。"""
    return normalize_routes(_load_yaml(path))


def normalize_routes(data: dict) -> dict:
    """把 {bosses: {...}} 结构的原始配置规整成内部结构（含默认值与校验）。"""
    out = {}
    for boss_name, cfg in ((data or {}).get("bosses") or {}).items():
        cfg = cfg or {}
        routes = []
        for r in (cfg.get("routes") or []):
            need = r.get("need") or {}
            routes.append({
                "id": r.get("id") or f"route{len(routes) + 1}",
                "name": r.get("name", "打法"),
                "tag": r.get("tag", ""),
                "default": bool(r.get("default", False)),
                "summary": r.get("summary", ""),
                "excerpt": str(r.get("excerpt") or ""),
                "excerpt_title": str(r.get("excerpt_title") or ""),
                "excerpt_url": str(r.get("excerpt_url") or ""),
                "need": {
                    "min_chong": int(need.get("min_chong", 0) or 0),
                    "skills": {str(k): int(v or 0) for k, v in (need.get("skills") or {}).items()},
                    "colors": {str(k): int(v or 0) for k, v in (need.get("colors") or {}).items()},
                    "high": dict(need.get("high") or {}),
                },
                "team": r.get("team", ""),
                "recommend": list(r.get("recommend") or []),
                "steps": list(r.get("steps") or []),
                "mechanics": r.get("mechanics"),
                "extra_mechanics": list(r.get("extra_mechanics") or []),
                "source": dict(r.get("source") or {}),
                "verify": bool(r.get("verify", False)),
                "auto": bool(r.get("auto", False)),
            })
        if routes and not any(x["default"] for x in routes):
            routes[0]["default"] = True
        out[boss_name] = {
            "sources": [dict(s) for s in (cfg.get("sources") or [])],
            "routes": routes,
        }
    return out


# ---------------------------------------------------------------------------
# 适配度评估
# ---------------------------------------------------------------------------

def _owned(profile_skills: dict, skills_catalog: dict) -> dict:
    out = {}
    for n, c in (profile_skills or {}).items():
        c = int(c or 0)
        if c > 0 and n in skills_catalog:
            out[n] = c
    return out


def _team_owned(members, skills_catalog: dict) -> dict:
    """队伍合并技能：每个技能取全队最高重数（按「拥有」算，开怪前可换携带）。"""
    out = {}
    for m in members or []:
        eff = getattr(m, "skills", None) or {}
        for n, c in (eff or {}).items():
            c = int(c or 0)
            if c > 0 and n in skills_catalog:
                out[n] = max(out.get(n, 0), c)
    return out


def evaluate_fit(route: dict, owned: dict, skills_catalog: dict, fallback_chong: int = 8) -> dict:
    """评估一套打法对某组技能（个人或队伍合并）的适配度。

    返回 {verdict, verdict_text, score, items, missing, met, hard_ok}。
    """
    need = route.get("need") or {}
    items = []

    for n, m in (need.get("skills") or {}).items():
        m = int(m or 0)
        have = int(owned.get(n, 0) or 0)
        ok = have >= m
        items.append({
            "kind": "skill", "label": n, "need": m, "have": have, "ok": ok,
            "ratio": 1.0 if ok else (have / m if m else 0.0),
            "text": f"{n} {have}重" if have else f"缺少 {n}",
        })

    for color, m in (need.get("colors") or {}).items():
        m = int(m or 0)
        cands = [(c, n) for n, c in owned.items()
                 if n in skills_catalog and getattr(skills_catalog[n], "color", "") == color]
        if cands:
            have, best_n = max(cands)
        else:
            have, best_n = 0, None
        ok = have >= m
        items.append({
            "kind": "color", "label": f"{color}系技能", "color": color, "need": m,
            "have": have, "best": best_n, "ok": ok,
            "ratio": 1.0 if ok else (have / m if m else 0.0),
            "text": (f"{color}系最高 {have}重" + (f"（{best_n}）" if best_n else "")) if have else f"没有{color}系技能",
        })

    high = need.get("high") or {}
    if high:
        hc = int(high.get("chong", 9) or 9)
        cnt = int(high.get("count", 1) or 1)
        have_n = sum(1 for c in owned.values() if c >= hc)
        ok = have_n >= cnt
        items.append({
            "kind": "high", "label": f"≥{hc}重技能", "need": cnt, "have": have_n, "ok": ok,
            "ratio": min(1.0, have_n / max(1, cnt)),
            "text": f"≥{hc}重技能 {have_n}/{cnt} 个",
        })

    mc = int(need.get("min_chong") or 0)
    if mc and not high:
        cnt_need = 3
        have_n = sum(1 for c in owned.values() if c >= mc)
        ok = have_n >= cnt_need
        items.append({
            "kind": "min_chong", "label": f"≥{mc}重技能", "need": cnt_need, "have": have_n, "ok": ok,
            "ratio": min(1.0, have_n / cnt_need),
            "text": f"≥{mc}重技能 {have_n}/{cnt_need} 个",
        })

    weights = {"skill": 3.0, "color": 3.0, "high": 2.0, "min_chong": 1.0}
    tot_w = sum(weights.get(it["kind"], 1.0) for it in items) or 1.0
    score = sum(weights.get(it["kind"], 1.0) * it["ratio"] for it in items) / tot_w

    hard = [it for it in items if it["kind"] in ("skill", "color", "high")]
    hard_ok = all(it["ok"] for it in hard) if hard else True
    all_ok = all(it["ok"] for it in items)

    if hard_ok and all_ok:
        verdict = "fit"
    elif hard_ok:
        verdict = "ok"
    elif score >= 0.85:
        verdict = "near"
    elif score >= 0.5:
        verdict = "partial"
    else:
        verdict = "poor"

    missing = []
    for it in items:
        if it["ok"]:
            continue
        if it["kind"] == "skill":
            missing.append(f"缺少 {it['label']}（需{it['need']}重）" if it["have"] <= 0
                           else f"{it['label']}只有{it['have']}重（需{it['need']}重）")
        elif it["kind"] == "color":
            missing.append(f"{it['label']}最高{it['have']}重（需{it['need']}重）" if it["have"] > 0
                           else f"没有{it['color']}系技能（需{it['need']}重）")
        elif it["kind"] == "high":
            missing.append(f"{it['label']}不足：需要 {it['need']} 个，现有 {it['have']} 个")
        elif it["kind"] == "min_chong":
            missing.append(f"{it['label']}数量不足：现有 {it['have']} 个（建议至少 {it['need']} 个）")

    met = []
    for it in items:
        if not it["ok"]:
            continue
        if it["kind"] in ("skill", "color"):
            met.append(f"{it['label']} {it['have']}重 ✓")
        elif it["kind"] == "high":
            met.append(f"{it['label']} {it['have']} 个 ✓")
        elif it["kind"] == "min_chong":
            met.append(f"{it['label']} {it['have']} 个 ✓")

    return {
        "verdict": verdict,
        "verdict_text": VERDICT_TEXT[verdict],
        "score": round(score, 3),
        "items": items,
        "missing": missing,
        "met": met,
        "hard_ok": hard_ok,
    }


def need_text(route: dict) -> str:
    """把 need 转成一行可读文字，例如：≥8重 · 帝骖龙翔8、黑煞落贪狼8 · 黄系≥8 · ≥9重技能4个。"""
    need = route.get("need") or {}
    parts = []
    if need.get("min_chong"):
        parts.append(f"基础≥{need['min_chong']}重")
    sk = need.get("skills") or {}
    if sk:
        parts.append("、".join(f"{k}{v}" for k, v in sk.items()))
    cols = need.get("colors") or {}
    if cols:
        parts.append("、".join(f"{c}系≥{v}" for c, v in cols.items()))
    high = need.get("high") or {}
    if high:
        parts.append(f"≥{high.get('chong', 9)}重技能×{high.get('count', 1)}")
    return " · ".join(parts) if parts else "无硬性门槛"


def team_coverage(route: dict, members, skills_catalog: dict) -> dict:
    """把一套打法的每条门槛落到具体成员：谁满足了哪条门槛、谁没承担。

    返回 {items, by_member, missing, all_ok, involved, members}。
    用于界面「变色提示」：全队满足→绿色；有缺口→橙色/红色并写明缺什么。
    """
    need = route.get("need") or {}
    members = list(members or [])
    names = [getattr(m, "name", "?") for m in members]

    def _skills_of(mem):
        return getattr(mem, "skills", None) or {}

    items = []
    for n, m in (need.get("skills") or {}).items():
        m = int(m or 0)
        best = None
        for mem in members:
            have = int(_skills_of(mem).get(n, 0) or 0)
            if have >= m and (best is None or have > best[1]):
                best = (getattr(mem, "name", "?"), have)
        items.append({
            "kind": "skill", "label": n, "need": m,
            "owner": best[0] if best else None, "have": best[1] if best else 0,
            "ok": bool(best), "text": f"{n}≥{m}重",
        })
    for color, m in (need.get("colors") or {}).items():
        m = int(m or 0)
        best = None
        for mem in members:
            for n, c in _skills_of(mem).items():
                c = int(c or 0)
                s = skills_catalog.get(n)
                if s and getattr(s, "color", "") == color and c >= m:
                    if best is None or c > best[1]:
                        best = (getattr(mem, "name", "?"), c, n)
        items.append({
            "kind": "color", "label": f"{color}系", "need": m, "color": color,
            "owner": best[0] if best else None, "have": best[1] if best else 0,
            "skill": best[2] if best else None, "ok": bool(best),
            "text": f"{color}系≥{m}重",
        })
    high = need.get("high") or {}
    if high:
        hc = int(high.get("chong", 9) or 9)
        cnt = int(high.get("count", 1) or 1)
        owners = []
        for mem in members:
            n_ok = sum(1 for c in _skills_of(mem).values() if int(c or 0) >= hc)
            if n_ok:
                owners.append((getattr(mem, "name", "?"), n_ok))
        total = sum(x[1] for x in owners)
        items.append({
            "kind": "high", "label": f"≥{hc}重", "need": cnt, "have": total,
            "owner": owners[0][0] if owners else None,
            "owners": [x[0] for x in owners], "ok": total >= cnt,
            "text": f"≥{hc}重技能×{cnt}",
        })
    mc = int(need.get("min_chong") or 0)
    if mc and not high:
        owners = []
        for mem in members:
            n_ok = sum(1 for c in _skills_of(mem).values() if int(c or 0) >= mc)
            if n_ok:
                owners.append((getattr(mem, "name", "?"), n_ok))
        total = sum(x[1] for x in owners)
        items.append({
            "kind": "min_chong", "label": f"≥{mc}重", "need": 3, "have": total,
            "owner": owners[0][0] if owners else None,
            "owners": [x[0] for x in owners], "ok": total >= 3,
            "text": f"基础≥{mc}重×3",
        })

    by_member = {n: [] for n in names}
    for it in items:
        if it["kind"] in ("high", "min_chong"):
            for nm in it.get("owners", []):
                if nm in by_member:
                    by_member[nm].append(it["text"])
        elif it["owner"]:
            by_member.setdefault(it["owner"], []).append(it["text"])

    missing = [it["text"] for it in items if not it["ok"]]
    involved = [n for n in names if by_member.get(n)]
    return {
        "items": items,
        "by_member": by_member,
        "missing": missing,
        "all_ok": not missing,
        "involved": involved,
        "members": names,
    }


def recommend_route(routes_info: dict, profile_skills: dict, skills_catalog: dict,
                    members=None, fallback_chong: int = 8) -> dict:
    """评估一个 BOSS 的所有打法，返回推荐结果。

    - default_id：普遍打法（数据里标 default 的）
    - recommended_id：按当前玩家技能最适合的打法（普遍打法能用就优先普遍打法）
    - routes：每套打法附带 fit_self（个人）与 fit_team（队伍合并）评估
    """
    info = routes_info or {}
    routes = info.get("routes") or []
    self_owned = _owned(profile_skills, skills_catalog)
    team_owned = _team_owned(members, skills_catalog) if members else dict(self_owned)

    evaluated = []
    for r in routes:
        fit_self = evaluate_fit(r, self_owned, skills_catalog, fallback_chong)
        fit_team = evaluate_fit(r, team_owned, skills_catalog, fallback_chong)
        item = dict(r)
        item["fit_self"] = fit_self
        item["fit_team"] = fit_team
        item["coverage"] = team_coverage(r, members, skills_catalog)
        item["need_text"] = need_text(r)
        item["is_default"] = bool(r.get("default"))
        item["is_recommended"] = False
        evaluated.append(item)

    default = next((r for r in evaluated if r["is_default"]), evaluated[0] if evaluated else None)
    default_id = default["id"] if default else None

    if not evaluated:
        return {"sources": info.get("sources") or [], "routes": [], "default_id": None,
                "recommended_id": None, "note": "该 BOSS 暂无打法数据"}

    def key(r):
        fs, ft = r["fit_self"], r["fit_team"]
        return (
            VERDICT_RANK[fs["verdict"]],
            fs["score"],
            VERDICT_RANK[ft["verdict"]],
            ft["score"],
            1 if r["is_default"] else 0,
        )

    best = max(evaluated, key=key)
    # 普遍打法如果个人能用（fit/ok），优先普遍打法
    if default and default["fit_self"]["verdict"] in ("fit", "ok"):
        best = default
    best["is_recommended"] = True

    note = ""
    if default and best["id"] != default["id"]:
        miss = "、".join(default["fit_self"]["missing"][:2])
        note = (f"普遍打法「{default['name']}」当前技能不够（{miss}），"
                f"已按你的技能改推「{best['name']}」")
    elif best["fit_self"]["verdict"] in ("partial", "near", "poor"):
        miss = "、".join(best["fit_self"]["missing"][:2])
        note = f"当前推荐打法还差：{miss}；可继续用，也可切到更匹配的打法"
        if best["fit_self"]["verdict"] == "poor":
            note = "当前技能重数对这套 BOSS 的任何打法都偏低，建议降阶层或先补核心技能"

    return {
        "sources": info.get("sources") or [],
        "routes": evaluated,
        "default_id": default_id,
        "recommended_id": best["id"],
        "note": note,
    }


def find_route(rec: dict, route_id: str | None):
    """按 id 取打法；找不到时返回推荐打法 / 第一个。"""
    routes = (rec or {}).get("routes") or []
    if not routes:
        return None
    if route_id:
        for r in routes:
            if r["id"] == route_id:
                return r
    rid = (rec or {}).get("recommended_id")
    for r in routes:
        if r["id"] == rid:
            return r
    return routes[0]
