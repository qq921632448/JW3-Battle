# -*- coding: utf-8 -*-
"""江湖图集本地缓存与多收藏夹存储（只写本地 YAML，不联网上传）。"""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CACHE_PATH = ROOT / "data" / "gallery_cache.json"
FAV_PATH = ROOT / "data" / "gallery_favorites.yaml"


def load_cache() -> list[dict]:
    try:
        import json
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8")) or []
        return [x for x in data if isinstance(x, dict) and x.get("id")]
    except Exception:
        return []


def save_cache(items: list[dict]):
    try:
        import json
        # 最多保留最近 300 条，避免缓存膨胀
        CACHE_PATH.write_text(json.dumps(items[:300], ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print("[gallery] cache save:", e)


def load_favorites() -> dict:
    try:
        data = yaml.safe_load(FAV_PATH.read_text(encoding="utf-8")) or {}
        folders = [str(x) for x in (data.get("folders") or []) if str(x).strip()]
        items = [dict(x) for x in (data.get("items") or []) if isinstance(x, dict) and x.get("id")]
        if not folders:
            folders = ["默认收藏"]
        return {"folders": folders, "items": items}
    except Exception:
        return {"folders": ["默认收藏"], "items": []}


def save_favorites(data: dict):
    try:
        FAV_PATH.write_text(
            "# 江湖图集收藏夹（仅本地保存；原图请前往原作者发布页查看/下载）\n"
            + yaml.safe_dump({
                "folders": list(data.get("folders") or ["默认收藏"]),
                "items": list(data.get("items") or []),
            }, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
    except Exception as e:
        print("[gallery] favorites save:", e)
