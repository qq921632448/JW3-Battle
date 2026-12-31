# -*- coding: utf-8 -*-
"""生成精英/异象 BOSS 的分阶技能变化数据 data/boss_tier_deltas.yaml。

只依据本地已整理的公开攻略文本中明确写出的「N阶 / N阶以上 / N-M阶 / 后续改动」，
不臆造阶数差异；普通 BOSS 不生成条目（界面据此隐藏阶数）。
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TIERS = list(range(8, 14))

MARK_ABOVE = re.compile(r"([0-9]{1,2})\s*阶\s*(?:以上|起|后|开始)")
MARK_RANGE = re.compile(r"([0-9]{1,2})\s*[-~—至]\s*([0-9]{1,2})\s*阶")
MARK_SINGLE = re.compile(r"(?:^|[^0-9])([0-9]{1,2})\s*阶")
MARK_PATCH = re.compile(r"51\+|后续改动")


def _clip(t: int) -> int:
    return max(8, min(13, t))


def _extract_tiers(text: str) -> tuple[int, str] | None:
    """取文本中最早明确写出的阶数标记；'以上' 表示从该阶起一直适用。"""
    cands = []
    for m in MARK_ABOVE.finditer(text):
        cands.append((m.start(), _clip(int(m.group(1))), "above"))
    for m in MARK_RANGE.finditer(text):
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        if b >= 8 and a <= 13:
            cands.append((m.start(), _clip(a), "range:%d" % _clip(b)))
    for m in MARK_SINGLE.finditer(text):
        t = int(m.group(1))
        # 8~13 阶才提供阶数选择；低阶的「6阶…」单独说明不提作 8 阶变化
        if 8 <= t <= 13 and not MARK_ABOVE.match(text[m.start():m.end() + 2]):
            cands.append((m.start(), t, "exact"))
    mp = MARK_PATCH.search(text)
    if mp:
        cands.append((mp.start(), 8, "patch"))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    _pos, tier, kind = cands[0]
    return (tier, kind)


def _snippet(text: str, pos: int, span: int = 42) -> str:
    s = max(0, pos - span)
    e = min(len(text), pos + span)
    return re.sub(r"\s+", " ", text[s:e]).strip()


def build() -> dict:
    meta = yaml.safe_load((ROOT / "data" / "boss_meta.yaml").read_text(encoding="utf-8")) or {}
    mech = yaml.safe_load((ROOT / "data" / "mechanics.yaml").read_text(encoding="utf-8")) or {}
    bosses_meta = meta.get("bosses") or {}
    bosses_mech = mech.get("bosses") or {}

    season = parse_season_guides(set(bosses_meta.keys()))
    out: dict = {}
    for name, m in bosses_meta.items():
        cat = str(m.get("category") or "普通")
        if cat not in ("精英", "异象"):
            continue
        entries = []
        items = bosses_mech.get(name) or []
        for it in items:
            skill = str(it.get("name") or "").strip()
            if not skill:
                continue
            blob = " ".join(str(it.get(k) or "") for k in ("text", "extra", "dodge"))
            mark = _extract_tiers(blob)
            if not mark:
                continue
            min_tier, kind = mark
            # 找到关键词在正文中的位置，截取上下文片段
            hit = (MARK_ABOVE.search(blob) or MARK_RANGE.search(blob)
                   or MARK_SINGLE.search(blob) or MARK_PATCH.search(blob))
            snippet = _snippet(blob, hit.start()) if hit else blob[:90]
            entries.append({
                "name": skill,
                "min_tier": min_tier,
                "kind": kind,
                "detail": snippet,
                "source": "攻略机制",
            })

        # boss_meta tips 中形如「9阶：」的段落，记录为该阶打法/技能变化
        tips = m.get("tips") or []
        for i, tip in enumerate(tips):
            s = str(tip or "").strip()
            mm = re.match(r"^([0-9]{1,2})\s*阶\s*[：:]\s*(.*)$", s)
            if mm:
                t = _clip(int(mm.group(1)))
                body = mm.group(2).strip()
                if not body and i + 1 < len(tips):
                    body = str(tips[i + 1] or "").strip()
                if body:
                    entries.append({
                        "name": f"{t}阶打法变化",
                        "min_tier": t,
                        "kind": "exact",
                        "detail": body[:160],
                        "source": "攻略要点",
                    })

        # 合并新赛季逐阶攻略中明确写出的 11~13 阶差异
        for e in season.get(name) or []:
            if not any(x["min_tier"] == e["min_tier"] and x["detail"][:30] == e["detail"][:30] for x in entries):
                entries.append(e)

        if entries:
            # 按起始阶整理为 8~13 阶列表
            by_tier = {}
            for t in TIERS:
                by_tier[str(t)] = [
                    e for e in entries
                    if (e["min_tier"] <= t and e["kind"] != "exact")
                    or (e["kind"] == "exact" and e["min_tier"] == t)
                    or (e["kind"].startswith("range:") and t <= int(e["kind"].split(":")[1]))
                ]
            out[name] = {"category": cat, "tiers": by_tier}
    return {"bosses": out}


SEASON_GUIDES = [
    "tools/jx3box_112436.md",   # 旧boss 11~13阶 + 新boss 8~13阶 区别
    "tools/jx3box_112452.md",   # 高阶逐阶打法
    "tools/jx3box_112317.md",   # 2026.12.28 130层版本
    "tools/jx3box_49421.md",    # 新赛季 12/13阶说明
]
_TIER_HEAD = re.compile(r"^\s*(?:#+[\s*-]*)?(1[0-3]|8|9)\s*阶\b|^\s*(?:#+[\s*-]*)?(1[0-3]|8|9)\s*阶[:：]")


def parse_season_guides(names: set[str]) -> dict:
    """从新赛季（50级/130层）逐阶攻略提取 11~13 阶明确写出的机制/打法差异。"""
    out: dict[str, list[dict]] = {}
    for rel in SEASON_GUIDES:
        p = ROOT / rel
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        cur = ""
        cur_tier = None
        for i, raw in enumerate(lines):
            t = raw.strip().lstrip("#*- ").strip()
            # 识别 BOSS 标题（独占一行且完全等于 BOSS 名）
            if t in names and len(t) <= 8:
                cur = t
                cur_tier = None
                continue
            if not cur:
                continue
            m = _TIER_HEAD.match(raw.strip())
            if m:
                tier = int(m.group(1) or m.group(2))
                if tier >= 11:
                    cur_tier = tier
                    body = re.sub(r"^\s*(?:#+[\s*-]*)?\d+\s*阶\s*[:：]?\s*", "", raw).strip()
                    if not body and i + 1 < len(lines):
                        body = lines[i + 1].strip()
                    if body:
                        out.setdefault(cur, []).append({
                            "name": f"{tier}阶差异",
                            "min_tier": tier,
                            "kind": "exact",
                            "detail": body[:160],
                            "source": "新赛季逐阶攻略",
                        })
                else:
                    cur_tier = None
            elif cur_tier and raw.strip() and not raw.strip().startswith(("#", "---")):
                # 同一阶内的下一条描述（最多补一条，避免整段刷屏）
                s = raw.strip()
                if len(s) >= 8 and not any(x.get("detail") == s[:160] for x in out.get(cur, [])):
                    out.setdefault(cur, []).append({
                        "name": f"{cur_tier}阶差异",
                        "min_tier": cur_tier,
                        "kind": "exact",
                        "detail": s[:160],
                        "source": "新赛季逐阶攻略",
                    })
                    cur_tier = None  # 每个阶标题只取一段，保证精炼
    return out


def main():
    data = build()
    dst = ROOT / "data" / "boss_tier_deltas.yaml"
    dst.write_text(
        "# 由 tools/build_boss_tiers.py 从本地公开攻略文本自动生成；仅含精英/异象 BOSS 明确写出的阶数变化\n"
        + yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    total = sum(len(v["tiers"]["8"]) for v in data["bosses"].values())
    print(f"生成 {dst.relative_to(ROOT)}：{len(data['bosses'])} 个精英/异象 BOSS，8阶基准 {total} 条变化")


if __name__ == "__main__":
    main()
