"""百战每周地图（层数 → BOSS / 特殊效果）。

数据来源：JX3BOX 魔盒 百战地图
  - 本周分布：https://cms.jx3box.com/api/cms/app/monster/map
  - BOSS 目录：https://node.jx3box.com/monster/boss
  - 层效果：  https://node.jx3box.com/monster/effects

策略：
  - 本地缓存 data/weekly.json（tools/fetch_jx3box.py 生成）；
  - 启动时若发现缓存不是「本周」的（每周一 07:00 开服刷新）或缺失，联网拉取一次并覆盖缓存；
  - 联网失败就继续用旧缓存（界面标注数据日期），不影响使用。
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "weekly.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) baizhan-helper/0.6"

API_MAP = "https://cms.jx3box.com/api/cms/app/monster/map"
API_BOSS = "https://node.jx3box.com/monster/boss"
API_EFFECTS = "https://node.jx3box.com/monster/effects"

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
VARIANT_BOSSES = {"程沐华·青年", "韦柔丝·困境", "肖红", "雨卓承·隐居"}


def week_monday(d: date | None = None) -> date:
    d = d or date.today()
    return d - timedelta(days=d.weekday())


def _get_json(url: str, timeout: float = 8.0):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.jx3box.com/fb/baizhan"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _safe(s: str) -> str:
    return "".join("_" if ch in '\\/:*?"<>|' else ch for ch in s)


def fetch_weekly(timeout: float = 8.0) -> dict:
    """联网拉取本周 130 层地图，返回与 weekly.json 同结构的数据。"""
    mp = _get_json(API_MAP, timeout)["data"]
    bosses_raw = [b for b in _get_json(API_BOSS, timeout)["data"] if b.get("dwNpcID")]
    effects = {e["nID"]: e for e in _get_json(API_EFFECTS, timeout)["data"]}

    by_npc = {}
    for b in bosses_raw:
        by_npc.setdefault(b["dwNpcID"], b)

    start = datetime.fromisoformat(mp["start"].replace("Z", "+00:00"))
    ws = start.date() - timedelta(days=start.weekday())

    boss_map, floors = {}, []
    for x in sorted(mp["data"], key=lambda i: i["level"]):
        b = by_npc.get(x["dwBossID"]) or {}
        name = b.get("szName") or f"未知首领{x['dwBossID']}"
        if name not in boss_map:
            boss_map[name] = {
                "npc": b.get("dwNpcID"),
                "icon": f"icons/{_safe(name)}.png",
                "skills": b.get("szSkill") or [],
                "variant": name in VARIANT_BOSSES,
            }
        eff = effects.get(x.get("nEffectID") or 0) or {}
        ename = eff.get("szName") or ""
        desc = eff.get("szDescription") or ""
        rid = "".join(ch for ch in desc if ch.isdigit())
        lvl = int(x["level"])
        floors.append({
            "level": lvl,
            "boss": name,
            "effect": ename if x.get("nEffectID") else "",
            "tag": EFFECT_TAG.get(ename, "") if x.get("nEffectID") else "",
            "reward": int(rid) if rid else 0,
            "desc": desc if x.get("nEffectID") else "",
            "elite": lvl % 10 == 0,
            "variant": name in VARIANT_BOSSES,
        })

    return {
        "week_start": ws.strftime("%Y-%m-%d"),
        "week_end": (ws + timedelta(days=6)).strftime("%Y-%m-%d"),
        "updated_at": mp.get("updated_at") or "",
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "JX3BOX 魔盒 · 百战地图",
        "source_url": "https://www.jx3box.com/fb/baizhan",
        "bosses": boss_map,
        "floors": floors,
    }


def read_cache() -> dict | None:
    if not CACHE.exists():
        return None
    try:
        with open(CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def write_cache(w: dict) -> None:
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(w, f, ensure_ascii=False, indent=1)
    except Exception as e:
        print("[weekly] 写缓存失败:", e)


def is_current(w: dict | None) -> bool:
    """缓存是否属于本周；周一 07:00 之后抓的才算数。"""
    if not w or not w.get("floors"):
        return False
    if w.get("week_start") != week_monday().strftime("%Y-%m-%d"):
        return False
    now = datetime.now()
    if now.weekday() == 0:
        try:
            fetched = datetime.strptime(w.get("fetched_at", ""), "%Y-%m-%d %H:%M:%S")
        except Exception:
            return False
        if fetched.hour < 7:
            return False
    return True


def load_weekly(force: bool = False, timeout: float = 8.0) -> tuple[dict | None, str]:
    """返回 (weekly, msg)。force=True 强制联网；否则本周有缓存就直接用。"""
    cached = read_cache()
    if not force and is_current(cached):
        return cached, ""
    try:
        w = fetch_weekly(timeout)
        write_cache(w)
        return w, ""
    except Exception as e:
        if cached:
            return cached, f"联网获取本周地图失败（{e}），先用缓存（{cached.get('week_start')} 周）"
        return None, f"联网获取本周地图失败，且本地无缓存：{e}"


def floor_info(weekly: dict | None, level: int | None) -> dict | None:
    if not weekly or not level:
        return None
    for f in weekly.get("floors") or []:
        if int(f.get("level", -1)) == int(level):
            return f
    return None


def boss_info(weekly: dict | None, name: str | None) -> dict | None:
    if not weekly or not name:
        return None
    return (weekly.get("bosses") or {}).get(name)


def floors_by_band(weekly: dict | None, lo: int, hi: int) -> list:
    if not weekly:
        return []
    return [f for f in (weekly.get("floors") or []) if lo <= int(f["level"]) <= hi]


def tier_of_floor(level: int | None) -> int | None:
    """层数 → 阶数（1-10层=1阶，…，121-130层=13阶）。"""
    if not level:
        return None
    lv = int(level)
    if lv < 1:
        return None
    return (lv - 1) // 10 + 1


def floor_range_of_tier(tier: int) -> tuple[int, int]:
    t = max(1, int(tier))
    return (t - 1) * 10 + 1, t * 10


def status_text(weekly: dict | None) -> str:
    if not weekly:
        return "本周地图未获取"
    return f"本周 {weekly.get('week_start')} ~ {weekly.get('week_end')} · {weekly.get('source', '')}"
