# -*- coding: utf-8 -*-
"""本周百战地图弹窗：配图 Hero 头图 + 加载过渡 + 现代卡片网格（头像/层数/精英·异变/词缀）。"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import ui_style, weekly as W

DATA = W.DATA

_CSS = """
QDialog { background:#0d1118; }
QFrame#filterBar { background:#121826; border:1px solid #222c40; border-radius:12px; }
QLabel { color:#d6dbe3; font-size:12px; }
QLabel#foot { color:#7f8ba3; font-size:12px; }
QPushButton#band {
    background:#161d2b; color:#b9c5d8; border:1px solid #263248; border-radius:14px;
    padding:5px 14px; font-size:12px;
}
QPushButton#band:hover { border-color:#4c7dff; color:#ffffff; }
QPushButton#band:checked { background:#22304a; border-color:#6ea8ff; color:#ffffff; font-weight:700; }
QPushButton#action {
    background:rgba(18,24,38,0.82); color:#dbe6ff; border:1px solid rgba(110,168,255,0.55);
    border-radius:9px; padding:6px 14px; font-size:12px; font-weight:600;
}
QPushButton#action:hover { background:#24344f; color:#ffffff; }
QLineEdit {
    background:#141a26; border:1px solid #263248; border-radius:14px; color:#e8edf5;
    padding:5px 12px; font-size:12px;
}
QLineEdit:focus { border-color:#4c7dff; }
QScrollArea { border:none; background:transparent; }
QWidget#gridWrap { background:transparent; }
QComboBox#step { background:#161d2b; border:1px solid #263248; border-radius:14px; padding:4px 12px;
                 color:#c7d2e4; font-size:12px; min-width:150px; }
""" + ui_style.COMMON_QSS

COL_TXT = QColor("#e8edf5")
COL_DIM = QColor("#8b98ad")
COL_EFFECT = QColor("#ffb87a")
COL_VARIANT = QColor("#ff7b72")
COL_ELITE = QColor("#c08cff")
COL_SEL = QColor("#ffd166")
COL_ACCENT = QColor("#6ea8ff")


class LoadingOverlay(QWidget):
    """加载过渡层：配图 + 旋转指示 + 文案（覆盖在弹窗上方）。"""

    def __init__(self, parent=None, cover: str = "cover_a.jpg"):
        super().__init__(parent)
        self._cover = ui_style.cover_pixmap(cover)
        self._angle = 0
        self._text = "正在获取本周百战地图…"
        self._sub = "数据来自魔盒 JX3BOX · 每周一开服后自动刷新"
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def start(self, text: str = "", sub: str = ""):
        if text:
            self._text = text
        if sub:
            self._sub = sub
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self._timer.start(33)

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        if self.parentWidget() is not None and self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0d1118"))
        if not self._cover.isNull():
            band_h = min(210, max(120, int(h * 0.42)))
            src_h = int(self._cover.width() * band_h / max(1, w))
            src_h = min(self._cover.height(), max(1, src_h))
            y0 = max(0, (self._cover.height() - src_h) // 2)
            crop = self._cover.copy(0, y0, self._cover.width(), src_h)
            p.drawPixmap(QRectF(0, 0, w, band_h), crop, QRectF(crop.rect()))
            g = QLinearGradient(0, 0, 0, band_h)
            g.setColorAt(0.0, QColor(13, 17, 24, 70))
            g.setColorAt(0.55, QColor(13, 17, 24, 150))
            g.setColorAt(1.0, QColor(13, 17, 24, 255))
            p.fillRect(QRectF(0, 0, w, band_h), g)
            gh = QLinearGradient(0, 0, w, 0)
            gh.setColorAt(0.0, QColor(13, 17, 24, 170))
            gh.setColorAt(0.6, QColor(13, 17, 24, 60))
            gh.setColorAt(1.0, QColor(13, 17, 24, 150))
            p.fillRect(QRectF(0, 0, w, band_h), gh)
        cx, cy = w / 2.0, h / 2.0 + 18
        r = 22.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(110, 168, 255, 50), 4.0))
        p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.setPen(QPen(QColor("#6ea8ff"), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(-self._angle * 16), int(110 * 16))
        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        p.drawText(QRectF(0, cy + r + 14, w, 26), Qt.AlignmentFlag.AlignHCenter, self._text)
        p.setPen(QColor("#9fb0c9"))
        p.setFont(QFont("Microsoft YaHei", 9))
        p.drawText(QRectF(0, cy + r + 42, w, 20), Qt.AlignmentFlag.AlignHCenter, self._sub)
        p.end()


class BannerHeader(QWidget):
    """弹窗顶部配图头图：标题 + 周次 + 右侧刷新按钮。"""

    def __init__(self, parent=None, cover: str = "cover_a.jpg", height: int = 96):
        super().__init__(parent)
        self._cover = ui_style.cover_pixmap(cover)
        self.setFixedHeight(height)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 10, 14, 10)
        lay.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel("本周百战地图")
        ui_style.set_qss(t, "color:#ffffff;font-size:19px;font-weight:800;background:transparent;")
        col.addWidget(t)
        self.lbl_sub = QLabel("")
        ui_style.set_qss(self.lbl_sub, "color:#c7d6ea;font-size:12px;background:transparent;")
        col.addWidget(self.lbl_sub)
        lay.addLayout(col)
        lay.addStretch(1)
        self.btn_refresh = QPushButton("↻ 刷新地图")
        self.btn_refresh.setObjectName("action")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setToolTip("每周一开服后自动获取；也可以在这里手动重新拉取（JX3BOX 魔盒 百战地图）")
        lay.addWidget(self.btn_refresh, 0, Qt.AlignmentFlag.AlignVCenter)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), 14, 14)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor("#152238"))
        if not self._cover.isNull():
            src_w = int(self._cover.height() * w / max(1, h))
            src_w = min(self._cover.width(), max(1, src_w))
            x0 = (self._cover.width() - src_w) // 2
            crop = self._cover.copy(x0, 0, src_w, self._cover.height())
            p.drawPixmap(QRectF(0, 0, w, h), crop, QRectF(crop.rect()))
            g = QLinearGradient(0, 0, w, 0)
            g.setColorAt(0.0, QColor(10, 16, 28, 215))
            g.setColorAt(0.5, QColor(10, 16, 28, 120))
            g.setColorAt(1.0, QColor(10, 16, 28, 190))
            p.fillRect(QRectF(0, 0, w, h), g)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 14, 14)
        p.end()


class FloorGrid(QWidget):
    picked = Signal(int)

    def __init__(self, floors: list, current_level: int | None = None, parent=None):
        super().__init__(parent)
        self.floors = floors
        self.current_level = current_level
        self.hover_idx = -1
        self.cards: list[tuple[QRectF, dict]] = []
        self._icons: dict[str, QPixmap] = {}
        self._weekly = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._relayout()

    def set_floors(self, floors: list):
        self.floors = floors
        self.hover_idx = -1
        self._relayout()
        self.update()

    def set_current(self, level):
        self.current_level = level
        self.update()

    def set_weekly(self, weekly: dict | None):
        self._weekly = weekly
        self._icons.clear()

    MARGIN = 6
    GAP = 9
    CARD_H = 120

    def _relayout(self):
        n = len(self.floors)
        rows = max(1, (n + 9) // 10)
        w = max(self.width(), 900)
        self.card_w = max(80.0, (w - 2 * self.MARGIN - 9 * self.GAP) / 10.0)
        self.setFixedHeight(max(1, rows) * (self.CARD_H + self.GAP) + 2 * self.MARGIN)
        self.cards = []
        for i, f in enumerate(self.floors):
            r, c = divmod(i, 10)
            col = (9 - c) if r % 2 == 1 else c
            x = self.MARGIN + col * (self.card_w + self.GAP)
            y = self.MARGIN + r * (self.CARD_H + self.GAP)
            self.cards.append((QRectF(x, y, self.card_w, self.CARD_H), f))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _icon(self, name: str):
        if name in self._icons:
            return self._icons[name]
        info = W.boss_info(self._weekly, name) if self._weekly else None
        pm = None
        if info:
            p = DATA / info.get("icon", "")
            if p.exists():
                pm = QPixmap(str(p))
        self._icons[name] = pm
        return pm

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        f_lv = QFont("Microsoft YaHei", 9, QFont.Weight.Bold)
        f_name = QFont("Microsoft YaHei", 9, QFont.Weight.Bold)
        f_badge = QFont("Microsoft YaHei", 8)
        f_eff = QFont("Microsoft YaHei", 8)
        for i, (rect, f) in enumerate(self.cards):
            lvl = int(f["level"])
            elite = bool(f.get("elite"))
            variant = bool(f.get("variant"))
            is_sel = self.current_level == lvl
            hover = (i == self.hover_idx)
            r2 = rect.adjusted(0, -2 if hover else 0, 0, -2 if hover else 0)
            path = QPainterPath()
            path.addRoundedRect(r2, 13, 13)
            g = QLinearGradient(r2.topLeft(), r2.bottomRight())
            if variant:
                g.setColorAt(0, QColor("#3a2230"))
                g.setColorAt(1, QColor("#241722"))
            elif elite:
                g.setColorAt(0, QColor("#2c2a58"))
                g.setColorAt(1, QColor("#1c2144"))
            else:
                g.setColorAt(0, QColor("#1a2436"))
                g.setColorAt(1, QColor("#131a27"))
            p.fillPath(path, g)
            if hover:
                p.fillPath(path, QColor(255, 255, 255, 16))
            if is_sel:
                p.setPen(QPen(COL_SEL, 2.2))
            elif hover:
                p.setPen(QPen(COL_ACCENT, 1.6))
            else:
                p.setPen(QPen(QColor(255, 255, 255, 24), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r2.adjusted(1, 1, -1, -1), 12, 12)

            # 层数胶囊
            p.setFont(f_lv)
            lv_txt = str(lvl)
            lw = max(24, QFontMetrics(f_lv).horizontalAdvance(lv_txt) + 12)
            lrect = QRectF(r2.left() + 6, r2.top() + 6, lw, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(110, 168, 255, 46) if not (variant or elite) else
                       QColor(255, 123, 114, 60) if variant else QColor(192, 140, 255, 56))
            p.drawRoundedRect(lrect, 9, 9)
            p.setPen(QColor("#dbe7ff") if not variant else QColor("#ffd0cc"))
            p.drawText(lrect, Qt.AlignmentFlag.AlignCenter, lv_txt)

            # 右上角徽标
            badge, bcol = (None, None)
            if variant:
                badge, bcol = "异变", COL_VARIANT
            elif elite:
                badge, bcol = "精英", COL_ELITE
            if badge:
                p.setFont(f_badge)
                bw = QFontMetrics(f_badge).horizontalAdvance(badge) + 12
                br = QRectF(r2.right() - bw - 5, r2.top() + 6, bw, 17)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(bcol.red(), bcol.green(), bcol.blue(), 46))
                p.drawRoundedRect(br, 8, 8)
                p.setPen(bcol)
                p.drawText(br, Qt.AlignmentFlag.AlignCenter, badge)

            # 头像
            size = 44 if elite else 40
            cx = r2.center().x() - size / 2
            cy = r2.top() + (27 if badge else 24)
            avatar = QRectF(cx, cy, size, size)
            pm = self._icon(f["boss"])
            if pm is not None and not pm.isNull():
                clip = QPainterPath()
                clip.addEllipse(avatar)
                p.save()
                p.setClipPath(clip)
                scaled = pm.scaled(int(size), int(size), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap(int(avatar.left()), int(avatar.top()), scaled)
                p.restore()
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#283246"))
                p.drawEllipse(avatar)
                p.setPen(COL_DIM)
                p.setFont(f_name)
                p.drawText(avatar, Qt.AlignmentFlag.AlignCenter, f["boss"][:1])
            ring = COL_VARIANT if variant else (COL_ELITE if elite else QColor(110, 168, 255, 150))
            p.setPen(QPen(ring, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(avatar.adjusted(-1, -1, 1, 1))

            # BOSS 名
            p.setFont(f_name)
            p.setPen(COL_TXT)
            fm = QFontMetrics(f_name)
            name = fm.elidedText(f["boss"], Qt.TextElideMode.ElideRight, int(r2.width()) - 8)
            p.drawText(QRectF(r2.left() + 3, cy + size + 4, r2.width() - 6, 16),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, name)

            # 词缀 pill
            tag = f.get("tag") or ""
            reward = int(f.get("reward") or 0)
            if tag or reward:
                txt = (tag + (f" {reward}" if reward else "")).strip() or str(reward)
                p.setFont(f_eff)
                fw = QFontMetrics(f_eff).horizontalAdvance(txt)
                pill = QRectF(r2.center().x() - (fw + 16) / 2, r2.bottom() - 24, fw + 16, 18)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 159, 107, 34))
                p.drawRoundedRect(pill, 9, 9)
                p.setPen(COL_EFFECT)
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, txt)
            elif elite:
                p.setFont(f_eff)
                p.setPen(QColor("#a99be0"))
                p.drawText(QRectF(r2.left(), r2.bottom() - 24, r2.width(), 18),
                           Qt.AlignmentFlag.AlignCenter, "关底 · 精英")
            if is_sel and not (tag or reward):
                p.setFont(f_eff)
                p.setPen(COL_SEL)
                p.drawText(QRectF(r2.left(), r2.bottom() - 24, r2.width(), 18),
                           Qt.AlignmentFlag.AlignCenter, "当前层")
        p.end()

    def _hit(self, pos):
        for i, (r, f) in enumerate(self.cards):
            if r.contains(pos.x(), pos.y()):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._hit(e.position())
        if i != self.hover_idx:
            self.hover_idx = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self.hover_idx = -1
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            i = self._hit(e.position())
            if i >= 0:
                self.picked.emit(int(self.cards[i][1]["level"]))


class WeeklyThread(QThread):
    done = Signal(str)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app

    def run(self):
        try:
            err = self.app.refresh_weekly() or ""
        except Exception as e:
            err = str(e)
        self.done.emit(err)


class FloorPickerPanel(QWidget):
    """本周层数 / BOSS 选择面板（配图头图 + 胶囊筛选 + 卡片网格）。可内嵌到主窗口 Sheet 或对话框。"""

    picked = Signal(int)

    def __init__(self, app, band: str = "challenge", parent=None):
        super().__init__(parent)
        self.app = app
        self.band = band
        self._thread = None
        ui_style.set_qss(self, _CSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self.banner = BannerHeader(self)
        root.addWidget(self.banner)
        self.btn_refresh = self.banner.btn_refresh
        self.btn_refresh.clicked.connect(self._on_refresh)
        self.lbl_week = self.banner.lbl_sub

        fbar = QFrame()
        fbar.setObjectName("filterBar")
        fl = QHBoxLayout(fbar)
        fl.setContentsMargins(12, 8, 12, 8)
        fl.setSpacing(6)
        self.band_btns = {}
        for key, label in (("challenge", "挑战 81-130层"), ("practice", "练习 1-80层"), ("all", "全部 1-130层")):
            b = QPushButton(label)
            b.setObjectName("band")
            b.setCheckable(True)
            b.setChecked(key == band)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_band(k))
            fl.addWidget(b)
            self.band_btns[key] = b
        fl.addSpacing(6)
        self.chk_elite = QPushButton("精英")
        self.chk_elite.setObjectName("band")
        self.chk_elite.setCheckable(True)
        self.chk_elite.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_elite.clicked.connect(self._refilter)
        fl.addWidget(self.chk_elite)
        self.chk_variant = QPushButton("异变")
        self.chk_variant.setObjectName("band")
        self.chk_variant.setCheckable(True)
        self.chk_variant.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_variant.clicked.connect(self._refilter)
        fl.addWidget(self.chk_variant)
        self.chk_effect = QPushButton("带词缀")
        self.chk_effect.setObjectName("band")
        self.chk_effect.setCheckable(True)
        self.chk_effect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_effect.clicked.connect(self._refilter)
        fl.addWidget(self.chk_effect)
        fl.addSpacing(6)
        self.cb_step = QComboBox()
        self.cb_step.setObjectName("step")
        self.cb_step.addItem("全部阶数", 0)
        for k in range(1, 14):
            lo, hi = (k - 1) * 10 + 1, k * 10
            self.cb_step.addItem(f"{k} 阶（{lo}-{hi} 层）", k)
        self.cb_step.currentIndexChanged.connect(self._on_step_changed)
        fl.addWidget(self.cb_step)
        fl.addStretch(1)
        self.edit_search = QLineEdit()
        self.edit_search.setPlaceholderText("搜索 BOSS / 层数…")
        self.edit_search.setFixedWidth(180)
        self.edit_search.textChanged.connect(self._refilter)
        fl.addWidget(self.edit_search)
        root.addWidget(fbar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid = FloorGrid([], current_level=getattr(app, "floor", None))
        self.grid.picked.connect(self._on_pick)
        wrap = QWidget()
        wrap.setObjectName("gridWrap")
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(self.grid)
        wl.addStretch(1)
        self.scroll.setWidget(wrap)
        root.addWidget(self.scroll, 1)

        self.lbl_foot = QLabel("")
        self.lbl_foot.setObjectName("foot")
        self.lbl_foot.setWordWrap(True)
        root.addWidget(self.lbl_foot)

        self._reload()

    def _on_refresh(self):
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("刷新中…")
        self.lbl_foot.setText("正在从魔盒拉取本周地图…")
        self._thread = WeeklyThread(self.app, self)
        self._thread.done.connect(self._on_refresh_done)
        self._thread.start()

    def _on_refresh_done(self, err: str):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("↻ 刷新地图")
        self._reload(note=("刷新失败：" + err) if err else "已刷新本周地图")
        self._thread = None

    def _reload(self, note: str = ""):
        wk = self.app.weekly
        self.grid.set_weekly(wk)
        self.lbl_week.setText(W.status_text(wk) + " · 共 %d 层" % len((wk or {}).get("floors") or []))
        self._refilter()
        self.lbl_foot.setText(
            note or "点击任意层卡片 → 直接切到该 BOSS 的备战页；头像/名字/词缀来自本周魔盒地图，每周一开服自动刷新。"
        )

    def _on_step_changed(self):
        if int(self.cb_step.currentData() or 0):
            self.band = "all"
            for k, b in self.band_btns.items():
                b.blockSignals(True)
                b.setChecked(k == "all")
                b.blockSignals(False)
        self._refilter()

    def set_band(self, key: str):
        self.band = key
        for k, b in self.band_btns.items():
            b.setChecked(k == key)
        if self.cb_step.currentIndex() != 0:
            self.cb_step.blockSignals(True)
            self.cb_step.setCurrentIndex(0)
            self.cb_step.blockSignals(False)
        self._refilter()

    def _refilter(self):
        wk = self.app.weekly or {}
        floors = wk.get("floors") or []
        if self.band == "challenge":
            floors = [f for f in floors if int(f["level"]) >= 81]
        elif self.band == "practice":
            floors = [f for f in floors if int(f["level"]) <= 80]
        if self.chk_elite.isChecked():
            floors = [f for f in floors if f.get("elite")]
        if self.chk_variant.isChecked():
            floors = [f for f in floors if f.get("variant")]
        if self.chk_effect.isChecked():
            floors = [f for f in floors if f.get("tag") or f.get("reward")]
        step = int(self.cb_step.currentData() or 0)
        if step:
            lo, hi = (step - 1) * 10 + 1, step * 10
            floors = [f for f in floors if lo <= int(f["level"]) <= hi]
        q = self.edit_search.text().strip()
        if q:
            floors = [f for f in floors if q in f["boss"] or q == str(f["level"]) or (q.isdigit() and q in str(f["level"]))]
        self.grid.set_floors(floors)
        self.grid.set_current(getattr(self.app, "floor", None))

    def _on_pick(self, level: int):
        self.picked.emit(int(level))


class FloorPickerDialog(QDialog):
    """兼容旧入口：对话框形式的本周层数面板（备战页已改用窗口内 Sheet）。"""

    def __init__(self, app, band: str = "challenge", parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("本周百战地图")
        ui_style.set_qss(self, _CSS)
        self.setModal(True)
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else None
        w = min(1200, (avail.width() - 80) if avail else 1200)
        h = min(880, (avail.height() - 80) if avail else 880)
        self.resize(max(980, w), max(640, h))
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        self.panel = FloorPickerPanel(app, band=band, parent=self)
        self.panel.picked.connect(self._on_pick)
        root.addWidget(self.panel, 1)
        self.overlay = LoadingOverlay(self)
        self.overlay.start("正在获取本周百战地图…", "数据来自魔盒 JX3BOX · 每周一开服后自动刷新")
        self.overlay.set_progress(100)
        QTimer.singleShot(650, lambda: self.overlay.stop())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "overlay") and self.overlay.isVisible():
            self.overlay.setGeometry(self.rect())

    def _on_pick(self, level: int):
        self.app.set_floor(level, source="picker")
        self.accept()
