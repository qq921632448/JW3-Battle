from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .recommender import Skill


@dataclass
class Profile:
    name: str = "自用"
    skills: dict = field(default_factory=dict)   # 技能名 -> 重数
    carry: list = field(default_factory=list)    # 当前携带的三个技能
    jing: int | None = None
    nai: int | None = None
    tier: int = 9                                # 常打阶层（仅作兜底，选了层数后以层数为准）


def _load_yaml(path):
    p = Path(path)
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(path) -> dict:
    return _load_yaml(path)


def load_profile(cfg: dict) -> Profile:
    p = cfg.get("profile") or {}
    return Profile(
        name=p.get("name", "自用"),
        skills={k: int(v or 0) for k, v in (p.get("skills") or {}).items()},
        carry=list(p.get("carry") or []),
        jing=p.get("jing"),
        nai=p.get("nai"),
        tier=int(p.get("tier", 9) or 9),
    )


def load_skills(path) -> dict:
    data = _load_yaml(path)
    out = {}
    for s in data.get("skills", []):
        sk = Skill(
            name=s["name"],
            color=s.get("color", "无"),
            cd=int(s.get("cd", 30)),
            break_level=int(s.get("break_level", 2)),
            role=s.get("role", "伤害"),
            cost=s.get("cost", ""),
            control=bool(s.get("control", False)),
            aliases=list(s.get("aliases", [])),
            tags=list(s.get("tags", [])),
            note=s.get("note", ""),
            verify=bool(s.get("verify", True)),
        )
        out[sk.name] = sk
    return out


def load_bosses(path) -> list:
    data = _load_yaml(path)
    bosses = []
    for b in data.get("bosses", []):
        breaks = []
        for x in b.get("breaks", []):
            item = {
                "name": x.get("name", ""),
                "color": x.get("color", "白"),
                "level": int(x.get("level", 1)),
                "zhenyuan": bool(x.get("zhenyuan", False)),
                "note": x.get("note", ""),
            }
            if x.get("t") is not None:
                item["t"] = float(x["t"])
            if x.get("window") is not None:
                item["window"] = float(x["window"])
            breaks.append(item)
        bosses.append({
            "name": b["name"],
            "aliases": list(b.get("aliases", [])),
            "breaks": breaks,
            "recommend": list(b.get("recommend", [])),
            "tips": list(b.get("tips", [])),
            "partial": bool(b.get("partial", False)),
        })
    return bosses
