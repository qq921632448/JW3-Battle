# -*- coding: utf-8 -*-
"""江湖图集 TAB：公开出处 + 小图预览 + 原图跳转；动态题材、多来源、多收藏夹。

- 魔盒公开 CMS 接口取作品；结果落本地缓存，断网也能看已缓存作品并给出诊断；
- 题材标签从真实作品标题/作者动态提取（含群像、壁纸、同人插画、外观、剧情、门派等），不是拍脑袋写死；
- 来源含「全部」与各平台入口；只展示小图与出处，点击卡片跳转原站原帖查看/下载原图；
- 收藏夹支持新建、重命名、删除，以及把已收藏作品搬迁到其他收藏夹（全部只存本地）。
"""
from __future__ import annotations

import json
import random
import re
import threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from . import gallery_store, ui_style
from .chips import ChipBar, FlowLayout
from . import ui_style

SOURCES = [
    ("all", "全部"), ("jx3box", "魔盒"), ("bilibili", "B站"),
    ("xiaohongshu", "小红书"), ("weibo", "微博"), ("favorites", "我的收藏"),
]
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

_TAG_RULES = [
    ("群像", r"群像|合照|多人|全门派|全家福|大合照|同框"),
    ("壁纸", r"壁纸|桌面|背景|横图|锁屏|头图"),
    ("同人插画", r"同人|插画|绘画|画师|立绘|原画|手书|约稿|稿"),
    ("外观", r"外观|校服|时装|染色|拓印|锦衣|外观党"),
    ("剧情", r"剧情|故事|设定|PV|动画|同人剧|主线|门派剧情"),
    ("攻略", r"攻略|宏|教程|教学|机制|打法|配装|插件|数据|一键"),
    ("截图", r"截图|实拍|游戏内|风景|截屏|录屏"),
    ("头像", r"头像|表情|Q版|表情包|头像框"),
]
_SCHOOL_RE = re.compile("|".join(re.escape(s) for s in ui_style.SCHOOLS if s != "其他"))

_CSS = """
QWidget#galRoot { background:#0d1118; }
QLabel { color:#d6dbe3; font-size:12px; }
QLabel#gTitle { color:#ffffff; font-size:19px; font-weight:800; }
QLabel#gHint { color:#8b98ad; font-size:12px; }
QLabel#gAuthor { color:#ffd166; font-weight:700; font-size:12px; }
QLabel#gCardTitle { color:#e8edf5; font-size:12px; font-weight:600; }
QLabel#gOpen { color:#7fd1ff; font-size:12px; font-weight:700; }
QFrame#gCard { background:#131a27; border:1px solid #263248; border-radius:12px; }
QFrame#gHead { background:#121826; border:1px solid #222c40; border-radius:12px; }
QPushButton#gRefresh { background:#2b5fd9; border:1px solid #4c7dff; color:#ffffff; font-weight:700; }
QPushButton#gRefresh:hover { background:#3a6fe8; }
QPushButton#gMini { padding:3px 8px; font-size:11px; border-radius:6px; }
QScrollArea { background:transparent; border:0; }
QWidget#gHost { background:transparent; }
""" + ui_style.COMMON_QSS


def extract_tags(item: dict) -> list[str]:
    """根据实际作品标题/作者提取题材标签，供动态题材筛选使用。"""
    text = f"{item.get('title') or ''} {item.get('author') or ''}"
    tags = [lab for lab, pat in _TAG_RULES if re.search(pat, text, re.I)]
    m = _SCHOOL_RE.search(text)
    if m:
        tags.append(m.group(0))
    return list(dict.fromkeys(tags))


