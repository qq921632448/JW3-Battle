# -*- coding: utf-8 -*-
"""技能截图 OCR 识别：把百战技能面板截图解析成 {技能名: 重数}。

只读识别：用 RapidOCR 读取图片文字（本地离线），按行匹配技能名与右侧/下方的「N重」。
适用于：游戏开着时截一张百战技能面板（或技改界面）的真实截图 → 导入重数。
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_RANK_RE = re.compile(r"([0-9]{1,2}|[一二三四五六七八九十])\s*重")
_NUM_RE = re.compile(r"^([0-9]{1,2}|[一二三四五六七八九十])\s*重?$")


def _to_int(s: str):
    s = (s or "").strip()
    if s.isdigit():
        return int(s)
    return _CN.get(s[:1], 0)


def _norm(s: str) -> str:
    return re.sub(r"[\s·•\-—_'\"“”（）()【】\[\]：:，,。\.、]", "", str(s or ""))


def ocr_boxes_from_image(pil_image) -> list[list]:
    """返回 RapidOCR 原始结果 [[box, text, score], ...]。"""
    try:
        import numpy as np
        from rapidocr_onnxruntime import RapidOCR
    except Exception as e:
        raise RuntimeError(f"OCR 依赖缺失（需要 rapidocr_onnxruntime + numpy）：{e}")
    arr = np.array(pil_image.convert("RGB"))[:, :, ::-1]  # RGB -> BGR
    ocr = RapidOCR()
    res, _ = ocr(arr)
    return res or []


def ocr_boxes_from_file(path) -> list[list]:
    from PIL import Image
    return ocr_boxes_from_image(Image.open(str(path)))


def parse_skill_boxes(raw, skill_names) -> dict:
    """按坐标把 OCR 结果解析成 {技能名: 重数}。

    - 技能名：与 167 个技能名做去标点匹配 / 相似度匹配（OCR 可能错一两个字）；
    - 重数：同一文字框里的「N重」、或同一行右侧最近的数字框、或正下方的数字框。
    """
    names = [n for n in (skill_names or []) if len(n) >= 2]
    norm_names = {n: _norm(n) for n in names}
    boxes = []
    for it in raw or []:
        try:
            box, text = it[0], str(it[1] or "").strip()
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
        except Exception:
            continue
        if not text:
            continue
        boxes.append({"t": text, "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
                      "cy": (min(ys) + max(ys)) / 2, "h": max(1.0, max(ys) - min(ys))})
    if not boxes:
        return {}

    def match_name(text: str):
        nt = _norm(text)
        if len(nt) < 2:
            return None, 0.0
        # 去掉纯数字/重数
        cand = re.sub(r"\d+重?$", "", nt)
        if not cand:
            return None, 0.0
        best, score = None, 0.0
        for n, nn in norm_names.items():
            if cand == nn:
                return n, 1.0
            if len(nn) >= 3 and (nn in cand or cand in nn):
                s = 0.92
                if s > score:
                    best, score = n, s
            elif len(nn) >= 2 and len(cand) <= 8:
                r = difflib.SequenceMatcher(None, cand, nn).ratio()
                if r > score:
                    best, score = n, r
        return (best, score) if score >= 0.72 else (None, score)

    name_hits = []      # (box, name, score)
    for b in boxes:
        n, sc = match_name(b["t"])
        if n:
            name_hits.append((b, n, sc))
    # 一个文字框里可能挤了「技能名 9重」，先拆
    out: dict[str, int] = {}
    for b, n, sc in name_hits:
        rank = None
        m = _RANK_RE.search(b["t"])
        if m:
            rank = _to_int(m.group(1))
        if not rank:
            # 同一行右侧数字框
            row = [x for x in boxes if x is not b and abs(x["cy"] - b["cy"]) <= max(b["h"], x["h"]) * 0.6
                   and x["x0"] >= b["x1"] - 4]
            row.sort(key=lambda x: x["x0"])
            for x in row:
                mm = _NUM_RE.match(x["t"].strip())
                if mm:
                    v = _to_int(mm.group(1))
                    if 1 <= v <= 13 and x["x0"] - b["x1"] <= max(260, b["h"] * 14):
                        rank = v
                        break
        if not rank:
            # 正下方数字框（卡片式排版：图标+名字 上面，重数 下面）
            below = [x for x in boxes if x is not b and 0 <= x["y0"] - b["y1"] <= b["h"] * 2.2
                     and abs((x["x0"] + x["x1"]) / 2 - (b["x0"] + b["x1"]) / 2) <= max(b["h"] * 3.2, 70)]
            below.sort(key=lambda x: x["y0"])
            for x in below:
                mm = _NUM_RE.match(x["t"].strip())
                if mm:
                    v = _to_int(mm.group(1))
                    if 1 <= v <= 13:
                        rank = v
                        break
        if rank and 1 <= int(rank) <= 13:
            prev = out.get(n)
            if prev is None or sc > prev[1]:
                out[n] = (int(rank), sc)
    return {k: v[0] for k, v in out.items()}
