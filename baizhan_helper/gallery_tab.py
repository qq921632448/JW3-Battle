# -*- coding: utf-8 -*-
"""江湖图集：魔盒官方设计资源库高清壁纸 + 原站同人入口 + 本地多收藏夹。

图片源为魔盒官方「设计资源 → 壁纸库」公开配置（第七~十二届百强赛事门派/副本场景壁纸），
带真实作者署名；卡片只显示压缩小图与出处，点击直接跳转高清原图自行下载，
Ctrl+点击进魔盒壁纸库原帖。B站/小红书/微博因限制第三方抓图，仅提供原站搜索入口，
不伪造画师与图片。收藏与收藏夹仅存本地。
"""
from __future__ import annotations

import json
import os
import random
import re
import threading
import urllib.parse
from urllib.request import Request, urlopen

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from . import gallery_store, ui_style
from .chips import ChipBar, FlowLayout

SOURCES = [
    ("all", "全部"), ("official", "魔盒官方"),
    ("bilibili", "B站"), ("xiaohongshu", "小红书"), ("weibo", "微博"),
    ("favorites", "我的收藏"),
]
OFFICIAL_CFG = "https://cms.jx3box.com/api/cms/breadcrumb/app-design-wallpaper"
OFFICIAL_USERS = "https://cms.jx3box.com/api/cms/user/list/info"
OFFICIAL_PAGE = "https://www.jx3box.com/app/design/wallpaper"
SNAPSHOT = ui_style.ROOT / "data" / "gallery_wallpapers.json"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_SCHOOL_RE = re.compile("|".join(re.escape(s) for s in ui_style.SCHOOLS if s != "其他"))

