# -*- coding: utf-8 -*-
"""从机制/技能库生成「各阶新增技能与机制」数据 data/tier_deltas.yaml。

阶数 = (层数-1)//10+1；8~13 阶对应 71~130 层。
只有某阶相对更低阶确实出现新技能或新机制时，才在界面提供该阶的选择项。
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TIERS = list(range(8, 14))
# 「41层及以上」「51层以上」「71层开始」「81层时」等；排除「30层及以下」
PAT = re.compile(r"(\d{1,3})\s*层\s*(?:及以上|以上|开始|时|起)")


def tier_of_floor(floor: int) -> int:
    return max(1, min(13, (int(floor) - 1) // 10 + 1))


def main():
    mech = yaml.safe_load((ROOT / "data" / "mechanics.yaml").read_text(encoding="utf-8")) or {}
    skills = yaml.safe_load((ROOT / "data" / "skills.yaml").read_text(encoding="utf-8")) or {}

    by_tier: dict[int, list[dict]] = defaultdict(list)
    # 1) 技能库中显式标注 min_tier / tier 的技能
    for s in skills.get("skills") or []:
        t = s.get("min_tier") or s.get("tier")
        if t is None:
            continue
        try:
            t = int(t)
        except (TypeError, ValueError):
            continue
        if t in TIERS:
            by_tier[t].append({"kind": "技能", "name": str(s.get("name") or ""),
                               "boss": "", "floor": None, "note": str(s.get("note") or "")})

    # 2) 机制文本中按层数阈值新增的机制条目
    for boss, items in (mech.get("bosses") or {}).items():
        for m in items or []:
            text = " ".join(str(m.get(k) or "") for k in ("text", "extra"))
            floors = [int(x) for x in PAT.findall(text)]
            floors = [f for f in floors if f >= 71]
            if not floors:
                continue
            floor = max(floors)
            t = tier_of_floor(floor)
            if t not in TIERS:
                continue
            by_tier[t].append({
                "kind": "机制",
                "name": str(m.get("name") or ""),
                "boss": str(boss),
                "floor": floor,
                "note": (str(m.get("dodge") or "") or str(m.get("text") or ""))[:80],
            })

    clean = {"tiers": {str(t): by_tier.get(t, []) for t in TIERS}}
    (ROOT / "data" / "tier_deltas.yaml").write_text(
        "# 由 tools/build_tier_deltas.py 自动生成：8~13 阶（71~130 层）新增技能/机制\n"
        "# 无差异的阶数不列条目，界面据此隐藏无意义的阶数切换\n"
        + yaml.safe_dump(clean, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    for t in TIERS:
        print(f"{t}阶: {len(by_tier.get(t, []))} 条新增")
        for e in by_tier.get(t, []):
            print("   ", e["kind"], e["boss"], e["name"], e["floor"])


if __name__ == "__main__":
    main()
