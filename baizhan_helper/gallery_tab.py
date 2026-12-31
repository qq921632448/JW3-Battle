# -*- coding: utf-8 -*-
"""江湖图集 TAB：按门派 / 题材 / 来源浏览公开作品，仅展示出处与小图，原图跳转原站下载。

- 魔盒：公开 CMS 接口带 author / post_title / post_banner / ID；只拉小图缩略，点击卡片/链接打开原帖；
- B站 / 小红书 / 微博：限制第三方免登录取原图，提供按门派生成的原站搜索入口，不伪造作者；
- 刷新作品：多关键词 + 多页取池并去重，排除本次已展示的条目，保证每次点击都换一批；
- 网络请求使用 daemon 线程 + Qt Signal 回主线程，兼容 Python 3.7 旧版 PySide6。
"""
from __future__ import annotations

import json
import random
import threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PySide6.QtCore import Qt, QSize, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import ui_style
from .chips import ChipBar, FlowLayout

SOURCES = [("jx3box", "魔盒"), ("bilibili", "B站"), ("xiaohongshu", "小红书"), ("weibo", "微博")]
SUBJECTS = [("all", "全部"), ("group", "群像")]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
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
QScrollArea { background:transparent; border:0; }
QWidget#gHost { background:transparent; }
""" + ui_style.COMMON_QSS


class _LinkCard(QFrame):
    """平台搜索入口卡片：点击打开原站搜索页。"""

    def __init__(self, label: str, name: str, kw: str, url: str, parent=None):
        super().__init__(parent)
        self.url = url
        self.setObjectName("gCard")
        self.setFixedSize(286, 150)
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
    """作品卡：小图 + 标题 + 出处/作者 + 明确的『查看原图/原帖下载』跳转入口。"""

    def __init__(self, item: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("gCard")
        self.item = item
        self.setFixedWidth(286)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        self.img = QLabel("载入中…")
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setFixedSize(270, 158)
        self.img.setStyleSheet(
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
        v.addLayout(row)

        go = QLabel("查看原图 / 前往原帖下载 ↗")
        go.setObjectName("gOpen")
        go.setToolTip("点击跳转原站原帖，原图与下载请见原作者发布页")
        v.addWidget(go)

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
    batch_ready = Signal(list, str)       # (作品列表, 统计说明)
    image_ready = Signal(object, bytes)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("galRoot")
        self.setStyleSheet(_CSS)
        self._school = "全部"
        self._subject = "all"
        self._source = "jx3box"
        self._pool: list[dict] = []
        self._shown: set[str] = set()
        self._closed = False
        self._threads: list[threading.Thread] = []
        self._cards: list[_WorkCard] = []
        self._old_layouts: list = []
        self._link_variant = 0
        self._seq = 0
        self._status = None
        self.batch_ready.connect(self._on_batch)
        self.image_ready.connect(self._on_image_data)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 8)
        root.setSpacing(8)

        head = QFrame()
        head.setObjectName("gHead")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(6)
        t = QLabel("江湖图集 · 按门派 / 群像欣赏作品")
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
        self.subject_bar = ChipBar(on_pick=self._on_subject, spacing=4, single_row=True)
        self.subject_bar.set_items(SUBJECTS, current=self._subject)
        r2.addWidget(self.subject_bar)
        r2.addStretch(1)
        hl.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setSpacing(8)
        r3.addWidget(QLabel("来源"))
        self.source_bar = ChipBar(on_pick=self._on_source, spacing=4, single_row=True)
        self.source_bar.set_items([(k, lab) for k, lab in SOURCES], current=self._source)
        r3.addWidget(self.source_bar)
        btn = QPushButton("↻ 刷新作品")
        btn.setObjectName("gRefresh")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.refresh)
        r3.addWidget(btn)
        r3.addStretch(1)
        hl.addLayout(r3)
        root.addWidget(head)

        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("gHint")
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

    def _render_notice(self):
        lb = QLabel(
            "这里仅显示各平台公开出处与小图预览；原图请点击卡片前往原作者发布页查看/下载。"
            "画师与版权归原作者所有，本工具不代表取得授权。"
        )
        lb.setObjectName("gHint")
        lb.setWordWrap(True)
        self.v.addWidget(lb)

    # ---------- 网络（daemon 线程 + Signal 回主线程） ----------
    def _spawn(self, fn, args):
        self._threads = [t for t in self._threads if t.is_alive()][-30:]
        t = threading.Thread(target=fn, args=args, daemon=True)
        self._threads.append(t)
        t.start()

    def _fetch_pool(self, urls: list[str]):
        items, seen_ids = [], set()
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
                if not banner.startswith("http") or pid in seen_ids:
                    continue
                seen_ids.add(pid)
                items.append({
                    "id": pid,
                    "title": str(x.get("post_title") or "魔盒作品"),
                    "author": str(x.get("author") or x.get("post_author") or "未标注"),
                    "image": banner,
                    "url": f"https://www.jx3box.com/post/{pid}",
                    "source_label": "魔盒",
                })
        if not self._closed:
            self.batch_ready.emit(items, "")

    def _fetch_image(self, card, url: str):
        try:
            req = Request(url, headers={"User-Agent": _UA, "Referer": "https://www.jx3box.com/"})
            with urlopen(req, timeout=10) as r:
                data = r.read()
        except Exception:
            return
        if not self._closed:
            self.image_ready.emit(card, data)

    def _on_image_data(self, card, data: bytes):
        try:
            pm = QPixmap()
            if card is not None and pm.loadFromData(data):
                card.set_pixmap(pm)
        except RuntimeError:
            pass

    # ---------- 筛选与刷新 ----------
    def _on_school(self, val):
        self._school = str(val)
        self._pool, self._shown = [], set()
        self.load()

    def _on_subject(self, val):
        self._subject = str(val)
        self._pool, self._shown = [], set()
        self.load()

    def _on_source(self, val):
        self._source = str(val)
        self._pool, self._shown = [], set()
        self.load()

    def refresh(self):
        """换一批：优先从已取 pools 中排除已展示项；取尽则重新联网抓取并洗牌。"""
        if self._source != "jx3box":
            self._link_variant = (self._link_variant + 1) % 3
            self._clear_cards()
            self._render_platform_entries()
            self.lbl_status.setText("已刷新 · 已切换原站搜索方向")
            return
        batch = self._take_batch()
        if batch:
            self._render_items(batch)
            self.lbl_status.setText(f"已换一批 · 本批 {len(batch)} 张（累计展示 {len(self._shown)} 张）")
            return
        self.load()

    def _keywords(self) -> list[str]:
        if self._subject == "group":
            # 群像：不限单门派，聚合全门派/剧情/综合配图
            kws = ["剑网3", "全门派", "门派", "群像", "剧情"]
            if self._school != "全部":
                kws.insert(0, self._school)
            return kws
        if self._school != "全部":
            return [self._school, f"剑网3 {self._school}", f"{self._school} 壁纸", f"{self._school} 攻略"]
        return ["剑网3", "门派", "壁纸", "同人"]

    def _urls(self) -> list[str]:
        kws = self._keywords()
        urls = []
        for i, kw in enumerate(kws[:3]):
            pages = (1, 2) if i == 0 else (1,)
            for pg in pages:
                urls.append("https://cms.jx3box.com/api/cms/posts?"
                            + urlencode({"search": kw, "per": 50, "page": pg}))
        return urls

    def load(self):
        self._clear_cards()
        if self._source != "jx3box":
            self.lbl_status.setText("")
            self._render_platform_entries()
            return
        if self._pool:
            batch = self._take_batch()
            if batch:
                self._render_items(batch)
                self.lbl_status.setText(f"本批 {len(batch)} 张（累计展示 {len(self._shown)} 张）")
                return
        self.lbl_status.setText("正在从魔盒获取公开作品…")
        self._spawn(self._fetch_pool, (self._urls(),))

    def _take_batch(self) -> list[dict]:
        fresh = [x for x in self._pool if x["id"] not in self._shown]
        if not fresh and self._pool:
            # 池子取尽：清空已展示记录后洗牌重来，仍保证和上一批不同
            self._shown = set()
            fresh = list(self._pool)
        random.shuffle(fresh)
        batch = fresh[:9]
        for x in batch:
            self._shown.add(x["id"])
        return batch

    def _on_batch(self, items: list, err: str):
        self._pool = list(items)
        random.shuffle(self._pool)
        batch = self._take_batch()
        if not batch:
            self.lbl_status.setText("暂时没有获取到魔盒配图，可点「刷新作品」重试")
            self._render_local_fallback()
            return
        tag = "群像/综合" if self._subject == "group" else (self._school if self._school != "全部" else "全部")
        self.lbl_status.setText(f"{tag} · 本批 {len(batch)} 张 / 共 {len(self._pool)} 张（点击卡片跳转原站看原图）")
        self._render_items(batch)

    def _render_items(self, items: list[dict]):
        self._seq += 1
        flow = FlowLayout(self.host, margin=2, spacing=10)
        self.v.addLayout(flow)
        self.v.addStretch(1)
        for item in items:
            card = _WorkCard(item, self.host)
            self._cards.append(card)
            flow.addWidget(card)
            # 只请求压缩小图，不下载/缓存原图
            img_url = item["image"]
            if "x-oss-process" not in img_url:
                img_url += "?x-oss-process=image/resize,w_360"
            self._spawn(self._fetch_image, (card, img_url))

    def _render_platform_entries(self):
        label = dict(SOURCES)[self._source]
        kw = f"剑网3 {self._school}" if self._school != "全部" else "剑网3 同人"
        if self._subject == "group":
            kw += " 群像"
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
        flow = FlowLayout(self.host, margin=2, spacing=10)
        for name, url in urls.get(self._source, []):
            flow.addWidget(_LinkCard(label, name, kw, url, self.host))
        self.v.addLayout(flow)
        self.v.addStretch(1)

    def _render_local_fallback(self):
        imgs = sorted((ui_style.UI_DIR).glob("*.jpg")) + sorted((ui_style.UI_DIR).glob("*.png"))
        if not imgs:
            return
        flow = FlowLayout(self.host, margin=2, spacing=10)
        for p in imgs[:6]:
            if "_bg_" in p.name:
                continue
            item = {"title": p.stem, "author": "本地素材（魔盒配图）", "image": "",
                    "url": "", "source_label": "本地"}
            card = _WorkCard(item, self.host)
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