_CSS = """
QWidget#galRoot { background:#0d1118; }
QLabel { color:#d6dbe3; font-size:12px; }
QLabel#gTitle { color:#ffffff; font-size:18px; font-weight:800; }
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


def _get_json(url: str):
    req = Request(url, headers={"User-Agent": _UA, "Referer": "https://www.jx3box.com/"})
    with urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def extract_tags(item: dict) -> list[str]:
    """从官方壁纸真实标题/门派/场景名归纳题材标签。"""
    txt = f"{item.get('title') or ''} {item.get('school') or ''} {item.get('set') or ''}"
    tags = []
    m = _SCHOOL_RE.search(txt)
    if m:
        tags.append(m.group(0))
    for kw in ("一之窟", "冷龙峰", "太极宫", "弓月城", "弓月", "秘境", "场景"):
        if kw in txt:
            tags.append("副本场景")
            break
    if "百强" in txt or "赛事" in txt:
        tags.append("百强赛事")
    if any(k in txt for k in ("群像", "全门派", "合照")):
        tags.append("群像")
    return list(dict.fromkeys(tags))


def load_snapshot() -> list[dict]:
    try:
        items = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        for it in items:
            it.setdefault("tags", extract_tags(it))
        return items
    except Exception:
        return []


def fetch_official_wallpapers() -> list[dict]:
    """实时读取魔盒官方壁纸库配置，并解析作者昵称。"""
    html = _get_json(OFFICIAL_CFG)["data"]["html"]
    cfg = json.loads(html)
    if not isinstance(cfg, list):
        raise ValueError("官方壁纸配置格式异常")
    uids = sorted({int(i) for c in cfg for i in (c.get("authors") or [])})
    authors = {}
    for k in range(0, len(uids), 40):
        try:
            d = _get_json(OFFICIAL_USERS + "?list=" + ",".join(map(str, uids[k:k + 40])))
            for u in (d.get("data") or []):
                authors[int(u["ID"])] = str(u.get("display_name") or u["ID"])
        except Exception:
            pass
    items = []
    for c in cfg:
        if not (c.get("name") and c.get("schools") and c.get("sizes")):
            continue
        ext = c.get("type") or "jpg"
        size = c["sizes"][0]
        set_label = c.get("label") or c["name"]
        for sc in dict.fromkeys(c["schools"]):
            rel = f"design/wallpaper/{c['name']}/{size}/{urllib.parse.quote(sc)}.{ext}"
            orig = "https://cdn.jx3box.com/" + rel
            it = {
                "id": f"wp_{c['name']}_{sc}",
                "title": f"{set_label} · {sc}",
                "set": set_label,
                "school": sc,
                "author": "、".join(authors.get(int(i), str(i)) for i in (c.get("authors") or [])) or "魔盒官方",
                "uids": c.get("authors") or [],
                "image": orig + "?x-oss-process=image/resize,w_360",
                "url": orig,
                "page": OFFICIAL_PAGE + "?tab=" + c["name"],
                "source_label": "魔盒官方壁纸库",
                "sizes": c.get("sizes") or [],
            }
            it["tags"] = extract_tags(it)
            items.append(it)
    if not items:
        raise ValueError("未取到官方壁纸")
    SNAPSHOT.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return items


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
        go = QLabel("前往原站查看画师作品与下载原图 ↗")
        go.setObjectName("gAuthor")
        cv.addWidget(go)
        cv.addStretch(1)

    def mousePressEvent(self, ev):
        if self.url.startswith("http"):
            QDesktopServices.openUrl(QUrl(self.url))


class _WorkCard(QFrame):
    """小图 + 出处/作者 + 收藏 + 原图跳转。"""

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
        ui_style.set_qss(
            self.img,
            "background:#1a2436;border:1px solid #263248;border-radius:8px;color:#8b98ad;font-size:12px;",
        )
        v.addWidget(self.img)

        title = QLabel("")
        title.setObjectName("gCardTitle")
        title.setText((item.get("title") or "未命名作品")[:36])
        title.setWordWrap(True)
        title.setMaximumHeight(34)
        v.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(6)
        src = QLabel("出处：" + str(item.get("source_label") or "魔盒官方壁纸库"))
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
            idx = self.cmb_folder.findText(str(item.get("folder") or ""))
            if idx >= 0:
                self.cmb_folder.setCurrentIndex(idx)
            self.cmb_folder.currentTextChanged.connect(lambda t: on_move(item, t))
            mr.addWidget(self.cmb_folder, 1)
            btn_rm = QPushButton("移除")
            btn_rm.setObjectName("gMini")
            btn_rm.clicked.connect(lambda: on_remove(item))
            mr.addWidget(btn_rm)
            v.addLayout(mr)

        go = QLabel("查看高清原图 / 自行下载 ↗" + ("　·　Ctrl+点击原帖" if item.get("page") else ""))
        go.setObjectName("gOpen")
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
        target = self.item.get("page") if (ev.modifiers() & Qt.KeyboardModifier.ControlModifier) else self.item.get("url")
        if not str(target or "").startswith("http"):
            target = self.item.get("url") or self.item.get("page")
        if str(target or "").startswith("http"):
            QDesktopServices.openUrl(QUrl(str(target)))


class GalleryTab(QWidget):
    pool_ready = Signal(list, str)
    image_ready = Signal(int, bytes)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("galRoot")
        ui_style.set_qss(self, _CSS)
        self._school = "全部"
        self._subject = "全部"
        self._source = "all"
        self._folder = "全部"
        self._pool: list[dict] = load_snapshot()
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
        self.pool_ready.connect(self._on_pool)
        self.image_ready.connect(self._on_image_data)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 8)
        root.setSpacing(6)
        head = QFrame()
        head.setObjectName("gHead")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(5)
        t = QLabel("江湖图集 · 魔盒官方高清壁纸（小图预览，原图跳转下载）")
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
            "图片来自魔盒官方「设计资源 → 壁纸库」（百强赛事门派/副本场景壁纸，真实作者署名）。"
            "这里只显示压缩小图，点卡片直接打开高清原图自行下载（Ctrl+点击进原帖）；"
            "同人画作请从 B站/小红书/微博入口前往原站。收藏与收藏夹仅存本地。"
        )
        lb.setObjectName("gHint")
        lb.setWordWrap(True)
        self.v.addWidget(lb)

    # ---------- 网络（daemon 线程 + 整数/文本 Signal） ----------
    def _spawn(self, fn, args=()):
        self._threads = [t for t in self._threads if t.is_alive()][-30:]
        t = threading.Thread(target=fn, args=args, daemon=True)
        self._threads.append(t)
        t.start()

    def _fetch_official(self):
        try:
            items = fetch_official_wallpapers()
            self.pool_ready.emit(items, "")
        except Exception as e:
            self.pool_ready.emit([], str(e))

    def _fetch_image(self, card_id: int, url: str):
        try:
            req = Request(url, headers={"User-Agent": _UA, "Referer": "https://www.jx3box.com/"})
            with urlopen(req, timeout=8) as r:
                data = r.read()
        except Exception:
            return
        if not self._closed:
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

    # ---------- 动态筛选 ----------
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
            pool = [x for x in pool if self._school in (x.get("tags") or extract_tags(x))
                    or self._school in str(x.get("school") or "")]
        if self._subject != "全部":
            pool = [x for x in pool if self._subject in (x.get("tags") or extract_tags(x))]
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
        mode, self._folder_edit_mode = self._folder_edit_mode, ""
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
        if self._folder in ("全部", "") or len(self._fav.get("folders") or []) <= 1:
            return
        folders = self._fav["folders"]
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
        self._fav["items"] = [x for x in (self._fav.get("items") or [])
                              if str(x.get("id")) != str(item.get("id"))]
        gallery_store.save_favorites(self._fav)
        self.load()

    # ---------- 加载与展示 ----------
    def refresh(self):
        if self._source == "favorites":
            self.load()
            return
        if self._source not in ("all", "official"):
            self._link_variant = (self._link_variant + 1) % 3
            self._clear_cards()
            self._render_platform_entries(self._source)
            self.lbl_status.setText("已刷新 · 已切换原站搜索方向")
            return
        batch = self._take_batch(self._filtered_pool())
        self._clear_cards()
        if batch:
            self._render_items(batch)
            self.lbl_status.setText(f"已换一批 · 本批 {len(batch)} 张 / 共 {len(self._pool)} 张官方壁纸")
        self._spawn(self._fetch_official)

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
        if self._source not in ("all", "official"):
            self.lbl_status.setText("")
            self._render_platform_entries(self._source)
            return
        if not self._pool:
            self._pool = load_snapshot()
        self._sync_subject_bar()
        batch = self._take_batch(self._filtered_pool())
        if batch:
            self._render_items(batch)
            self.lbl_status.setText(f"魔盒官方壁纸 · 本批 {len(batch)} 张 / 共 {len(self._pool)} 张，正在同步最新…")
        else:
            self.lbl_status.setText("当前筛选下暂无官方壁纸，试试切换门派/题材或去平台入口看同人图。")
        self._spawn(self._fetch_official)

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

    def _on_pool(self, items: list, err: str):
        if items:
            merged = {str(x.get("id")): x for x in self._pool}
            for x in items:
                merged[str(x["id"])] = x
            self._pool = list(merged.values())
        self._sync_subject_bar()
        if self._source not in ("all", "official"):
            return
        self._clear_cards()
        batch = self._take_batch(self._filtered_pool())
        if not batch:
            self.lbl_status.setText("当前筛选下暂无官方壁纸" + (f"（同步失败：{str(err)[:60]}）" if err else ""))
            return
        self._render_items(batch)
        self.lbl_status.setText(f"魔盒官方壁纸 · 本批 {len(batch)} 张 / 共 {len(self._pool)} 张"
                                + (f"（刷新失败，显示本地快照：{str(err)[:40]}）" if err else ""))

    def _render_items(self, items: list[dict], fav_mode: bool = False):
        self._seq += 1
        # 不传 parent：FlowLayout 会被加入 self.v，重复挂父级会造成 Qt 随机崩溃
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
            cid = self._card_seq
            self._live_cards[cid] = card
            self._cards.append(card)
            flow.addWidget(card)
            img_url = str(item.get("image") or "")
            if img_url:
                self._spawn(self._fetch_image, (cid, img_url))

    def _render_platform_entries(self, source: str):
        label = dict(SOURCES).get(source, source)
        kw = f"剑网3 {self._school}" if self._school != "全部" else "剑网3 同人"
        if self._subject != "全部":
            kw += " " + self._subject
        kw += ["", " 壁纸", " 插画"][self._link_variant]
        urls = {
            "bilibili": [
                ("同人插画", "https://search.bilibili.com/all?" + urllib.parse.urlencode({"keyword": kw + " 同人 插画"})),
                ("门派壁纸", "https://search.bilibili.com/all?" + urllib.parse.urlencode({"keyword": kw + " 壁纸"})),
                ("手书/绘画过程", "https://search.bilibili.com/all?" + urllib.parse.urlencode({"keyword": kw + " 手书 绘画"})),
            ],
            "xiaohongshu": [
                ("门派美图", "https://www.xiaohongshu.com/search_result?" + urllib.parse.urlencode({"keyword": kw + " 美图"})),
                ("同人画作", "https://www.xiaohongshu.com/search_result?" + urllib.parse.urlencode({"keyword": kw + " 同人"})),
                ("壁纸/头像", "https://www.xiaohongshu.com/search_result?" + urllib.parse.urlencode({"keyword": kw + " 壁纸"})),
            ],
            "weibo": [
                ("画师作品", "https://s.weibo.com/weibo?" + urllib.parse.urlencode({"q": kw + " 同人 画师"})),
                ("门派美图", "https://s.weibo.com/weibo?" + urllib.parse.urlencode({"q": kw + " 壁纸"})),
                ("超话精选", "https://s.weibo.com/weibo?" + urllib.parse.urlencode({"q": "#剑网3# " + self._school})),
            ],
        }
        tip = QLabel(
            f"{label} 限制第三方直接拉取原图，这里不抓取图片、也不代填画师署名；"
            "点下方入口前往原站查看画师作品并下载原图，版权归原作者所有。"
        )
        tip.setObjectName("gHint")
        tip.setWordWrap(True)
        self.v.addWidget(tip)
        flow = FlowLayout(margin=2, spacing=10)
        for name, url in urls.get(source, []):
            flow.addWidget(_LinkCard(label, name, kw, url, self.host))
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
