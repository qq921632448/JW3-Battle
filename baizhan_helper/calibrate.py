from __future__ import annotations

import sys


def run_calibration(mode: str = "dbm") -> int:
    """全屏框选区域（dbm=DBM 倒计时条 / team=枫影百战信息面板），输出可粘贴进 config.yaml 的片段。"""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPen
    from PySide6.QtWidgets import QApplication, QWidget

    class Calib(QWidget):
        def __init__(self):
            super().__init__()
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
            if w > 8 and h > 8:
                self.result = (x1 + self._origin.x(), y1 + self._origin.y(), w, h)
            self.close()

        def keyPressEvent(self, e):
            if e.key() == Qt.Key.Key_Escape:
                self.close()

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

    app = QApplication(sys.argv)
    w = Calib()
    w.show()
    app.exec()

    if w.result:
        x, y, ww, hh = w.result
        print("把下面内容填进 config.yaml 的 detect 段：")
        print("detect:")
        print("  enabled: true")
        if mode == "team":
            print(f"  team_region: [{x}, {y}, {ww}, {hh}]")
        else:
            print(f"  dbm_region: [{x}, {y}, {ww}, {hh}]")
    else:
        print("已取消")
    return 0
