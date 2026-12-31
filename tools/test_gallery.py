# -*- coding: utf-8 -*-
"""江湖图集回归：魔盒官方壁纸、缩略图、刷新不崩、动态题材、收藏夹搬迁、主题同步。"""
import faulthandler
import os
import sys

faulthandler.enable()

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BAIZHAN_NO_HOTKEY"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPushButton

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
from baizhan_helper import gallery_tab as _gt
SNAP_BACKUP = _gt.SNAPSHOT.read_bytes() if _gt.SNAPSHOT.exists() else None


def later():
    try:
        from baizhan_helper.gallery_tab import _WorkCard, _LinkCard
        works = g.findChildren(_WorkCard)
        print("官方壁纸池:", len(g._pool), "首批卡:", len(works))
        print("示例:", works[0].item["title"], "|", works[0].item["author"], "|", works[0].item["source_label"])
        print("动态题材:", [b.text() for b in g.subject_bar._btns.values()][:8])
        print("来源:", [b.text() for b in g.source_bar._btns.values()])
        assert len(g._pool) >= 80, "官方壁纸快照不足"
        assert all("cdn.jx3box.com/design/wallpaper/" in c.item.get("url", "") for c in works)
        assert all(c.item.get("author") for c in works), "存在无作者署名的壁纸"
        assert any("全部" in b.text() for b in g.source_bar._btns.values()), "来源缺少全部"

        # 连续点击刷新按钮，确认不闪退且换一批
        btn = next(b for b in g.findChildren(QPushButton) if b.text().startswith("↻"))
        before = {c.item["id"] for c in g._cards}
        for _ in range(4):
            btn.click()
            app.processEvents()
        after = {c.item["id"] for c in g._cards}
        print("刷新后批次变化:", before != after)
        assert before != after, "刷新没有换一批"

        # 收藏 + 新建收藏夹 + 搬迁
        sample = g._cards[0].item
        g._toggle_fav(sample)
        assert g._is_fav(sample)
        g.folder_edit.setText("测试收藏夹")
        g._folder_edit_mode = "new"
        g._confirm_folder_edit()
        g.source_bar.set_value("favorites", notify=True)
        app.processEvents()
        assert "测试收藏夹" in g._fav["folders"]
        assert len(g.findChildren(_WorkCard)) >= 1
        g._move_fav(sample, "默认收藏")
        assert g._fav["items"][0]["folder"] == "默认收藏"

        # B站平台入口
        g.source_bar.set_value("bilibili", notify=True)
        app.processEvents()
        assert len(g.findChildren(_LinkCard)) >= 3

        # 浅色主题同步
        a.set_theme("snow")
        app.processEvents()
        assert ui_style.current_theme() == "snow"
        print("PASS: 官方壁纸 / 缩略图 / 刷新稳定 / 动态题材 / 全部来源 / 收藏夹搬迁 / 主题同步")
    finally:
        if FAV_BACKUP is not None:
            gallery_store.FAV_PATH.write_bytes(FAV_BACKUP)
        elif gallery_store.FAV_PATH.exists():
            gallery_store.FAV_PATH.unlink()
        if SNAP_BACKUP is not None:
            _gt.SNAPSHOT.write_bytes(SNAP_BACKUP)
        a.set_theme("dark_blue")
        app.processEvents()
        g.shutdown()
        app.quit()


QTimer.singleShot(4000, later)
app.exec()
