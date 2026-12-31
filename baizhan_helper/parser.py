from __future__ import annotations

import re

# DBM 颜色八卦映射：金→黄、水→蓝、木→绿、火→红、土→紫
COLOR_MAP = {"金": "黄", "水": "蓝", "木": "绿", "火": "红", "土": "紫"}
COLOR_CHARS = "黄红蓝紫绿白黑"
BREAK_RE = re.compile(r"([黄红蓝紫绿白黑金水木火土])\s*([123])")
RAGE_RE = re.compile(r"怒\s*([123])")


def parse_dbm_text(text: str, bosses=None) -> dict:
    """把 OCR 出来的一行 DBM 文本解析成 {break, boss, raw}。

    例："震雷 黄2" / "狂气 红2 怒3" / "金2 破浪"
    """
    raw = text or ""
    t = re.sub(r"\s+", "", raw)

    brk = None
    m = BREAK_RE.search(t)
    if m:
        color = COLOR_MAP.get(m.group(1), m.group(1))
        level = int(m.group(2))
        prefix = t[:m.start()]
        name = prefix[-8:] if prefix else ""
        rage = None
        rm = RAGE_RE.search(t)
        if rm:
            rage = int(rm.group(1))
        brk = {
            "color": color,
            "level": level,
            "name": name,
            "zhenyuan": "真元" in t,
            "rage": rage,
            "raw": raw,
        }

    boss = None
    for b in (bosses or []):
        for a in [b["name"], *b.get("aliases", [])]:
            if a and a in t:
                boss = b["name"]
                break
        if boss:
            break

    return {"break": brk, "boss": boss, "raw": raw}
