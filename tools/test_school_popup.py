# -*- coding: utf-8 -*-
"""回归测试：门派即点即换（无弹窗/无进度条/不跳滚动）、阶数差异驱动、多套配色主题。"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BAIZHAN_NO_HOTKEY"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from baizhan_helper import ui_style
from baizhan_helper.app import App

app = QApplication(sys.argv)
a = App(demo=False)
a.open_prep()
w = a.prep
w.resize(1180, 820)
w.show()

ORIG_SCHOOL = a.accounts.current().school or ""
ORIG_THEME = ui_style.current_theme()
shown = []


class Watcher(QWidget):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            shown.append((obj.metaObject().className(), obj.windowTitle(), isinstance(obj, QDialog)))
        return False


_watcher = Watcher()  # 必须持有 Python 引用，防止事件过滤器悬空
app.installEventFilter(_watcher)
app.processEvents()

# 阶数按 BOSS 分类：普通 BOSS 隐藏阶数；精英/异象给出 8~13 阶并强调技能变化
a.select_boss("秦雷")
w.refresh()
print("普通 BOSS:", a.boss_category(), "阶数栏可见:", w.tier_box.isVisible(), "提示:", w.lbl_tier_hint.text())
assert not w.tier_box.isVisible(), "普通 BOSS 不应显示阶数"
a.select_boss("提多罗吒")
w.refresh()
print("精英 BOSS:", a.boss_category(), "阶数栏可见:", w.tier_box.isVisible(),
      "阶数选项:", len(w.g_tier._btns), "变化条目:", len(a.boss_tier_changes(a._tier())))
assert w.tier_box.isVisible() and len(w.g_tier._btns) == 3
assert len(a.boss_tier_changes(a._tier())) > 0

w.tabs.setCurrentIndex(w._idx_char)
app.processEvents()
w.char_tab._on_edit_school()
app.processEvents()
app.processEvents()  # 等布局完成，滚动条最大值稳定
sb = w.char_tab.scroll.verticalScrollBar()
scroll_before = min(260, max(0, sb.maximum() // 2))
sb.setValue(scroll_before)
btns = [b for b in w.char_tab.findChildren(QWidget)
        if b.objectName() == "schoolCard" and isinstance(b, type(w.char_tab.btn_school))]
cur = a.accounts.current().school or ""
pick = next((b for b in btns if b.text() and b.text() != cur), None)
picked_name = pick.text() if pick else cur
print("滚动前:", sb.value(), "最大值:", sb.maximum())
if pick:
    pick.click()
print("点击门派:", cur or "(空)", "->", picked_name)
print("点击后顶层窗口:", shown)
print("点击后进度条可见:", w.bottom_progress.isVisible())


def mid():
    print("0.2s 滚动位置:", sb.value(), "进度条:", w.bottom_progress.isVisible())
    print("0.2s 顶层窗口:", shown)


def later():
    try:
        print("1.5s 顶层窗口:", shown)
        print("当前门派:", a.accounts.current().school)
        print("门派面板展开(便于连续选):", w.char_tab._school_panel_open)
        assert not shown, "意外弹出顶层窗口: %r" % (shown,)
        assert not w.bottom_progress.isVisible(), "门派切换不应出现进度条"
        assert (a.accounts.current().school or "") == picked_name, "门派未生效"
        if scroll_before > 0:
            assert abs(sb.value() - scroll_before) <= 8, "滚动位置被重置: %s -> %s" % (scroll_before, sb.value())
        for key in ui_style.THEMES:
            a.set_theme(key)
            app.processEvents()
            print("主题", key, "背景映射", ui_style.css("#0d1118"))
            assert ui_style.current_theme() == key
        a.set_theme("snow")
        w.tabs.setCurrentIndex(0)
        app.processEvents()
        w.grab().save(os.path.join(os.path.dirname(__file__), "..", "preview", "theme_snow.png"))
        print("PASS: 门派无弹窗/无进度条/滚动保持 + BOSS分阶差异 + 10 套配色")
    finally:
        a.set_theme(ORIG_THEME)
        # 还原测试前的门派，不覆盖用户真实选择
        a.accounts.set_school(ORIG_SCHOOL)
        app.quit()


QTimer.singleShot(200, mid)
QTimer.singleShot(1500, later)
app.exec()
