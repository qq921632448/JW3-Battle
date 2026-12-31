"""全屏框选区域（team=枫影百战信息面板 / dbm=DBM 倒计时条）。

既支持命令行模式，也可由设置面板直接调用（复用已存在的 QApplication，不另起进程）。
"""
from __future__ import annotations

import sys


class CalibrationOverlay:
    """创建并返回全屏框选控件；on_result(rect|None) 在框选结束/取消时回调。"""

    def __new__(cls, mode: str = "team", on_result=None, parent=None):
        from PySide6.QtCore import QRect, Qt
        from PySide6.QtGui import QColor, QFont, QPainter, QPen
        from PySide6.QtWidgets import QApplication, QWidget

        class _Calib(QWidget):
            def __init__(self):
                super().__init__(parent)
                self.setWindowFlags(
                    Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                )
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setCursor(Qt.CursorShape.CrossCursor)
                self._start = None
                self._end = None
                self.result = None
                scr = QApplication.primaryScreen()
                self.setGeometry(scr.geometry())
                self._origin = scr.geometry().topLeft()

            def _finish(self, rect):
                self.close()
                self.deleteLater()
                if on_result:
                    on_result(rect)

            def mousePressEvent(self, e):
                self._start = e.position().toPoint()
                self._end = self._start
                self.update()

            def mouseMoveEvent(self, e):
                if self._start is not None:
                    self._end = e.position().toPoint()
                    self.update()

            def mouseReleaseEvent(self, e):
                if self._start is None:
                    return
                a, b = self._start, e.position().toPoint()
                x1, x2 = sorted([a.x(), b.x()])
                y1, y2 = sorted([a.y(), b.y()])
                w, h = x2 - x1, y2 - y1
                rect = (x1 + self._origin.x(), y1 + self._origin.y(), w, h) if w > 8 and h > 8 else None
                self.result = rect
                self._finish(rect)

            def keyPressEvent(self, e):
                if e.key() == Qt.Key.Key_Escape:
                    self._finish(None)

            def paintEvent(self, e):
                p = QPainter(self)
                p.fillRect(self.rect(), QColor(0, 0, 0, 110))
                if self._start is not None and self._end is not None:
                    x1, x2 = sorted([self._start.x(), self._end.x()])
                    y1, y2 = sorted([self._start.y(), self._end.y()])
                    r = QRect(x1, y1, x2 - x1, y2 - y1)
                    p.setPen(QPen(QColor(90, 200, 255), 2))
                    p.fillRect(r, QColor(90, 200, 255, 40))
                    p.drawRect(r)
                    p.setPen(QColor(255, 255, 255))
                    p.setFont(QFont("Microsoft YaHei", 12))
                    p.drawText(
                        r.adjusted(4, -26, 0, 0),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        f"{x2 - x1} x {y2 - y1}  ({x1 + self._origin.x()}, {y1 + self._origin.y()})",
                    )
                else:
                    p.setPen(QColor(255, 255, 255))
                    p.setFont(QFont("Microsoft YaHei", 16))
                    tip = ("用鼠标框选 枫影「百战信息」面板区域（ESC 取消）" if mode == "team"
                           else "用鼠标框选 DBM 倒计时条区域（ESC 取消）")
                    p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tip)
                p.end()

        return _Calib()


def run_calibration(mode: str = "dbm") -> int:
    """命令行独立框选（由 main.py --calibrate 调用）。"""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    holder = {}

    def done(rect):
        if rect:
            x, y, ww, hh = rect
            print("把下面内容填进 config.yaml 的 detect 段：")
            print("detect:")
            print("  enabled: true")
            print(f"  {'team_region' if mode == 'team' else 'dbm_region'}: [{x}, {y}, {ww}, {hh}]")
        else:
            print("已取消")
        app.quit()

    holder["w"] = CalibrationOverlay(mode=mode, on_result=done)
    holder["w"].show()
    app.exec()
    return 0
