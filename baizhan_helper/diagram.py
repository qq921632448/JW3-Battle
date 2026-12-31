"""俯视机制动图画布：3 个绿点（玩家）+ 红点（BOSS）+ 技能范围 + 躲避路径。"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .mechanics import ARENA_R, build_scene

BG = QColor("#0f1117")
ARENA = QColor("#161a22")
GRID = QColor("#2a3142")
DANGER = QColor(255, 86, 86)
SAFE = QColor(74, 222, 128)
BOSS_C = QColor(239, 68, 68)
PLAYER_C = QColor(34, 197, 94)
TEXT = QColor("#e6e9ef")
MUTED = QColor("#8b95a5")
INFO = QColor(125, 211, 252)
WARN = QColor(251, 191, 36)
PURPLE = QColor(192, 132, 252)


def _a(c: QColor, alpha: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


class MechanicCanvas(QWidget):
    """机制俯视动图：自动循环 站位 → 预警 → 躲避 → 安全，点击重播/暂停。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(340, 220)
        self.setToolTip("点击：重播 / 暂停")
        self.mech = None
        self.names = ["你", "队友A", "队友B"]
        self.t = 0.0
        self.paused = False
        self._last = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self._timer.start(40)

    # ---------- 外部接口 ----------
    def set_mechanic(self, mech):
        self.mech = mech
        self.t = 0.0
        self.paused = False
        self._last = time.monotonic()
        self.update()

    def set_names(self, names):
        names = [str(n) for n in (names or []) if n][:3]
        if names:
            self.names = names
            self.update()

    def _advance(self):
        now = time.monotonic()
        dt = min(0.1, now - self._last)
        self._last = now
        if self.mech is not None and not self.paused and self.isVisible():
            self.t += dt
            self.update()

    def mousePressEvent(self, e):
        if self.mech is not None:
            self.paused = False
            self.t = 0.0
            self._last = time.monotonic()
            self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), BG)
        if not self.mech:
            p.setPen(MUTED)
            p.setFont(QFont("Microsoft YaHei", 10))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "该 BOSS 暂无机制数据\n可在 data/mechanics.yaml 添加")
            return

        scene = build_scene(self.mech, self.t, self.names)
        cx = w / 2.0
        cy = h / 2.0 + 14.0
        scale = min(w, h - 46.0) / (2.0 * (ARENA_R + 1.5))

        def P(pos):
            return QPointF(cx + pos[0] * scale, cy + pos[1] * scale)

        self._draw_arena(p, cx, cy, scale)
        for sh in scene["shapes"]:
            kind = sh["kind"]
            if kind in ("gate", "route"):
                alpha = 1.0
            else:
                alpha = sh.get("alpha", scene["adds_alpha"] if kind == "add" else scene["shape_alpha"])
            if alpha <= 0.01:
                continue
            self._draw_shape(p, sh, P, scale, alpha, scene.get("pulse", 0.5))
        self._draw_marks(p, scene, P, scale)
        self._draw_arrows(p, scene, P)
        if scene.get("boss") is not None:
            self._draw_boss(p, scene, P)
        self._draw_players(p, scene, P)
        self._draw_badges(p, scene, P)
        self._draw_hud(p, scene, w)

    def _draw_arena(self, p, cx, cy, scale):
        p.setBrush(ARENA)
        p.setPen(QPen(GRID, 1.6))
        p.drawEllipse(QPointF(cx, cy), ARENA_R * scale, ARENA_R * scale)
        pen = QPen(QColor(42, 49, 66, 150), 1.0, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for rr in (8.0, 16.0):
            p.drawEllipse(QPointF(cx, cy), rr * scale, rr * scale)

    def _draw_shape(self, p, sh, P, scale, alpha, pulse):
        kind = sh["kind"]
        if kind == "gate":
            c = P(sh["center"])
            ww = float(sh.get("width", 7.0)) * scale
            hh = 3.2 * scale
            p.setPen(QPen(_a(INFO, 0.95), 1.6))
            p.setBrush(QColor("#1d2b44"))
            p.drawRoundedRect(QRectF(c.x() - ww / 2, c.y() - hh / 2, ww, hh), 3, 3)
            p.setFont(QFont("Microsoft YaHei", 7, QFont.Weight.Bold))
            p.setPen(INFO)
            p.drawText(QRectF(c.x() - 30, c.y() + hh / 2 + 1, 60, 13),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "门口")
            return
        if kind == "route":
            c = P((0.0, 0.0))
            r = float(sh["radius"]) * scale
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_a(INFO, 0.45), 1.4, Qt.PenStyle.DashLine))
            p.drawEllipse(c, r, r)
            # 逆时针方向箭头（屏幕坐标 y 向下：角度减小 = 视觉逆时针；切线方向 (sinθ, -cosθ)）
            for deg in (-90.0, 0.0, 90.0, 180.0):
                th = math.radians(deg)
                px, py = c.x() + math.cos(th) * r, c.y() + math.sin(th) * r
                tx, ty = math.sin(th), -math.cos(th)
                nx, ny = math.cos(th), math.sin(th)
                size = 6.5
                poly = QPolygonF([
                    QPointF(px + tx * size, py + ty * size),
                    QPointF(px - tx * size * 0.6 + nx * size * 0.7, py - ty * size * 0.6 + ny * size * 0.7),
                    QPointF(px - tx * size * 0.6 - nx * size * 0.7, py - ty * size * 0.6 - ny * size * 0.7),
                ])
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_a(INFO, 0.85))
                p.drawPolygon(poly)
            return
        if kind == "cart":
            c = P(sh["center"])
            hw = 2.6 * scale
            hh = 1.8 * scale
            p.setPen(QPen(QColor("#ffd166"), 2.0))
            p.setBrush(QColor("#b5651d"))
            p.drawRoundedRect(QRectF(c.x() - hw / 2, c.y() - hh / 2, hw, hh), 3, 3)
            p.setBrush(QColor("#3a2a12"))
            p.drawEllipse(QPointF(c.x() - hw * 0.28, c.y() + hh / 2), 3.2, 3.2)
            p.drawEllipse(QPointF(c.x() + hw * 0.28, c.y() + hh / 2), 3.2, 3.2)
            p.setFont(QFont("Microsoft YaHei", 7, QFont.Weight.Bold))
            p.setPen(QColor("#ffd166"))
            p.drawText(QRectF(c.x() - 30, c.y() - hh / 2 - 15, 60, 13),
                       Qt.AlignmentFlag.AlignCenter, "马车")
            return
        if kind == "beam":
            a = P(sh["p1"])
            b = P(sh["p2"])
            p.setPen(QPen(_a(QColor("#ffd166"), alpha), 3.0))
            p.drawLine(a, b)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_a(QColor("#ffd166"), 0.75 * alpha))
            p.drawEllipse(b, 6.0, 6.0)
            p.drawEllipse(a, 3.5, 3.5)
            return
        if kind == "burst":
            c = P(sh["center"])
            r = max(4.0, float(sh["radius"]) * scale)
            col = {"danger": DANGER, "ok": SAFE, "warn": WARN, "info": INFO}.get(sh.get("color"), DANGER)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_a(col, alpha), 2.4))
            p.drawEllipse(c, r, r)
            return
        if kind == "behind":
            # BOSS 默认面向 +y（屏幕下方主T），背后 = 屏幕上方半圆安全区
            c = P(sh["center"])
            r = sh["radius"] * scale
            path = QPainterPath()
            path.moveTo(c)
            rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
            path.arcTo(rect, 180.0, 180.0)
            path.closeSubpath()
            p.setBrush(_a(SAFE, 0.14 * alpha))
            p.setPen(QPen(_a(SAFE, 0.9 * alpha), 1.8, Qt.PenStyle.DashLine))
            p.drawPath(path)
            # BOSS 面向箭头（指向主T）
            p.setPen(QPen(_a(WARN, 0.9 * alpha), 1.8))
            p.drawLine(c, QPointF(c.x(), c.y() + r * 0.75))
            p.setFont(QFont("Microsoft YaHei", 8, QFont.Weight.Bold))
            p.setPen(_a(SAFE, alpha))
            p.drawText(QRectF(c.x() - 60, c.y() - r - 16, 120, 15),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, "除主T外·背后安全区")
            return
        if kind == "sector":
            c = P(sh["center"])
            r = sh["radius"] * scale
            path = QPainterPath()
            path.moveTo(c)
            rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
            path.arcTo(rect, -(sh["dir"] - sh["angle"] / 2.0), -sh["angle"])
            path.closeSubpath()
            p.setBrush(_a(DANGER, 0.28 * alpha))
            p.setPen(QPen(_a(DANGER, 0.9 * alpha), 2.0))
            p.drawPath(path)
        elif kind == "circle":
            c = P(sh["center"])
            r = sh["radius"] * scale
            ccol = {"warn": WARN, "info": INFO, "ok": SAFE}.get(sh.get("color"), DANGER)
            if sh.get("stack"):
                p.setBrush(_a(INFO, 0.22 * alpha))
                p.setPen(QPen(_a(INFO, 0.9 * alpha), 2.0, Qt.PenStyle.DashLine))
            elif sh.get("dashed"):
                p.setBrush(_a(ccol, 0.18 * alpha))
                p.setPen(QPen(_a(ccol, 0.9 * alpha), 2.0, Qt.PenStyle.DashLine))
            else:
                p.setBrush(_a(ccol, 0.26 * alpha))
                p.setPen(QPen(_a(ccol, 0.9 * alpha), 2.0))
            p.drawEllipse(c, r, r)
        elif kind == "ring":
            c = P(sh["center"])
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.OddEvenFill)
            path.addEllipse(c, sh["outer"] * scale, sh["outer"] * scale)
            path.addEllipse(c, sh["inner"] * scale, sh["inner"] * scale)
            p.setBrush(_a(DANGER, 0.26 * alpha))
            p.setPen(QPen(_a(DANGER, 0.9 * alpha), 2.0))
            p.drawPath(path)
        elif kind == "rect":
            origin = P(sh["origin"])
            p.save()
            p.translate(origin)
            p.rotate(sh["dir"] - 90.0)
            rect = QRectF(-sh["width"] * scale / 2.0, 0.0, sh["width"] * scale, sh["length"] * scale)
            p.setBrush(_a(DANGER, 0.26 * alpha))
            p.setPen(QPen(_a(DANGER, 0.9 * alpha), 2.0))
            p.drawRect(rect)
            p.restore()
        elif kind == "shield":
            c = P(sh["center"])
            r = sh["radius"] * scale
            p.setBrush(_a(WARN, 0.12 * alpha))
            p.setPen(QPen(_a(WARN, 0.95 * alpha), 2.4, Qt.PenStyle.DashLine))
            p.drawEllipse(c, r, r)
        elif kind == "debuff":
            c = P(sh["center"])
            r = sh["radius"] * scale
            p.setBrush(_a(PURPLE, 0.28 * alpha))
            p.setPen(QPen(_a(PURPLE, 0.95 * alpha), 2.0))
            p.drawEllipse(c, r, r)
        elif kind == "heal":
            c = P(sh["center"])
            r = sh["radius"] * scale
            p.setBrush(_a(SAFE, 0.10 * alpha))
            p.setPen(QPen(_a(SAFE, 0.8 * alpha), 2.0, Qt.PenStyle.DashLine))
            p.drawEllipse(c, r, r)
        elif kind == "add":
            c = P(sh["center"])
            label = sh.get("label") or ""
            r = max(7.0, sh["radius"] * scale)
            base = QColor("#c084fc") if "甲士" in label else QColor("#ff9f6b")
            if sh.get("pulse"):
                r = r * (0.96 + 0.08 * pulse)
            p.setBrush(_a(base, 0.82 * alpha))
            p.setPen(QPen(_a(QColor("#ffe4cc"), 0.95 * alpha), 1.6))
            p.drawEllipse(c, r, r)
            if label:
                p.setFont(QFont("Microsoft YaHei", 7, QFont.Weight.Bold))
                p.setPen(_a(QColor("#ffffff"), alpha))
                p.drawText(QRectF(c.x() - 34, c.y() + r + 1, 68, 13),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, label)

    def _draw_marks(self, p, scene, P, scale):
        p.setFont(QFont("Microsoft YaHei", 8))
        for mk in scene["marks"]:
            c = P(mk["pos"])
            r = 2.2 * scale
            p.setBrush(_a(SAFE, 0.14 * mk["alpha"]))
            p.setPen(QPen(_a(SAFE, 0.85 * mk["alpha"]), 1.8, Qt.PenStyle.DashLine))
            p.drawEllipse(c, r, r)
            p.setPen(_a(SAFE, mk["alpha"]))
            p.drawText(QRectF(c.x() - 40, c.y() - r - 16, 80, 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, mk["text"])

    def _draw_arrows(self, p, scene, P):
        for ar in scene["arrows"]:
            pts = [P(q) for q in ar["pts"]]
            col = _a(QColor("#ffffff"), 0.55 * ar["alpha"])
            p.setPen(QPen(col, 1.6, Qt.PenStyle.DashLine))
            for a, b in zip(pts, pts[1:]):
                p.drawLine(a, b)
            segs = list(zip(pts, pts[1:]))
            total = sum(math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in segs)
            if total <= 1.0:
                continue
            target = total * 0.72
            acc = 0.0
            for a, b in segs:
                seg = math.hypot(b.x() - a.x(), b.y() - a.y())
                if seg <= 0:
                    continue
                if acc + seg >= target:
                    u = (target - acc) / seg
                    hx = a.x() + (b.x() - a.x()) * u
                    hy = a.y() + (b.y() - a.y()) * u
                    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
                    size = 8.0
                    poly = QPolygonF([
                        QPointF(hx, hy),
                        QPointF(hx - size * math.cos(ang - 0.45), hy - size * math.sin(ang - 0.45)),
                        QPointF(hx - size * math.cos(ang + 0.45), hy - size * math.sin(ang + 0.45)),
                    ])
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(col)
                    p.drawPolygon(poly)
                    break
                acc += seg

    def _draw_boss(self, p, scene, P):
        bc = P(scene["boss"])
        p.setPen(QPen(QColor("#ffffff"), 2.0))
        p.setBrush(BOSS_C)
        p.drawEllipse(bc, 13.0, 13.0)
        p.setPen(TEXT)
        p.setFont(QFont("Microsoft YaHei", 8, QFont.Weight.Bold))
        p.drawText(QRectF(bc.x() - 30, bc.y() - 13.0 - 18, 60, 16),
                   Qt.AlignmentFlag.AlignCenter, "BOSS")

    def _draw_players(self, p, scene, P):
        for pl in scene["players"]:
            gp = P(pl["pos"])
            for k, tp in enumerate(pl["trail"]):
                q = P(tp)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_a(PLAYER_C, 0.10 + 0.06 * k))
                p.drawEllipse(q, 6.5, 6.5)
            lift_px = pl["lift"] * 18.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 95))
            p.drawEllipse(QPointF(gp.x(), gp.y() + 7), 8.5 - 2.0 * pl["lift"], 3.2)

            body = QPointF(gp.x(), gp.y() - lift_px)
            ring = {
                "danger": QColor("#ff7b72"), "safe": SAFE,
                "moving": INFO, "jumping": INFO,
            }.get(pl["state"])
            p.setPen(QPen(ring if ring is not None else QColor("#ffffff"), 2.2))
            p.setBrush(PLAYER_C)
            p.drawEllipse(body, 8.5, 8.5)

            p.setPen(TEXT)
            p.setFont(QFont("Microsoft YaHei", 8))
            label = pl["name"] + (" ✓" if pl["state"] == "safe" else "")
            p.drawText(QRectF(body.x() - 44, gp.y() + 9, 88, 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, label)

    def _draw_badges(self, p, scene, P):
        p.setFont(QFont("Microsoft YaHei", 7, QFont.Weight.Bold))
        fm = p.fontMetrics()
        maxw = self.width() - 8.0
        for bd in scene["badges"]:
            c = P(bd["pos"])
            col = {"info": INFO, "warn": WARN, "ok": SAFE}.get(bd["kind"], INFO)
            tw = fm.horizontalAdvance(bd["text"]) + 14
            x0 = max(4.0, min(c.x() - tw / 2.0, maxw - tw))
            rect = QRectF(x0, c.y() - 18.0, tw, 18.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_a(col, 0.92))
            p.drawRoundedRect(rect, 5, 5)
            p.setPen(QColor("#0f1117"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, bd["text"])

    def _draw_hud(self, p, scene, w):
        phases = scene.get("phases") or [("stand", "① 站位"), ("telegraph", "② 预警"),
                                         ("move", "③ 躲避"), ("safe", "④ 安全")]
        # 窄画布时自动缩小阶段条字号，保证 4 段都能显示
        size = 8
        for size in (8, 7, 6):
            p.setFont(QFont("Microsoft YaHei", size))
            fm = p.fontMetrics()
            total = sum(fm.horizontalAdvance(t) + 14.0 + 6.0 for _, t in phases)
            if total <= w - 14:
                break
        p.setFont(QFont("Microsoft YaHei", size))
        fm = p.fontMetrics()
        x = 10.0
        for key, txt in phases:
            tw = fm.horizontalAdvance(txt) + 14.0
            rect = QRectF(x, 8.0, tw, 20.0)
            if scene["phase"] == key:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#2b4a7a"))
                p.drawRoundedRect(rect, 10, 10)
                p.setPen(QColor("#ffffff"))
            else:
                p.setPen(QPen(GRID, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, 10, 10)
                p.setPen(MUTED)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)
            x += tw + 6.0

        bar = scene.get("bar")
        if bar:
            bx, by, bw, bh = 12.0, 34.0, w - 24.0, 14.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#222836"))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), 4, 4)
            if bar["value"] > 0.001:
                col = {"casting": WARN, "interrupted": SAFE, "done": MUTED}.get(bar["state"], WARN)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(bx, by, bw * bar["value"], bh), 4, 4)
            p.setPen(QColor("#10131a") if bar["value"] > 0.5 else TEXT)
            p.setFont(QFont("Microsoft YaHei", 8, QFont.Weight.Bold))
            p.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, bar["label"])
