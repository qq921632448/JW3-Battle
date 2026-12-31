# -*- coding: utf-8 -*-
"""常用技能收藏（默认预置一批主流技能，可自行收藏/取消）。存 data/favorites.yaml。"""
from __future__ import annotations

from pathlib import Path

import yaml

DEFAULT_FAVORITES = [
    "黑煞落贪狼", "飞云回转刀", "一闪天诛", "引燃", "阴阳术退散", "冲炎枪",
    "帝骖龙翔", "斗转金移", "花钱消灾", "疯狂疾走", "七荒黑牙", "特制金创药",
    "皓莲望月", "厄毒爆发", "初景白雨", "散阵枪", "五行术雷震", "五行术土遁",
    "霞月长针", "土灵道符", "一闪无痕", "乾坤一掷", "冥府滑行", "剑心通明", "巨猿劈山",
]


class Favorites:
    def __init__(self, root):
        self.path = Path(root) / "data" / "favorites.yaml"
        self.items: list[str] = []
        if self.path.exists():
            try:
                data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
                lst = data.get("favorites")
                if isinstance(lst, list):
                    self.items = [str(x) for x in lst if x]
                    return
            except Exception as e:
                print("[favorites] 读取失败:", e)
        self.items = list(DEFAULT_FAVORITES)
        self.save()

    def has(self, name: str) -> bool:
        return name in self.items

    def toggle(self, name: str) -> bool:
        if name in self.items:
            self.items = [x for x in self.items if x != name]
            on = False
        else:
            self.items.append(name)
            on = True
        self.save()
        return on

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                "# 常用（收藏）技能：界面里点「☆ 收藏 / ★ 已收藏」即可改；默认预置了一批主流技能\n"
                + yaml.safe_dump({"favorites": self.items}, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            return True
        except Exception as e:
            print("[favorites] 保存失败:", e)
            return False
