# -*- coding: utf-8 -*-
"""江湖图集回归：魔盒真实作者/图片 + 其他平台搜索入口 + 主题切换。"""
import faulthandler
import os
import sys

faulthandler.enable()

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from baizhan_helper import ui_style
from baizhan_helper.app import App

app = QApplication(sys.argv)
a = App(demo=False)
a.open_prep()
w = a.prep
w.resize(1180, 820)
w.show()
print("TAB 数:", w.tabs.count(), [w.tabs.tabText(i) for i in range(w.tabs.count())])
assert w.tabs.count() == 4
assert w.tabs.tabText(w._idx_gallery) == "江湖图集"

g = w.gallery_tab
w.tabs.setCurrentIndex(w._idx_gallery)
app.processEvents()


def later():
    try:
        from baizhan_helper.gallery_tab import _WorkCard, _LinkCard
        works = g.findChildren(_WorkCard)
        links = g.findChildren(_LinkCard)
        print("魔盒作品卡:", len(works), "作者示例:",
              [c.item.get("author") for c in works[:5]])
        print("平台入口卡:", len(links))
        assert len(works) > 0, "魔盒作品未加载"
        assert all(c.item.get("author") for c in works), "存在无作者署名的作品卡"
        # 切换来源到 B站
        g.source_bar.set_value("bilibili", notify=True)
        app.processEvents()
        print("B站入口:", len(g.findChildren(_LinkCard)))
        assert len(g.findChildren(_LinkCard)) >= 3
        # 切换浅色主题，验证图集 QSS 同步
        a.set_theme("snow")
        app.processEvents()
        assert "background:#0d1118" not in w.styleSheet()
        print("PASS: 图集加载 / 作者署名 / 平台入口 / 主题同步")
    finally:
        g.shutdown()
        a.set_theme("dark_blue")
        app.processEvents()
        app.quit()


QTimer.singleShot(6000, later)
app.exec()
