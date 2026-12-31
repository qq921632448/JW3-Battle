# -*- coding: utf-8 -*-
"""BOSS 图鉴 TAB：普通 / 异象 / 精英 首领分组展示，点卡片切到该 BOSS 的备战页。"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QGridLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from . import jingnai
from . import ui_style

ROOT_ICONS = None
CATS = [
    ("普通", "普通首领", "#7fd1ff", "#162333"),
    ("异象", "异象首领", "#c08cff", "#241a33"),
    ("精英", "精英首领", "#ffd166", "#332a12"),
]

_CSS = """
QWidget#bossRoot { background:#0d1118; }
QLabel#btitle { color:#ffffff; font-size:19px; font-weight:800; }
QLabel#bhint { color:#8b98ad; font-size:12px; }
QLabel#secTitle { font-size:15px; font-weight:700; padding:6px 10px; border-radius:6px; }
QPushButton#bossCard { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #1a2436, stop:1 #131a27);
                       border:1px solid #263248; border-radius:11px; color:#e8edf5; padding:7px 9px;
                       text-align:left; font-size:12px; }
QPushButton#bossCard:hover { background:#1f2d44; border-color:#6ea8ff; color:#ffffff; }
"""


class BossTab(QWidget):
    boss_chosen = Signal(str)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("bossRoot")
        ui_style.set_qss(self, _CSS)
        self._cards: dict[str, QPushButton] = {}
        self._meta = jingnai.load_meta()
        self._build()

    def _icon(self, name: str):
        root = getattr(self.app, "root", None)
        if root is None:
            from pathlib import Path
            root = Path(__file__).resolve().parent.parent
        p = Path(root) / "data" / "icons" / f"{name}.png"
        return QIcon(str(p)) if p.exists() else QIcon()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)
        top = QLabel("BOSS 图鉴 · 普通 / 异象 / 精英")
        top.setObjectName("btitle")
        outer.addWidget(top)
        hint = QLabel("当前版本：130 级第一赛季（50~130 层）· 已移除旧赛季 BOSS 头像以免误导，"
                      "BOSS 形象以游戏内为准。点卡片 → 切到「备战」页查看机制图解、破绽轴与打法；"
                      "数值为基础精耐（用于估算玩家精耐上限）。")
        hint.setObjectName("bhint")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        ui_style.set_qss(host, "background:transparent;")
        v = QVBoxLayout(host)
        v.setContentsMargins(2, 2, 2, 12)
        v.setSpacing(10)
        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        bosses = self._meta.get("bosses") or {}
        mech = getattr(self.app, "mechanics", {}) or {}
        for cat, title, fg, bg in CATS:
            names = [n for n, b in bosses.items()
                     if (b.get("category") or "普通") == cat and n not in ("无精耐提升技能",)]
            if not names:
                continue
            head = QLabel(f"{title}　·　{len(names)} 个")
            head.setObjectName("secTitle")
            ui_style.set_qss(head, f"QLabel#secTitle{{color:{fg};background:{bg};}}")
            v.addWidget(head)
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            for i, name in enumerate(names):
                b = bosses[name]
                card = QPushButton(self._card_text(name, b, mech))
                card.setObjectName("bossCard")
                card.setCursor(Qt.CursorShape.PointingHandCursor)
                card.setIcon(self._icon(name))
                card.setIconSize(QSize(38, 38))
                card.setMinimumHeight(62)
                card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                tips = b.get("tips") or []
                tip = [f"{name}（{title}）",
                       f"基础精耐：精神 {float(b.get('spirit') or 0):.0f} / 耐力 {float(b.get('stamina') or 0):.0f}",
                       f"机制 {len(mech.get(name) or [])} 条 · 招式 {len(b.get('skills') or [])} 个",
                       "点击查看该 BOSS 的备战页（机制动图 / 破绽 / 打法）"]
                if tips:
                    tip.append("打法要点：\n" + "\n".join(tips[:3]))
                card.setToolTip("\n".join(tip))
                card.clicked.connect(lambda _=False, n=name: self._on_click(n))
                self._cards[name] = card
                grid.addWidget(card, i // 4, i % 4)
            for c in range(4):
                grid.setColumnStretch(c, 1)
            v.addLayout(grid)

        # 当前赛季已退场的旧首领，单独列出，不混在正式 BOSS 里
        cur_names = set((getattr(self.app, "weekly", None) or {}).get("bosses") or {})
        retired = [n for n in bosses if cur_names and n not in cur_names and n != "无精耐提升技能"]
        if retired:
            head = QLabel(f"旧赛季已退场（仅作资料参考）　·　{len(retired)} 个")
            head.setObjectName("secTitle")
            ui_style.set_qss(head, "QLabel#secTitle{color:#8b95a5;background:#1b2029;}")
            v.addWidget(head)
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            for i, name in enumerate(retired):
                card = QPushButton(self._card_text(name, bosses[name], mech))
                card.setObjectName("bossCard")
                card.setCursor(Qt.CursorShape.PointingHandCursor)
                card.setMinimumHeight(52)
                card.setToolTip("旧赛季首领，当前版本已退场；仅提供历史机制资料参考")
                card.clicked.connect(lambda _=False, n=name: self._on_click(n))
                self._cards[name] = card
                grid.addWidget(card, i // 4, i % 4)
            for c in range(4):
                grid.setColumnStretch(c, 1)
            v.addLayout(grid)
        v.addStretch(1)

    def _card_text(self, name: str, b: dict, mech: dict) -> str:
        sp, st = float(b.get("spirit") or 0), float(b.get("stamina") or 0)
        n = len(mech.get(name) or [])
        extra = []
        fl = getattr(self.app, "floor_info", None)
        if fl and fl.get("boss") == name and fl.get("level"):
            extra.append(f"本周 {int(fl['level'])} 层")
        line2 = f"精{sp:.0f}·耐{st:.0f} · 机制{n}" if (sp or st or n) else "暂无精耐/机制数据"
        if extra:
            line2 += " · " + extra[0]
        return f"{name}\n{line2}"

    def _on_click(self, name: str):
        app = self.app
        try:
            ok = app.select_boss(name)
        except Exception:
            ok = False
        if ok:
            self.boss_chosen.emit(name)


class BossPickerDialog(QDialog):
    """备战页点 BOSS 时弹出的图鉴选择框（普通/异象/精英分组）。"""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.picked: str | None = None
        self.setWindowTitle("BOSS 图鉴 · 选择 BOSS")
        self.setModal(True)
        ui_style.set_qss(self, "QDialog { background:#12151c; }")
        scr = QApplication.primaryScreen() if "QApplication" in globals() else None
        self.resize(1040, 740)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.tab = BossTab(app)
        self.tab.boss_chosen.connect(self._on_pick)
        lay.addWidget(self.tab)

    def _on_pick(self, name: str):
        self.picked = name
        self.accept()
