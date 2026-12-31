# -*- coding: utf-8 -*-
"""窗口内嵌面板（Sheet）与加载过渡层（LoadingOverlay，带底部进度百分比）。

设计目标：切换 BOSS / 本周层数 / 门派选择等操作都在主窗口内部完成，
不再弹出独立的小窗口（QDialog）；加载时用配图 + 底部进度条 + 百分比，隐性处理。
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from . import ui_style


class LoadingOverlay(QWidget):
    """加载过渡层：配图 + 旋转指示 + 文案 + 底部进度条和百分比。"""

    def __init__(self, parent=None, cover: str = "cover_a.jpg"):
        super().__init__(parent)
        self._cover = ui_style.cover_pixmap(cover)
        self._angle = 0
        self._text = "正在加载…"
        self._sub = ""
        self._progress = 0.0
        self._target = 0.0
        self._hide_on_done = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.hide()
        if parent is not None:
            parent.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize and obj is self.parentWidget() and self.isVisible():
            self.setGeometry(obj.rect())
        return super().eventFilter(obj, ev)

    def start(self, text: str = "", sub: str = ""):
        if text:
            self._text = text
        self._sub = sub
        self._progress = 6.0
        self._target = 40.0
        self._hide_on_done = False
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self._timer.start(33)

    def set_progress(self, pct: float):
        self._target = max(0.0, min(100.0, float(pct)))
        if self._target < self._progress:
            self._progress = self._target
        self.update()

    def finish(self, delay_ms: int = 180):
        """走到 100% 后淡出隐藏。"""
        self.set_progress(100.0)
        self._hide_on_done = True
        QTimer.singleShot(max(40, int(delay_ms)), self._maybe_hide)

    def _maybe_hide(self):
        if self._hide_on_done:
            self.stop()

    def stop(self):
        self._timer.stop()
        self._hide_on_done = False
        self.hide()

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        if self._progress < self._target:
            gap = self._target - self._progress
            self._progress = min(self._target, self._progress + max(0.8, gap * 0.18))
        if self.parentWidget() is not None and self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        self.update()

    def progress(self) -> int:
        return int(round(self._progress))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0b0f16"))
        if not self._cover.isNull():
            band_h = min(230, max(130, int(h * 0.44)))
            src_h = int(self._cover.width() * band_h / max(1, w))
            src_h = min(self._cover.height(), max(1, src_h))
            y0 = max(0, (self._cover.height() - src_h) // 2)
            crop = self._cover.copy(0, y0, self._cover.width(), src_h)
            p.drawPixmap(QRectF(0, 0, w, band_h), crop, QRectF(crop.rect()))
            g = QLinearGradient(0, 0, 0, band_h)
            g.setColorAt(0.0, QColor(11, 15, 22, 70))
            g.setColorAt(0.55, QColor(11, 15, 22, 160))
            g.setColorAt(1.0, QColor(11, 15, 22, 255))
            p.fillRect(QRectF(0, 0, w, band_h), g)
        # 旋转指示
        cx, cy = w / 2.0, h / 2.0 - 6
        r = 22.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(110, 168, 255, 46), 4.0))
        p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.setPen(QPen(QColor("#6ea8ff"), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(-self._angle * 16), int(110 * 16))
        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        p.drawText(QRectF(0, cy + r + 12, w, 26), Qt.AlignmentFlag.AlignHCenter, self._text)
        if self._sub:
            p.setPen(QColor("#9fb0c9"))
            p.setFont(QFont("Microsoft YaHei", 9))
            p.drawText(QRectF(0, cy + r + 40, w, 20), Qt.AlignmentFlag.AlignHCenter, self._sub)
        # 底部：进度条 + 百分比
        bw = min(420.0, max(220.0, w * 0.42))
        bx = (w - bw) / 2.0
        by = h - 46.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(QRectF(bx, by, bw, 6), 3, 3)
        frac = max(0.0, min(1.0, self._progress / 100.0))
        if frac > 0:
            p.setBrush(QColor("#6ea8ff"))
            p.drawRoundedRect(QRectF(bx, by, max(6.0, bw * frac), 6), 3, 3)
        p.setPen(QColor("#9fb0c9"))
        p.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
        p.drawText(QRectF(0, by + 10, w, 18), Qt.AlignmentFlag.AlignHCenter,
                   f"加载中 {int(round(self._progress))}%")
        p.end()


class Sheet(QWidget):
    """主窗口内嵌面板：半透明遮罩 + 居中圆角卡片（标题栏 + 内容区），Esc 关闭。"""

    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._card = QFrame(self)
        self._card.setObjectName("sheetCard")
        ui_style.set_qss(self._card, 
            "QFrame#sheetCard { background:#0f1623; border:1px solid #2c3f60; border-radius:16px; }"
            "QLabel#sheetTitle { color:#ffffff; font-size:16px; font-weight:800; }"
            "QPushButton#sheetClose { background:#1b2436; border:1px solid #32425f; border-radius:9px;"
            " color:#dce7ff; font-size:14px; font-weight:700; padding:2px 10px; }"
            "QPushButton#sheetClose:hover { background:#2a3a55; border-color:#6ea8ff; color:#ffffff; }"
        )
        lay = QVBoxLayout(self._card)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.lbl_title = QLabel("")
        self.lbl_title.setObjectName("sheetTitle")
        head.addWidget(self.lbl_title)
        head.addStretch(1)
        btn_x = QPushButton("✕ 关闭")
        btn_x.setObjectName("sheetClose")
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.clicked.connect(self.close)
        head.addWidget(btn_x)
        lay.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        lay.addLayout(self.body, 1)
        self._content: QWidget | None = None
        self._want_w = 1040
        self._want_h = 720
        self.hide()
        if parent is not None:
            parent.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize and obj is self.parentWidget() and self.isVisible():
            self.setGeometry(obj.rect())
            self._center()
        return super().eventFilter(obj, ev)

    def open(self, title: str, content: QWidget, width: int = 1040, height: int = 720):
        self.lbl_title.setText(title)
        if self._content is not None:
            self.body.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
        self._content = content
        self.body.addWidget(content, 1)
        self._want_w = int(width)
        self._want_h = int(height)
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self._center()
        self.raise_()
        self.show()
        content.show()

    def _center(self):
        pw = self.width() if self.parentWidget() is not None else 1100
        ph = self.height() if self.parentWidget() is not None else 760
        w = max(320, min(self._want_w, pw - 28))
        h = max(240, min(self._want_h, ph - 28))
        self._card.setGeometry((pw - w) // 2, (ph - h) // 2, w, h)
        self._card.raise_()

    def close(self):
        if self._content is not None:
            self.body.removeWidget(self._content)
            self._content.hide()
            self._content.deleteLater()
            self._content = None
        self.hide()
        self.closed.emit()

    def is_open(self) -> bool:
        return self.isVisible()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(ev)

    def mousePressEvent(self, ev):
        # 点击遮罩空白处关闭
        if not self._card.geometry().contains(ev.position().toPoint()):
            self.close()
            return
        super().mousePressEvent(ev)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(5, 8, 13, 176))
        p.end()


class BottomProgress(QWidget):
    """窗口底部细进度条（不弹任何窗口）：文案 + 进度条 + 百分比，100% 时才执行完成动作并自动收起。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(470, 40)
        self._pct = 0.0
        self._text = ""
        self._work = None
        self._after = None
        self._done = False
        self._dur = 520
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        if parent is not None:
            parent.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize and obj is self.parentWidget() and self.isVisible():
            self._reposition()
        return super().eventFilter(obj, ev)

    def _reposition(self):
        pw = self.parentWidget()
        if pw is None:
            return
        x = max(8, (pw.width() - self.width()) // 2)
        y = max(8, pw.height() - self.height() - 34)
        self.move(x, y)

    def run(self, text: str, work=None, after=None, duration_ms: int = 520):
        """开始：进度 0→100% 走完后执行 work（切换数据），再执行 after（刷新界面）。"""
        self._text = text
        self._pct = 0.0
        self._work = work
        self._after = after
        self._done = False
        self._dur = max(120, int(duration_ms))
        self._reposition()
        self.raise_()
        self.show()
        self._timer.start(30)
        self.update()

    def _tick(self):
        step = 100.0 / max(1.0, self._dur / 30.0)
        self._pct = min(100.0, self._pct + step)
        if self._pct >= 100.0 and not self._done:
            self._done = True
            try:
                if self._work is not None:
                    self._work()
            except Exception as e:
                print("[bottom-progress] work:", e)
            try:
                if self._after is not None:
                    self._after()
            except Exception as e:
                print("[bottom-progress] after:", e)
            self.update()
            QTimer.singleShot(260, self._finish)
            return
        self.update()

    def _finish(self):
        self._timer.stop()
        self.hide()

    def progress(self) -> int:
        return int(round(self._pct))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(110, 168, 255, 120), 1))
        p.setBrush(QColor(15, 22, 35, 242))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 10, 10)
        p.setPen(QColor("#e8edf5"))
        p.setFont(QFont("Microsoft YaHei", 9, QFont.Weight.Bold))
        p.drawText(QRectF(14, 4, w - 86, 18), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self._text[:22])
        pct = int(round(self._pct))
        p.setPen(QColor("#9fc4ff"))
        p.drawText(QRectF(w - 74, 4, 62, 18), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   f"{pct}%")
        bx, by, bw = 14.0, h - 14.0, w - 28.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(QRectF(bx, by, bw, 5), 2.5, 2.5)
        frac = max(0.0, min(1.0, self._pct / 100.0))
        if frac > 0:
            p.setBrush(QColor("#6ea8ff"))
            p.drawRoundedRect(QRectF(bx, by, max(5.0, bw * frac), 5), 2.5, 2.5)
        p.end()
