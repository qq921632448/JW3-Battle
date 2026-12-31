from __future__ import annotations

import time


class Timeline:
    """BOSS 破绽轴计时：有 t（秒）时按时间自动推进，无 t 时回退到手动索引。"""

    def __init__(self):
        self.running = False
        self.t0 = 0.0
        self.elapsed = 0.0
        self.manual_idx = -1

    def start(self, now: float | None = None):
        self.running = True
        self.t0 = time.time() if now is None else now

    def pause(self):
        if self.running:
            self.elapsed = time.time() - self.t0
        self.running = False

    def reset(self):
        self.running = False
        self.elapsed = 0.0
        self.manual_idx = -1

    def elapsed_now(self) -> float:
        if self.running:
            return time.time() - self.t0
        return self.elapsed

    @staticmethod
    def auto_capable(boss) -> bool:
        brks = (boss or {}).get("breaks") or []
        return bool(brks) and all(b.get("t") is not None for b in brks)

    def state(self, boss):
        """返回 (当前破绽, 下一个破绽, 下一个倒计时秒, 当前索引)。

        - 自动模式：e ∈ [t, t+window] 视为当前破绽；下一个 = 第一个 t > e 的破绽。
        - 手动模式：使用 manual_idx 推进。
        """
        brks = (boss or {}).get("breaks") or []
        if not brks:
            return None, None, None, None

        if self.auto_capable(boss) and (self.running or self.elapsed > 0):
            e = self.elapsed_now()
            cur_i = None
            for i, b in enumerate(brks):
                t = float(b["t"])
                if t <= e <= t + float(b.get("window", 8)):
                    cur_i = i
            nxt_i = None
            for i, b in enumerate(brks):
                if float(b["t"]) > e:
                    nxt_i = i
                    break
            cur = dict(brks[cur_i]) if cur_i is not None else None
            nxt = dict(brks[nxt_i]) if nxt_i is not None else None
            nxt_in = (float(brks[nxt_i]["t"]) - e) if nxt_i is not None else None
            return cur, nxt, nxt_in, cur_i

        idx = self.manual_idx
        cur = dict(brks[idx]) if 0 <= idx < len(brks) else None
        nxt = dict(brks[idx + 1]) if 0 <= idx + 1 < len(brks) else None
        return cur, nxt, None, (idx if 0 <= idx < len(brks) else None)