class _LinkCard(QFrame):
    def __init__(self, label: str, name: str, kw: str, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self.setObjectName("gCard")
        self.setFixedSize(286, 148)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        cv = QVBoxLayout(self)
        cv.setContentsMargins(14, 14, 14, 14)
        cv.setSpacing(8)
        t = QLabel(f"{label} · {name}")
        t.setObjectName("gCardTitle")
        cv.addWidget(t)
        s = QLabel(kw)
        s.setObjectName("gHint")
        s.setWordWrap(True)
        cv.addWidget(s)
        go = QLabel("前往原站查看作品与画师署名 ↗")
        go.setObjectName("gAuthor")
        cv.addWidget(go)
        cv.addStretch(1)

    def mousePressEvent(self, ev):
        if self.url.startswith("http"):
            QDesktopServices.openUrl(QUrl(self.url))


class _WorkCard(QFrame):
    """小图 + 出处/作者 + 收藏按钮 + 原图跳转。"""

    def __init__(self, item: dict, parent=None, on_star=None, on_move=None, on_remove=None, folders=None):
        super().__init__(parent)
        self.setObjectName("gCard")
        self.item = item
        self.on_star = on_star
        self.setFixedWidth(286)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        self.img = QLabel("载入中…")
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setFixedSize(270, 158)
        ui_style.set_qss(self.img, 
            "background:#1a2436;border:1px solid #263248;border-radius:8px;color:#8b98ad;font-size:12px;")
        v.addWidget(self.img)

        title = QLabel("")
        title.setObjectName("gCardTitle")
        title.setText((item.get("title") or "未命名作品")[:34])
        title.setWordWrap(True)
        title.setMaximumHeight(34)
        v.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(6)
        src = QLabel("出处：" + str(item.get("source_label") or "魔盒"))
        src.setObjectName("gHint")
        row.addWidget(src)
        author = QLabel("")
        author.setObjectName("gAuthor")
        author.setText("✎ " + str(item.get("author") or "作者未标注"))
        author.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(author, 1)
        self.btn_star = QPushButton("★ 已收藏" if item.get("_fav") else "☆ 收藏")
        self.btn_star.setObjectName("gMini")
        self.btn_star.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_star.clicked.connect(self._star)
        row.addWidget(self.btn_star)
        v.addLayout(row)

        if on_move is not None:
            mr = QHBoxLayout()
            mr.setSpacing(6)
            mr.addWidget(QLabel("收藏夹"))
            self.cmb_folder = QComboBox()
            for f in (folders or []):
                self.cmb_folder.addItem(f)
            cur = str(item.get("folder") or "")
            idx = self.cmb_folder.findText(cur)
            if idx >= 0:
                self.cmb_folder.setCurrentIndex(idx)
            self.cmb_folder.currentTextChanged.connect(lambda t: on_move(item, t))
            mr.addWidget(self.cmb_folder, 1)
            btn_rm = QPushButton("移除")
            btn_rm.setObjectName("gMini")
            btn_rm.clicked.connect(lambda: on_remove(item))
            mr.addWidget(btn_rm)
            v.addLayout(mr)

        go = QLabel("查看原图 / 前往原帖下载 ↗")
        go.setObjectName("gOpen")
        go.setToolTip("点击跳转原站原帖，原图与下载请见原作者发布页")
        v.addWidget(go)

    def _star(self):
        if self.on_star:
            self.on_star(self.item)

    def set_pixmap(self, pm: QPixmap):
        if pm.isNull():
            self.img.setText("暂无预览")
            return
        self.img.setPixmap(pm.scaled(QSize(268, 156), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                     Qt.TransformationMode.SmoothTransformation))

    def mousePressEvent(self, ev):
        url = str(self.item.get("url") or "")
        if url.startswith("http"):
            QDesktopServices.openUrl(QUrl(url))


class GalleryTab(QWidget):
    batch_ready = Signal(list, str)
    image_ready = Signal(object, bytes)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("galRoot")
        ui_style.set_qss(self, _CSS)
        self._school = "全部"
        self._subject = "全部"
        self._source = "all"
        self._folder = "全部"
        self._pool: list[dict] = gallery_store.load_cache()
        self._shown: set[str] = set()
        self._fav = gallery_store.load_favorites()
        self._closed = False
        self._threads: list[threading.Thread] = []
        self._cards: list[_WorkCard] = []
        self._live_cards: dict[int, _WorkCard] = {}
        self._card_seq = 0
        self._old_layouts: list = []
        self._link_variant = 0
        self._seq = 0
        self.batch_ready.connect(self._on_batch)
        self.image_ready.connect(self._on_image_data)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 8)
        root.setSpacing(6)

        head = QFrame()
        head.setObjectName("gHead")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(5)
        t = QLabel("江湖图集 · 只看出处与小图，原图跳转原站下载")
        t.setObjectName("gTitle")
        hl.addWidget(t)

        r1 = QHBoxLayout()
        r1.setSpacing(8)
        r1.addWidget(QLabel("门派"))
        self.school_bar = ChipBar(on_pick=self._on_school, spacing=4)
        self.school_bar.set_items([("全部", "全部")] + [(s, s) for s in ui_style.SCHOOLS], current="全部")
        r1.addWidget(self.school_bar, 1)
        hl.addLayout(r1)

        r2 = QHBoxLayout()
        r2.setSpacing(8)
        r2.addWidget(QLabel("题材"))
        self.subject_bar = ChipBar(on_pick=self._on_subject, spacing=4)
        self.subject_bar.set_items([("全部", "全部")], current="全部")
        r2.addWidget(self.subject_bar, 1)
        hl.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setSpacing(8)
        r3.addWidget(QLabel("来源"))
        self.source_bar = ChipBar(on_pick=self._on_source, spacing=4, single_row=True)
        self.source_bar.set_items(SOURCES, current=self._source)
        r3.addWidget(self.source_bar)
        btn = QPushButton("↻ 刷新作品")
        btn.setObjectName("gRefresh")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.refresh)
        r3.addWidget(btn)
        hl.addLayout(r3)

        # 收藏夹行（仅「我的收藏」来源时启用）
        self.folder_row = QHBoxLayout()
        self.folder_row.setSpacing(8)
        self.folder_row.addWidget(QLabel("收藏夹"))
        self.folder_bar = ChipBar(on_pick=self._on_folder, spacing=4, single_row=True)
        self.folder_row.addWidget(self.folder_bar, 1)
        btn_new = QPushButton("＋ 新建收藏夹")
        btn_new.setObjectName("gMini")
        btn_new.clicked.connect(self._toggle_new_folder)
        self.folder_row.addWidget(btn_new)
        self.btn_ren = QPushButton("重命名")
        self.btn_ren.setObjectName("gMini")
        self.btn_ren.clicked.connect(self._toggle_rename_folder)
        self.folder_row.addWidget(self.btn_ren)
        self.btn_del = QPushButton("删除")
        self.btn_del.setObjectName("gMini")
        self.btn_del.clicked.connect(self._del_folder)
        self.folder_row.addWidget(self.btn_del)
        hl.addLayout(self.folder_row)

        self.folder_edit_row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("输入收藏夹名称")
        self.btn_folder_ok = QPushButton("确定")
        self.btn_folder_ok.setObjectName("gMini")
        self.btn_folder_cancel = QPushButton("取消")
        self.btn_folder_cancel.setObjectName("gMini")
        self.folder_edit_row.addWidget(self.folder_edit)
        self.folder_edit_row.addWidget(self.btn_folder_ok)
        self.folder_edit_row.addWidget(self.btn_folder_cancel)
        self._folder_edit_mode = ""
        self.btn_folder_ok.clicked.connect(self._confirm_folder_edit)
        self.btn_folder_cancel.clicked.connect(self._cancel_folder_edit)
        hl.addLayout(self.folder_edit_row)
        root.addWidget(head)

        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("gHint")
        self.lbl_status.setWordWrap(True)
        root.addWidget(self.lbl_status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)
        self.host = QWidget()
        self.host.setObjectName("gHost")
        self.v = QVBoxLayout(self.host)
        self.v.setContentsMargins(2, 2, 6, 10)
        self.v.setSpacing(8)
        self.scroll.setWidget(self.host)
        self._render_notice()
        self._sync_folder_bar()
        self._sync_subject_bar()
        self.folder_row.setEnabled(False)
        self.folder_edit_row.setEnabled(False)

    def _render_notice(self):
        lb = QLabel(
            "这里仅显示各平台公开出处与小图预览；原图请点击卡片前往原作者发布页查看/下载。"
            "题材标签按真实作品标题自动归纳；收藏与收藏夹仅保存在本地，不上传。"
        )
        lb.setObjectName("gHint")
        lb.setWordWrap(True)
        self.v.addWidget(lb)

    # ---------- 网络 ----------
    def _spawn(self, fn, args):
        self._threads = [t for t in self._threads if t.is_alive()][-30:]
        t = threading.Thread(target=fn, args=args, daemon=True)
        self._threads.append(t)
        t.start()

    def _fetch_pool(self, urls: list[str]):
        items, ids = [], set()
        for url in urls:
            try:
                req = Request(url, headers={"User-Agent": _UA, "Referer": "https://www.jx3box.com/"})
                with urlopen(req, timeout=5) as r:
                    j = json.loads(r.read().decode("utf-8", "replace"))
                raw = list(((j.get("data") or {}).get("list") or []))
            except Exception:
                continue
            for x in raw:
                pid = str(x.get("ID") or "")
                banner = str(x.get("post_banner") or "")
                if not banner.startswith("http") or pid in ids:
                    continue
                ids.add(pid)
                it = {
                    "id": pid,
                    "title": str(x.get("post_title") or "魔盒作品"),
                    "author": str(x.get("author") or x.get("post_author") or "未标注"),
                    "image": banner,
                    "url": f"https://www.jx3box.com/post/{pid}",
                    "source_label": "魔盒",
                }
                it["tags"] = extract_tags(it)
                items.append(it)
        if not self._closed:
            self.batch_ready.emit(items, "" if items else "魔盒接口未返回带图作品（可能网络受限）")

    def _fetch_image(self, card_id: int, url: str):
        try:
            req = Request(url, headers={"User-Agent": _UA, "Referer": "https://www.jx3box.com/"})
            with urlopen(req, timeout=8) as r:
                data = r.read()
        except Exception:
            return
        if not self._closed:
            # 只传整数 ID，绝不跨线程传递 QObject 指针（控件可能已被销毁）
            self.image_ready.emit(card_id, data)

    def _on_image_data(self, card_id: int, data: bytes):
        card = self._live_cards.get(int(card_id))
        if card is None:
            return
        try:
            pm = QPixmap()
            if pm.loadFromData(data):
                card.set_pixmap(pm)
        except RuntimeError:
            pass

    # ---------- 题材 / 来源 / 收藏夹 ----------
    def _sync_subject_bar(self):
        counts: dict[str, int] = {}
        for it in self._pool:
            for tag in (it.get("tags") or extract_tags(it)):
                counts[tag] = counts.get(tag, 0) + 1
        tags = sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:11]
        items = [("全部", "全部")] + [(k, f"{k} {v}") for k, v in tags]
        cur = self._subject if self._subject == "全部" or self._subject in counts else "全部"
        self._subject = cur
        self.subject_bar.set_items(items, current=cur)

    def _sync_folder_bar(self):
        folders = self._fav.get("folders") or ["默认收藏"]
        items = [("全部", "全部收藏")] + [(f, f) for f in folders]
        cur = self._folder if self._folder == "全部" or self._folder in folders else "全部"
        self._folder = cur
        self.folder_bar.set_items(items, current=cur)
        self.btn_del.setEnabled(cur not in ("全部", "") and len(folders) > 1)
        self.btn_ren.setEnabled(cur not in ("全部", ""))

    def _filtered_pool(self) -> list[dict]:
        pool = self._pool
        if self._school != "全部":
            pool = [x for x in pool if self._school in (x.get("tags") or extract_tags(x)) or self._school in x.get("title", "")]
        if self._subject != "全部":
            pool = [x for x in pool if self._subject in (x.get("tags") or extract_tags(x)) or self._subject in x.get("title", "")]
        return pool

    def _on_school(self, val):
        self._school = str(val)
        self._shown = set()
        self.load()

    def _on_subject(self, val):
        self._subject = str(val)
        self._shown = set()
        self.load()

    def _on_source(self, val):
        self._source = str(val)
        self._shown = set()
        self.folder_row.setEnabled(self._source == "favorites")
        self.folder_edit_row.setEnabled(self._source == "favorites")
        self._sync_folder_bar()
        self.load()

    def _on_folder(self, val):
        self._folder = str(val)
        self._sync_folder_bar()
        self.load()

    # ---------- 收藏夹管理 ----------
    def _toggle_new_folder(self):
        self._folder_edit_mode = "new"
        self.folder_edit_row.setEnabled(True)
        self.folder_edit.setText("")
        self.folder_edit.setPlaceholderText("新收藏夹名称")
        self.folder_edit.setFocus()

    def _toggle_rename_folder(self):
        if self._folder in ("全部", ""):
            return
        self._folder_edit_mode = "rename"
        self.folder_edit_row.setEnabled(True)
        self.folder_edit.setText(self._folder)
        self.folder_edit.setFocus()

    def _cancel_folder_edit(self):
        self._folder_edit_mode = ""
        self.folder_edit_row.setEnabled(False)

    def _confirm_folder_edit(self):
        name = (self.folder_edit.text() or "").strip()[:20]
        self.folder_edit_row.setEnabled(False)
        mode = self._folder_edit_mode
        self._folder_edit_mode = ""
        if not name:
            return
        folders = self._fav.setdefault("folders", ["默认收藏"])
        if mode == "new":
            if name not in folders:
                folders.append(name)
                self._folder = name
        elif mode == "rename" and self._folder in folders:
            old = self._folder
            folders[folders.index(old)] = name
            self._folder = name
            for it in self._fav.get("items") or []:
                if it.get("folder") == old:
                    it["folder"] = name
        gallery_store.save_favorites(self._fav)
        self._sync_folder_bar()
        self.load()

    def _del_folder(self):
        if self._folder in ("全部", ""):
            return
        folders = self._fav.get("folders") or ["默认收藏"]
        if len(folders) <= 1:
            return
        fallback = next((f for f in folders if f != self._folder), "默认收藏")
        for it in self._fav.get("items") or []:
            if it.get("folder") == self._folder:
                it["folder"] = fallback
        folders.remove(self._folder)
        self._folder = "全部"
        gallery_store.save_favorites(self._fav)
        self._sync_folder_bar()
        self.load()

    def _is_fav(self, item: dict) -> bool:
        return any(str(x.get("id")) == str(item.get("id")) for x in self._fav.get("items") or [])

    def _toggle_fav(self, item: dict):
        items = self._fav.setdefault("items", [])
        pid = str(item.get("id") or "")
        hit = next((x for x in items if str(x.get("id")) == pid), None)
        if hit is not None:
            items.remove(hit)
        else:
            folder = self._folder if self._folder not in ("全部", "") else (self._fav.get("folders") or ["默认收藏"])[0]
            rec = {k: v for k, v in item.items() if k != "_fav"}
            rec["folder"] = folder
            rec.setdefault("tags", extract_tags(rec))
            items.insert(0, rec)
        gallery_store.save_favorites(self._fav)
        self.load()

    def _move_fav(self, item: dict, folder: str):
        for x in self._fav.get("items") or []:
            if str(x.get("id")) == str(item.get("id")):
                x["folder"] = folder
        gallery_store.save_favorites(self._fav)
        self.lbl_status.setText(f"已把「{str(item.get('title'))[:18]}」搬迁到收藏夹「{folder}」")
        self.load()

    def _remove_fav(self, item: dict):
        items = self._fav.setdefault("items", [])
        self._fav["items"] = [x for x in items if str(x.get("id")) != str(item.get("id"))]
        gallery_store.save_favorites(self._fav)
        self.load()

    # ---------- 加载与展示 ----------
    def refresh(self):
        if self._source == "favorites":
            self.load()
            return
        if self._source not in ("all", "jx3box"):
            self._link_variant = (self._link_variant + 1) % 3
            self._clear_cards()
            self._render_platform_entries(self._source)
            self.lbl_status.setText("已刷新 · 已切换原站搜索方向")
            return
        batch = self._take_batch(self._filtered_pool())
        if batch:
            self._render_items(batch)
            self.lbl_status.setText(f"已换一批 · 本批 {len(batch)} 张（累计展示 {len(self._shown)} 张）")
        else:
            self.load()

    def _urls(self) -> list[str]:
        kws = [self._school] if self._school != "全部" else ["剑网3"]
        kws += ["剑网3", "门派", "同人", "群像"]
        seen, urls = set(), []
        for i, kw in enumerate(kws[:4]):
            pages = (1, 2) if i == 0 else (1,)
            for pg in pages:
                u = "https://cms.jx3box.com/api/cms/posts?" + urlencode({"search": kw, "per": 50, "page": pg})
                if u not in seen:
                    seen.add(u)
                    urls.append(u)
        return urls

    def load(self):
        self._clear_cards()
        if self._source == "favorites":
            favs = list(self._fav.get("items") or [])
            if self._folder != "全部":
                favs = [x for x in favs if x.get("folder") == self._folder]
            for x in favs:
                x["_fav"] = True
            self.lbl_status.setText(f"我的收藏 · 共 {len(favs)} 张（{len(self._fav.get('folders') or [])} 个收藏夹）")
            self._render_items(favs, fav_mode=True)
            return
        if self._source not in ("all", "jx3box"):
            self.lbl_status.setText("")
            self._render_platform_entries(self._source)
            return
        # 先用本地缓存立即出图（断网也不空白）
        if self._pool:
            self._sync_subject_bar()
            batch = self._take_batch(self._filtered_pool())
            if batch:
                self._render_items(batch)
                self.lbl_status.setText(f"本地缓存 · 本批 {len(batch)} 张 / 池 {len(self._pool)} 张，正在同步最新…")
            else:
                self.lbl_status.setText("本地缓存中没有符合当前筛选的作品，正在联网获取…")
        else:
            self.lbl_status.setText("正在从魔盒获取公开作品…")
        self._spawn(self._fetch_pool, (self._urls(),))

    def _take_batch(self, pool: list[dict]) -> list[dict]:
        fresh = [x for x in pool if x["id"] not in self._shown]
        if not fresh and pool:
            self._shown = set()
            fresh = list(pool)
        random.shuffle(fresh)
        batch = fresh[:9]
        for x in batch:
            self._shown.add(x["id"])
        return batch

    def _on_batch(self, items: list, err: str):
        if not items:
            if not self._pool:
                self.lbl_status.setText((err or "暂时取不到魔盒作品") + "；可点「↻ 刷新作品」重试，或切到其他来源。")
                self._render_local_fallback()
            else:
                self.lbl_status.setText((err or "联网刷新未取到新作品") + f"；以下显示本地缓存（共 {len(self._pool)} 张）。")
                self._clear_cards()
                self._sync_subject_bar()
                batch = self._take_batch(self._filtered_pool())
                if batch:
                    self._render_items(batch)
            return
        merged = {str(x.get("id")): x for x in self._pool}
        for x in items:
            merged[str(x["id"])] = x
        self._pool = list(merged.values())[:300]
        gallery_store.save_cache(self._pool)
        self._sync_subject_bar()
        self._clear_cards()
        batch = self._take_batch(self._filtered_pool())
        if not batch:
            self.lbl_status.setText("已取到作品，但没有符合当前门派/题材的条目，请切换筛选条件。")
            return
        self.lbl_status.setText(f"魔盒公开作品 · 本批 {len(batch)} 张 / 池 {len(self._pool)} 张（点击卡片跳转原站看原图）")
        self._render_items(batch)

    def _render_items(self, items: list[dict], fav_mode: bool = False):
        self._seq += 1
        flow = FlowLayout(margin=2, spacing=10)
        self.v.addLayout(flow)
        self.v.addStretch(1)
        folders = self._fav.get("folders") or ["默认收藏"]
        for item in items:
            it = dict(item)
            it["_fav"] = self._is_fav(it)
            card = _WorkCard(
                it, self.host,
                on_star=self._toggle_fav,
                on_move=(self._move_fav if fav_mode else None),
                on_remove=(self._remove_fav if fav_mode else None),
                folders=folders,
            )
            self._card_seq += 1
            card_id = self._card_seq
            self._live_cards[card_id] = card
            self._cards.append(card)
            flow.addWidget(card)
            img_url = str(item.get("image") or "")
            if not img_url:
                continue
            if "x-oss-process" not in img_url:
                img_url += "?x-oss-process=image/resize,w_360"
            self._spawn(self._fetch_image, (card_id, img_url))

    def _render_platform_entries(self, source: str):
        label = dict(SOURCES).get(source, source)
        kw = f"剑网3 {self._school}" if self._school != "全部" else "剑网3 同人"
        if self._subject != "全部":
            kw += " " + self._subject
        kw += ["", " 壁纸", " 插画"][self._link_variant]
        urls = {
            "bilibili": [
                ("同人插画", "https://search.bilibili.com/all?" + urlencode({"keyword": kw + " 同人 插画"})),
                ("门派壁纸", "https://search.bilibili.com/all?" + urlencode({"keyword": kw + " 壁纸"})),
                ("手书/绘画过程", "https://search.bilibili.com/all?" + urlencode({"keyword": kw + " 手书 绘画"})),
            ],
            "xiaohongshu": [
                ("门派美图", "https://www.xiaohongshu.com/search_result?" + urlencode({"keyword": kw + " 美图"})),
                ("同人画作", "https://www.xiaohongshu.com/search_result?" + urlencode({"keyword": kw + " 同人"})),
                ("壁纸/头像", "https://www.xiaohongshu.com/search_result?" + urlencode({"keyword": kw + " 壁纸"})),
            ],
            "weibo": [
                ("画师作品", "https://s.weibo.com/weibo?" + urlencode({"q": kw + " 同人 画师"})),
                ("门派美图", "https://s.weibo.com/weibo?" + urlencode({"q": kw + " 壁纸"})),
                ("超话精选", "https://s.weibo.com/weibo?" + urlencode({"q": "#剑网3# " + self._school})),
            ],
        }
        tip = QLabel(
            f"{label} 需登录且限制第三方直接拉取原图，这里不抓取图片、也不代填画师署名；"
            "点下方入口前往原站查看并下载原图，作者信息以原平台为准。"
        )
        tip.setObjectName("gHint")
        tip.setWordWrap(True)
        self.v.addWidget(tip)
        flow = FlowLayout(margin=2, spacing=10)
        for name, url in urls.get(source, []):
            flow.addWidget(_LinkCard(label, name, kw, url, self.host))
        self.v.addLayout(flow)
        self.v.addStretch(1)

    def _render_local_fallback(self):
        imgs = sorted((ui_style.UI_DIR).glob("*.jpg")) + sorted((ui_style.UI_DIR).glob("*.png"))
        if not imgs:
            return
        flow = FlowLayout(margin=2, spacing=10)
        for p in imgs[:6]:
            if "_bg_" in p.name:
                continue
            item = {"id": "local_" + p.name, "title": p.stem + "（本地素材）",
                    "author": "魔盒配图（本地）", "image": p.as_posix(), "url": "",
                    "source_label": "本地", "tags": ["本地"]}
            card = _WorkCard(item, self.host, on_star=self._toggle_fav)
            pm = QPixmap(str(p))
            if not pm.isNull():
                card.set_pixmap(pm)
            flow.addWidget(card)
        self.v.addLayout(flow)
        self.v.addStretch(1)

    def shutdown(self):
        self._closed = True

    def _clear_cards(self):
        self._seq += 1
        self._cards = []
        self._live_cards = {}
        while self.v.count():
            it = self.v.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
            elif it.layout() is not None:
                self._old_layouts.append(it.layout())
                self._clear_layout(it.layout())
        self._render_notice()

    def _clear_layout(self, lay):
        self._old_layouts.append(lay)
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
            elif it.layout() is not None:
                self._clear_layout(it.layout())
