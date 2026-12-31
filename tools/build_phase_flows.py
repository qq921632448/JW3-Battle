# -*- coding: utf-8 -*-
"""生成 data/phase_flows.yaml：开局必放 / 随机技能池 / 循环规则 / 技能→破绽 / 转阶段条件。

依据本地 bosses.yaml（破绽颜色等级）、mechanics.yaml（技能与文本）、phases.yaml（阶段条件）
与 tools/jx3box_30159.md（官方机制文本），只提取明确写出的内容，不臆造。
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "phase_flows.yaml"

BREAK_RE = re.compile(r"([白黄红蓝绿黑紫])\s*([1-5])(?:-\d)?|([白黄红蓝绿黑紫])\s*破")
TRANS_RE = re.compile(r"(?:气血|精|耐)[^。；\n]{0,12}(?:低于|打空|打干|降至)[^。；\n]{0,20}"
                      r"|[0-9]{1,3}\s*%[^。；\n]{0,20}(?:阶段|转阶段|进入)"
                      r"|(?:击杀|踩对|踩错|打断|驱散|拾取)[^。；\n]{0,30}(?:阶段|循环|团灭)")
CYCLE_RE = re.compile(r"[^。；\n]{0,30}(?:循环|回到|每\s*[0-9一二两三]\s*(?:个|次|波)|连放\s*[0-9一二两三])[^。；\n]{0,40}")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def build() -> dict:
    bosses = yaml.safe_load((ROOT / "data" / "bosses.yaml").read_text(encoding="utf-8"))["bosses"]
    mechs = yaml.safe_load((ROOT / "data" / "mechanics.yaml").read_text(encoding="utf-8"))["bosses"]
    phases = yaml.safe_load((ROOT / "data" / "phases.yaml").read_text(encoding="utf-8"))["bosses"]
    raw30159 = (ROOT / "tools" / "jx3box_30159.md").read_text(encoding="utf-8", errors="replace")

    out = {}
    all_names = list(dict.fromkeys(
        [x["name"] for x in bosses] + list(mechs.keys()) + list(phases.keys())
    ))
    for name in all_names:
        b = next((x for x in bosses if x["name"] == name), {})
        mlist = mechs.get(name) or []
        plist = (phases.get(name) or {}).get("phases") or []

        # 1) 开局必然技能：优先取第一阶段标注开场的技能，否则取前 2 个机制
        opening = []
        if plist:
            p0 = plist[0]
            if "开场" in str(p0.get("cond") or "") or "开局" in str(p0.get("cond") or ""):
                opening = list(p0.get("skills") or [])[:4]
        if not opening:
            opening = [str(x.get("name")) for x in mlist[:2] if x.get("name")]
        opening = list(dict.fromkeys([x for x in opening if x and "阶段" not in x]))[:4]

        # 2) 技能 → 破绽颜色等级（来自 bosses.yaml breaks 与机制名中的 白3/黄2 标注）
        brk_map = {}
        for x in (b.get("breaks") or []):
            nm = str(x.get("name") or "").strip()
            if nm and x.get("color"):
                tag = f"{x['color']}{x.get('level') or ''}"
                brk_map.setdefault(nm, set()).add(tag)
        breaks = [{"skill": k, "marks": sorted(v)} for k, v in sorted(brk_map.items())]
        for it in mlist:
            mm = BREAK_RE.search(str(it.get("name") or ""))
            if mm:
                mark = (mm.group(1) + mm.group(2)) if mm.group(1) else (mm.group(3) + "破")
                breaks.append({"skill": str(it.get("name")), "marks": [mark]})

        # 3) 随机技能池：机制列表中除开局外的技能
        pool = [str(x.get("name")) for x in mlist
                if x.get("name") and str(x.get("name")) not in opening and "阶段" not in str(x.get("name"))]

        # 4) 循环规则与转阶段条件：从阶段 cond / note 与攻略原文提取
        cond_text = "；".join(_clean(f"{p.get('cond') or ''} {p.get('note') or ''}") for p in plist)
        mech_text = " ".join(_clean(f"{x.get('text') or ''} {x.get('extra') or ''} {x.get('dodge') or ''}") for x in mlist)
        all_text = cond_text + " " + mech_text + " " + raw30159
        cycles = list(dict.fromkeys(_clean(m.group(0)) for m in CYCLE_RE.finditer(cond_text + " " + mech_text)))[:3]
        transitions = []
        for p in plist[1:]:
            transitions.append({
                "to": str(p.get("name") or ""),
                "cond": _clean(p.get("cond") or "")[:160],
            })
        for m in TRANS_RE.finditer(mech_text):
            s = _clean(m.group(0))
            if s and len(s) >= 8 and not any(s[:20] in t["cond"] for t in transitions):
                transitions.append({"to": "机制触发", "cond": s[:140]})
            if len(transitions) >= 6:
                break
        out[name] = {
            "opening": opening,
            "pool": pool[:18],
            "cycle": cycles,
            "breaks": breaks[:16],
            "transitions": transitions,
            "phase_count": len(plist),
        }
    return {"bosses": out}


def main():
    data = build()
    OUT.write_text(
        "# 由 tools/build_phase_flows.py 自动生成：开局→随机池→循环→破绽→转阶段\n"
        + yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"生成 {OUT.relative_to(ROOT)}：{len(data['bosses'])} 个 BOSS")


if __name__ == "__main__":
    main()
