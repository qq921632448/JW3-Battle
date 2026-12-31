from __future__ import annotations

import time

from PySide6.QtCore import QThread, Signal

from .parser import parse_dbm_text
from .team import parse_team_boxes, parse_team_text


def _grab_ocr(ocr, sct, cv2, np, region, scale: float = 1.0):
    """截取屏幕区域并 OCR，返回 (RapidOCR 原始结果, 拼接文本)。"""
    shot = sct.grab(region)
    arr = np.array(shot)
    bgr = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
    if scale != 1.0:
        bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    res, _ = ocr(bgr)
    text = " ".join(r[1] for r in (res or []))
    return res or [], text


def _parse_team(res, text, skills, member_names=None):
    """优先按文字框坐标解析（表格排版更准），失败再退回纯文本解析。"""
    lines = parse_team_boxes(res, skills, member_names)
    if not lines:
        lines = parse_team_text("\n".join(r[1] for r in (res or [])), skills, member_names)
    return lines


def capture_team_once(region, skills, member_names=None):
    """同步截取一次枫影「百战信息」面板并 OCR。返回 (lines, error)。"""
    try:
        import cv2
        import mss
        import numpy as np
        from rapidocr_onnxruntime import RapidOCR
    except Exception as e:
        return [], f"OCR依赖缺失: {e}"
    x, y, w, h = [int(v) for v in region]
    try:
        ocr = RapidOCR()
        with mss.mss() as sct:
            res, text = _grab_ocr(ocr, sct, cv2, np, {"left": x, "top": y, "width": w, "height": h}, scale=2.0)
        lines = _parse_team(res, text, skills, member_names)
        return lines, (None if lines else "没识别出队伍信息：确认面板已打开、区域标定正确")
    except Exception as e:
        return [], str(e)


class DetectWorker(QThread):
    """屏幕区域采集 + OCR：解析 DBM 破绽文本；可选解析队友百战面板。"""

    detected = Signal(dict)

    def __init__(self, region, interval_ms: int, bosses, team_region=None, skills=None,
                 member_names=None, parent=None):
        super().__init__(parent)
        self.region = [int(v) for v in region]
        self.team_region = [int(v) for v in team_region] if team_region else None
        self.interval = max(200, int(interval_ms)) / 1000.0
        self.bosses = bosses
        self.skills = skills or {}
        self.member_names = list(member_names or [])
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            import cv2
            import mss
            import numpy as np
            from rapidocr_onnxruntime import RapidOCR
        except Exception as e:  # 依赖缺失时给出明确错误
            self.detected.emit({"error": f"OCR依赖缺失: {e}", "break": None, "boss": None, "raw": ""})
            return

        ocr = RapidOCR()
        x, y, w, h = self.region
        region = {"left": x, "top": y, "width": w, "height": h}
        team_region = None
        if self.team_region:
            tx, ty, tw, th = self.team_region
            team_region = {"left": tx, "top": ty, "width": tw, "height": th}

        with mss.mss() as sct:
            while not self._stop:
                try:
                    _res, text = _grab_ocr(ocr, sct, cv2, np, region)
                    parsed = parse_dbm_text(text, self.bosses)

                    if team_region is not None:
                        try:
                            tres, ttext = _grab_ocr(ocr, sct, cv2, np, team_region, scale=2.0)
                            parsed["team"] = _parse_team(tres, ttext, self.skills, self.member_names)
                        except Exception:
                            pass

                    self.detected.emit(parsed)
                except Exception as e:
                    self.detected.emit({"error": str(e), "break": None, "boss": None, "raw": ""})
                time.sleep(self.interval)
