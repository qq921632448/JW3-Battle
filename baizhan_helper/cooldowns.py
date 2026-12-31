from __future__ import annotations

import time


class Cooldowns:
    """技能冷却计时：确认释放后开始倒计时，推荐时自动降权/标记。"""

    def __init__(self):
        self._end: dict[str, float] = {}

    def start(self, skill: str, seconds: float, now: float | None = None):
        now = time.time() if now is None else now
        self._end[skill] = max(self._end.get(skill, 0.0), now + float(seconds))

    def remaining(self, skill: str, now: float | None = None) -> float:
        now = time.time() if now is None else now
        r = self._end.get(skill, 0.0) - now
        if r <= 0:
            self._end.pop(skill, None)
            return 0.0
        return r

    def active(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        out = {}
        for k in list(self._end):
            r = self._end[k] - now
            if r > 0:
                out[k] = r
            else:
                self._end.pop(k, None)
        return out

    def clear(self):
        self._end.clear()
