# -*- coding: utf-8 -*-
"""胶囊按钮控件（与技能页筛选胶囊同一套 UI）：可换行 FlowLayout + 互斥 ChipBar。"""
from __future__ import annotations

from . import ui_style
from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout, QLabel, QLayout, QLayoutItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)


class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=0, spacing=5, single_row=False):
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._spacing = spacing
        self._single_row = single_row
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        if self._single_row:
            w = h = 0
            for it in self._items:
                wgt = it.widget()
                if wgt is not None and wgt.isHidden():
                    continue
                sz = it.sizeHint()
                w += sz.width() + self._spacing
                h = max(h, sz.height())
            m = self.contentsMargins()
            return QSize(max(0, w - self._spacing) + m.left() + m.right(), h + m.top() + m.bottom())
        return self.minimumSize()

    def minimumSize(self):
        if self._single_row:
            return self.sizeHint()
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        s += QSize(m.left() + m.right(), m.top() + m.bottom())
        return s

    def _do_layout(self, rect, test_only):
        m = self.contentsMargins()
        x = rect.x() + m.left()
        y = rect.y() + m.top()
        right = rect.right() - m.right()
        line_h = 0
        for it in self._items:
            w = it.widget()
            if w is not None and w.isHidden():
                continue
            sz = it.sizeHint()
            if x + sz.width() > right + 1 and line_h > 0:
                x = rect.x() + m.left()
                y += line_h + self._spacing
                line_h = 0
            if not test_only:
                it.setGeometry(QRect(QPoint(x, y), sz))
            x += sz.width() + self._spacing
            line_h = max(line_h, sz.height())
        return y + line_h + m.bottom() - rect.y()


def chip_qss(checked: bool, bg: str = "#2d4a7a", fg: str = "#ffffff",
             text: str = "#c3cad6", border: str = "#2a3342") -> str:
    if checked:
        return (f"QPushButton{{background:{bg};border:1px solid {border if border != '#2a3342' else bg};"
                f"border-radius:12px;padding:3px 10px;color:{fg};font-weight:700;font-size:12px;min-height:18px;}}")
    return (f"QPushButton{{background:#1b2029;border:1px solid {border};border-radius:12px;"
            f"padding:3px 10px;color:{text};font-size:12px;min-height:18px;}}"
            "QPushButton:hover{border-color:#4c7dff;}")


class ChipBar(QWidget):
    """一组互斥胶囊按钮（可换行）。items: [(value, label), ...]；style_fn(value, checked) -> (bg, fg) 可选。"""

    def __init__(self, on_pick=None, parent=None, spacing=5, style_fn=None, tip_fn=None,
                 single_row=False):
        super().__init__(parent)
        self._on_pick = on_pick
        self._style_fn = style_fn
        self._tip_fn = tip_fn
        self._lay = FlowLayout(self, margin=0, spacing=spacing, single_row=single_row)
        if single_row:
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._btns: dict = {}
        self._order: list = []
        self._value = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_items(self, items, current=None):
        # 只 hide + deleteLater，绝不 setParent(None)，否则可见按钮会瞬间变成顶层小窗口
        for b in self._btns.values():
            b.hide()
            b.deleteLater()
        self._btns.clear()
        self._order = []
        while self._lay.count():
            it = self._lay.takeAt(0)
            if it and it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        for val, label in items:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self._pick(v))
            if self._tip_fn:
                try:
                    t = self._tip_fn(val)
                    if t:
                        b.setToolTip(t)
                except Exception:
                    pass
            self._lay.addWidget(b)
            self._btns[val] = b
            self._order.append(val)
        if current in self._btns:
            self._value = current
        elif self._order:
            self._value = self._order[0]
        else:
            self._value = None
        self._restyle()
        self.updateGeometry()

    def _pick(self, val):
        if val == self._value:
            self._restyle()
            return
        self._value = val
        self._restyle()
        if self._on_pick:
            self._on_pick(val)

    def set_value(self, val, notify=False):
        if val not in self._btns:
            return
        self._value = val
        self._restyle()
        if notify and self._on_pick:
            self._on_pick(val)

    def value(self):
        return self._value

    def count(self):
        return len(self._order)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._lay.heightForWidth(w)

    def sizeHint(self):
        sh = super().sizeHint()
        w = max(self.width(), sh.width())
        return QSize(w, max(sh.height(), self._lay.heightForWidth(w)))

    def _restyle(self):
        for val, b in self._btns.items():
            checked = (val == self._value)
            b.setChecked(checked)
            bg, fg, txt, border = "#2d4a7a", "#ffffff", "#c3cad6", "#2a3342"
            if self._style_fn:
                try:
                    st = self._style_fn(val, checked)
                    if st:
                        bg, fg, txt, border = (list(st) + [txt, border])[:4]
                except Exception:
                    pass
            ui_style.set_qss(b, chip_qss(checked, bg, fg, txt, border))


class MechGrid(QWidget):
    """机制卡片网格（两列，无内部滚动条）：每张卡 = 技能名 + 类型小字，点选高亮。"""

    picked = Signal(int)

    def __init__(self, parent=None, cols: int = 2):
        super().__init__(parent)
        self.cols = cols
        self._cur = None
        self._btns: dict[int, QPushButton] = {}
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(6)
        self._grid.setVerticalSpacing(6)
        for c in range(cols):
            self._grid.setColumnStretch(c, 1)

    def set_items(self, items, current=None):
        for b in self._btns.values():
            b.hide()
            b.deleteLater()
        self._btns.clear()
        while self._grid.count():
            it = self._grid.takeAt(0)
            if it and it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        for k, (idx, name, typ) in enumerate(items):
            b = QPushButton(f"{name}\n{typ}")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setMinimumHeight(44)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.clicked.connect(lambda _=False, i=idx: self._pick(i))
            self._grid.addWidget(b, k // self.cols, k % self.cols)
            self._btns[idx] = b
        if current in self._btns:
            self._cur = current
        elif items:
            self._cur = items[0][0]
        else:
            self._cur = None
        self._restyle()

    def _pick(self, idx):
        if idx not in self._btns:
            return
        self._cur = idx
        self._restyle()
        self.picked.emit(idx)

    def set_current(self, idx):
        self._cur = idx
        self._restyle()

    def current(self):
        return self._cur

    def count(self):
        return len(self._btns)

    def _restyle(self):
        for idx, b in self._btns.items():
            sel = (idx == self._cur)
            b.setChecked(sel)
            if sel:
                ui_style.set_qss(b, 
                    "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #22365a,stop:1 #1a2a44);"
                    "border:1px solid #6ea8ff;border-radius:9px;padding:6px 10px;text-align:left;"
                    "color:#ffffff;font-size:12px;font-weight:700;}"
                )
            else:
                ui_style.set_qss(b, 
                    "QPushButton{background:#161d2b;border:1px solid #263248;border-radius:9px;"
                    "padding:6px 10px;text-align:left;color:#c3cedf;font-size:12px;}"
                    "QPushButton:hover{border-color:#4c7dff;background:#1b2536;color:#ffffff;}"
                )
