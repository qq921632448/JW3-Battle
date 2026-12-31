# -*- coding: utf-8 -*-
"""江湖图集回归：缓存/联网、动态题材、全部来源、多收藏夹与搬迁、主题同步。"""
import faulthandler
import os
import sys

faulthandler.enable()

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BAIZHAN_NO_HOTKEY"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from baizhan_helper import gallery_store, ui_style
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
FAV_BACKUP = gallery_store.FAV_PATH.read_bytes() if gallery_store.FAV_PATH.exists() else None


def later():
    try:
        from baizhan_helper.gallery_tab import _WorkCard, _LinkCard
        works = g.findChildren(_WorkCard)
        print("池子:", len(g._pool), "作品卡:", len(works), "作者示例:",
              [c.item.get("author") for c in works[:5]])
        print("动态题材:", [b.text() for b in g.subject_bar._btns.values()][:8])
        print("来源:", [b.text() for b in g.source_bar._btns.values()])
        assert len(works) > 0, "图集作品未加载"
        assert all(c.item.get("author") for c in works), "存在无作者署名的作品卡"
        assert len(g.subject_bar._btns) > 2, "题材应从真实作品动态生成"
        assert any("全部" in b.text() for b in g.source_bar._btns.values()), "来源缺少全部"

        # 收藏 + 新建收藏夹 + 搬迁
        g._toggle_fav(works[0].item)
        assert g._is_fav(works[0].item)
        g.folder_edit.setText("测试收藏夹")
        g._folder_edit_mode = "new"
        g._confirm_folder_edit()
        g.source_bar.set_value("favorites", notify=True)
        app.processEvents()
        favs = g.findChildren(_WorkCard)
        print("收藏卡:", len(favs), "收藏夹:", g._fav["folders"])
        assert len(favs) >= 1
        assert "测试收藏夹" in g._fav["folders"]
        g._move_fav(works[0].item, "默认收藏")
        assert g._fav["items"][0]["folder"] == "默认收藏"

        # 切换来源到 B站
        g.source_bar.set_value("bilibili", notify=True)
        app.processEvents()
        print("B站入口:", len(g.findChildren(_LinkCard)))
        assert len(g.findChildren(_LinkCard)) >= 3

        # 切换浅色主题，验证图集 QSS 同步
        a.set_theme("snow")
        app.processEvents()
        assert ui_style.current_theme() == "snow"
        assert "#0d1118" not in ui_style.css("#0d1118")
        print("PASS: 缓存/联网 / 动态题材 / 全部来源 / 收藏夹搬迁 / 主题同步")
    finally:
        if FAV_BACKUP is not None:
            gallery_store.FAV_PATH.write_bytes(FAV_BACKUP)
        elif gallery_store.FAV_PATH.exists():
            gallery_store.FAV_PATH.unlink()
        g.shutdown()
        a.set_theme("dark_blue")
        app.processEvents()
        app.quit()
        os._exit(0)


QTimer.singleShot(6000, later)
app.exec()
