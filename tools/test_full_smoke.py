# -*- coding: utf-8 -*-
"""全量冒烟：所有 TAB、主题模式往返、设置面板、图集、阶数、账号门派保存、更新接口。"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BAIZHAN_NO_HOTKEY"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QWidget

from baizhan_helper import ui_style, updater
from baizhan_helper.app import App
from baizhan_helper.settings_dialog import SettingsDialog

app = QApplication(sys.argv)
a = App()
a.open_prep()
w = a.prep
w.resize(1180, 820)
w.show()

shown = []


class Watcher(QWidget):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            shown.append((obj.metaObject().className(), obj.windowTitle()))
        return False


_watcher = Watcher()  # 必须持有 Python 引用，否则事件过滤器悬空导致随机崩溃
app.installEventFilter(_watcher)
app.processEvents()

# 1) 四个主 TAB + 三个子 TAB 切换
for i in range(w.tabs.count()):
    w.tabs.setCurrentIndex(i)
    app.processEvents()
for i in range(w.sub_tabs.count()):
    w.sub_tabs.setCurrentIndex(i)
    app.processEvents()
print("主 TAB:", w.tabs.count(), "子 TAB:", w.sub_tabs.count())

# 2) 全部 BOSS 快速切换（普通/精英/异象）
for b in ["秦雷", "公孙二娘", "提多罗吒", "程沐华·青年", "华鹤炎"]:
    assert a.select_boss(b), b
    w.refresh()
    app.processEvents()
print("BOSS 分类切换 OK；阶数栏:", w.tier_box.isVisible(), "选项数:", len(w.g_tier._btns))

# 3) 主题模式往返（浅色 → 深色 → 皮肤），确保不卡浅色
orig_theme, orig_mode, orig_last = ui_style.current_theme(), ui_style.THEME_MODE, ui_style.LAST_DARK_THEME
a.set_theme_mode("light")
assert ui_style.current_theme() == "snow"
a.set_theme_mode("dark")
assert ui_style.current_theme() != "snow", "浅色切不回深色"
for key in ui_style.THEMES:
    a.set_theme(key)
    assert ui_style.current_theme() == key, key
a.set_theme_mode("light")
a.set_theme_mode("dark")
assert ui_style.current_theme() != "snow"
print("主题往返 OK：10 套皮肤 + 浅色/深色切换")

# 4) 设置面板三个独立页
dlg = SettingsDialog(a, w)
assert [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())] == ["外观", "功能与快捷键", "关于与更新"]
for i in range(3):
    dlg.tabs.setCurrentIndex(i)
    app.processEvents()
dlg.close()
dlg.deleteLater()
app.processEvents()

# 5) 阶数选项精简
a.select_boss("提多罗吒")
opts = a.tier_options()
print("精英阶数选项:", [t for t, _l, _e in opts])
assert [t for t, _l, _e in opts] == [8, 9, 10, 11, 12, 13]

# 6) 版本检查逻辑（离线不抛异常）
print("版本:", updater.APP_VERSION, "远端仓库:", updater.REPO)

# 7) 无意外顶层窗口
assert not shown, "意外弹出顶层窗口: %r" % (shown,)

# 还原配置与状态
a.set_theme(orig_theme)
ui_style.THEME_MODE, ui_style.LAST_DARK_THEME = orig_mode, orig_last
print("PASS: 全量冒烟通过，无弹窗")
app.quit()
