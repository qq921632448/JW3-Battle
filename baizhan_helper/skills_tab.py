"""技能列表 TAB v2：带技能图标、清晰分组筛选、多账号技能重数、按当前层数对应阶数评估。

- 数据：data/skills_full.yaml（魔盒同步，167 招，含 icon 字段与重数数值）
- 图标：data/skill_icons/{icon}.png（tools/fetch_jx3box.py 下载）
- 账号：data/accounts.yaml（每个账号单独保存 技能重数 / 携带 / 精耐；界面里直接改）
- 阶数：选了层数后 阶数 = (层数-1)//10+1，本阶建议最低重数来自 config.yaml prep.min_chong_by_tier
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QHBoxLayout, QHeaderView, QSizePolicy, QInputDialog, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from . import jingnai
from . import weekly as W
from .recommender import COLOR_HEX, required_chong

DATA = W.DATA
SKILLS_FULL = DATA / "skills_full.yaml"
ICON_DIR = DATA / "skill_icons"

COLOR_ORDER = {"红": 1, "黄": 2, "蓝": 3, "紫": 4, "绿": 5, "黑": 6, "无": 7}
COLOR_BG = {
    "红": "#b3261e", "黄": "#c9a227", "蓝": "#1f5fbf", "紫": "#6d3ab8",
    "绿": "#2f8f46", "黑": "#333846", "无": "#5a6474",
}
COLOR_FG = {"黄": "#111111", "绿": "#ffffff", "红": "#ffffff", "蓝": "#ffffff",
            "紫": "#ffffff", "黑": "#ffffff", "无": "#ffffff"}
# 深色底上「未选中」胶囊 / 表格文字用的亮色（避免黄、黑在深色背景上看不见）
COLOR_TEXT = {"红": "#ff7b72", "黄": "#ffd75e", "蓝": "#6ea8ff", "紫": "#c08cff",
              "绿": "#56d073", "黑": "#cfd8e6", "无": "#aab4c3"}

_CSS = """
QFrame#filterBar { background:#151a23; border:1px solid #262e3d; border-radius:8px; }
QLabel#fLabel { color:#8b95a5; font-size:12px; }
QLabel#fSep { color:#2f3848; }
QPushButton#chip { background:#1b2029; border:1px solid #2a3342; border-radius:12px;
                   padding:3px 8px; color:#c3cad6; font-size:12px; min-height:18px; }
QPushButton#chip:hover { border-color:#4c7dff; }
QPushButton#chip:checked { font-weight:700; }
QPushButton#accBtn { background:#1f2735; border:1px solid #33405a; border-radius:6px;
                     padding:4px 10px; color:#d6dbe3; }
QPushButton#accBtn:hover { background:#2a3548; }
QPushButton#carryBtn { background:#1f2735; border:1px solid #3a465e; border-radius:6px;
                       padding:4px 12px; color:#d6dbe3; font-size:12px; min-height:20px; }
QPushButton#carryBtn:hover { background:#2a3548; }
QPushButton#carryBtn[carried="true"] { background:#3a2f12; border:1px solid #c9a227; color:#ffd166; font-weight:700; }
QPushButton#favBtn { background:#1f2735; border:1px solid #3a465e; border-radius:6px;
                     padding:4px 12px; color:#d6dbe3; font-size:12px; min-height:20px; }
QPushButton#favBtn:hover { background:#2a3548; }
QPushButton#favBtn[faved="true"] { background:#33260f; border:1px solid #d9a441; color:#ffd166; font-weight:700; }
QFrame#statBar { background:#141b26; border:1px solid #263044; border-radius:8px; }
QLabel#statText { color:#cfd8e6; font-size:12px; }
QComboBox, QLineEdit, QSpinBox { background:#171b24; border:1px solid #2a3342; border-radius:5px;
                                  padding:4px 8px; color:#e6e9ef; min-height:20px; }
QComboBox QAbstractItemView { background:#171b24; color:#e6e9ef; border:1px solid #2a3040;
                              selection-background-color:#243044; outline:0; }
QTableWidget { background:#171b24; alternate-background-color:#1b2029; border:1px solid #2a3040;
               color:#e6e9ef; gridline-color:#202634; }
QTableWidget::item:selected { background:#223550; color:#ffffff; }
QTableWidget::item:hover { background:#1e2836; }
QHeaderView::section { background:#1f2530; color:#9aa4b2; border:0; padding:6px 8px; font-weight:700; }
QFrame#detailBox { background:#141924; border:1px solid #2a3040; border-radius:8px; }
QScrollArea { background:transparent; border:0; }
QLabel#tierInfo { color:#9fb3d1; font-size:12px; }
"""
from . import ui_style
from . import ui_style as _ui_style
_CSS = _CSS + _ui_style.COMMON_QSS + """
QWidget { background:#0d1118; }
QFrame#filterBar { background:#121826; border:1px solid #222c40; border-radius:10px; }
QTableWidget { background:#121826; alternate-background-color:#151d2c; border:1px solid #222c40;
               border-radius:10px; color:#e8edf5; gridline-color:#1e2739; }
QHeaderView::section { background:#182132; color:#8b98ad; border:0; padding:5px 8px; font-weight:700; }
QTableWidget::item:selected { background:#22344f; color:#ffffff; }
QPushButton#accBtn, QPushButton#carryBtn, QPushButton#favBtn { background:#1a2436; border:1px solid #2f3e58; border-radius:8px; padding:4px 10px; color:#dce7ff; }
QPushButton#accBtn:hover, QPushButton#carryBtn:hover, QPushButton#favBtn:hover { background:#243350; border-color:#6ea8ff; }
QFrame#detailBox { background:#121826; border:1px solid #222c40; border-radius:12px; }
QFrame#statBar { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #142033, stop:1 #111825); border:1px solid #24324a; border-radius:10px; }
"""

# 弹窗（精耐详情 / 识别结果）统一深色主题，避免白底浅字看不清
_DIALOG_QSS = """
QDialog { background:#12151c; }
QLabel { color:#d6dbe3; font-size:13px; }
QTextBrowser { background:#12151c; border:1px solid #263044; border-radius:8px; color:#d6dbe3; }
QTableWidget { background:#171b24; alternate-background-color:#1b2029; border:1px solid #2a3040;
               color:#e6e9ef; gridline-color:#202634; }
QTableWidget::item { color:#e6e9ef; }
QHeaderView::section { background:#1f2530; color:#9aa4b2; border:0; padding:5px 8px; font-weight:700; }
QPushButton { background:#1f2735; border:1px solid #33405a; border-radius:6px; padding:5px 14px; color:#e6e9ef; }
QPushButton:hover { background:#2a3548; }
QPushButton#primary { background:#2b5fd9; border:1px solid #4c7dff; color:#ffffff; font-weight:700; }
"""


def load_full_skills() -> list[dict]:
    if not SKILLS_FULL.exists():
        return []
    try:
        data = yaml.safe_load(SKILLS_FULL.read_text(encoding="utf-8")) or {}
    except Exception as e:
        print("[skills] 读取 skills_full.yaml 失败:", e)
        return []
    return data.get("skills") or []


def color_chip(color: str) -> str:
    bg = COLOR_BG.get(color, "#5a6474")
    fg = COLOR_FG.get(color, "#ffffff")
    return (f'<span style="background-color:{bg};color:{fg};font-weight:700;">'
            f'&nbsp;{html.escape(color)}&nbsp;</span>')


_NUM_RE = re.compile(r"\[([0-9./]+)\]")


def render_desc(desc: str, chong: int = 0) -> str:
    """把 [a/b/c...] 按当前重数高亮显示；其余数值灰显。"""
    desc = (desc or "").replace("\\n", "\n")
    out, pos = [], 0
    for m in _NUM_RE.finditer(desc):
        out.append(html.escape(desc[pos:m.start()]))
        vals = m.group(1).split("/")
        seg = []
        for i, v in enumerate(vals):
            if chong and i == chong - 1:
                seg.append(f'<span style="color:#ffd166;font-weight:700;">{v}</span>')
            else:
                seg.append(f'<span style="color:#8b95a5;">{v}</span>')
        out.append("[" + "/".join(seg) + "]")
        pos = m.end()
    out.append(html.escape(desc[pos:]))
    return "".join(out).replace("\n", "<br>")


class ChipGroup:
    """一组互斥的胶囊按钮（颜色 / 占用 / 调息 / 只看）。"""

    def __init__(self, items, current=None, on_change=None, palette=None, plain=None,
                 text_palette=None):
        self.items = list(items)                 # [(value, label), ...]
        self.value = None
        self.on_change = on_change
        self.palette = palette or {}             # value -> (bg, fg)（选中时）
        self.text_palette = text_palette or {}   # value -> 未选中时的文字颜色（深色底上可读）
        self.plain = plain or ("#2d4a7a", "#ffffff")   # 普通项选中颜色
        self.buttons: dict = {}
        for val, text in self.items:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self.set_value(v, notify=True))
            self.buttons[val] = b
        self.set_value(current if current in self.buttons else self.items[0][0], notify=False)

    def _style(self, val, checked: bool):
        b = self.buttons[val]
        if checked:
            bg, fg = self.palette.get(val, self.plain)
            ui_style.set_qss(b, 
                f"QPushButton#chip{{background:{bg};border:1px solid {bg};border-radius:12px;"
                f"padding:3px 8px;color:{fg};font-weight:700;font-size:12px;min-height:18px;}}"
            )
        else:
            txt = self.text_palette.get(val, "#c3cad6")
            ui_style.set_qss(b, 
                f"QPushButton#chip{{background:#1b2029;border:1px solid #2a3342;border-radius:12px;"
                f"padding:3px 8px;color:{txt};font-size:12px;min-height:18px;}}"
                "QPushButton#chip:hover{border-color:#4c7dff;}"
            )

    def set_value(self, val, notify: bool = False):
        self.value = val
        for v, b in self.buttons.items():
            b.setChecked(v == val)
            self._style(v, v == val)
        if notify and self.on_change:
            self.on_change()

    def widgets(self) -> list:
        return [self.buttons[v] for v, _ in self.items]


class SkillsTab(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.skills = load_full_skills()
        self.rows: list[dict] = []
        self._loading = False
        self._icons: dict[int, QIcon] = {}
        self._cur_name: str | None = None

        ui_style.set_qss(self, _CSS)
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 8, 6, 6)
        root.setSpacing(8)

        # ===== 顶栏：账号 + 阶数信息 =====
        top = QHBoxLayout()
        top.setSpacing(6)
        lbl_acc = QLabel("账号")
        lbl_acc.setObjectName("fLabel")
        top.addWidget(lbl_acc)
        self.cb_account = QComboBox()
        self.cb_account.setMinimumWidth(130)
        self.cb_account.setToolTip("多账号：每个账号单独保存自己的技能重数和携带，切换不影响其他账号")
        top.addWidget(self.cb_account)
        self.btn_acc_new = QPushButton("＋ 新建账号")
        self.btn_acc_rename = QPushButton("重命名")
        self.btn_acc_del = QPushButton("删除")
        for b in (self.btn_acc_new, self.btn_acc_rename, self.btn_acc_del):
            b.setObjectName("accBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            top.addWidget(b)
        self.btn_reload = QPushButton("↻ 刷新")
        self.btn_reload.setObjectName("accBtn")
        self.btn_reload.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reload.setToolTip("重新读取账号/技能数据和游戏截图：游戏开着时点「识别技能截图」可把当前技能重数导入")
        top.addWidget(self.btn_reload)
        self.btn_import = QPushButton("📷 识别技能截图")
        self.btn_import.setObjectName("accBtn")
        self.btn_import.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_import.setToolTip("只读识别：选一张百战技能面板截图（或剪贴板图片），自动识别技能与重数并导入当前账号；识别结果可核对/修改后再应用")
        top.addWidget(self.btn_import)
        top.addSpacing(10)
        self.lbl_tier = QLabel("")
        self.lbl_tier.setObjectName("tierInfo")
        self.lbl_tier.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.lbl_tier.setMinimumWidth(170)
        top.addWidget(self.lbl_tier)
        top.addStretch(1)
        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("tierInfo")
        self.lbl_count.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.lbl_count.setMinimumWidth(120)
        self.lbl_count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.lbl_count)
        root.addLayout(top)

        # ===== 精耐 / 通本 / 目标 统计条 =====
        sbar = QFrame()
        sbar.setObjectName("statBar")
        sh = QHBoxLayout(sbar)
        sh.setContentsMargins(10, 5, 8, 5)
        sh.setSpacing(8)
        self.lbl_stat = QLabel("")
        self.lbl_stat.setObjectName("statText")
        self.lbl_stat.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_stat.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sh.addWidget(self.lbl_stat, 1)
        self.btn_stat = QPushButton("精耐详情 / 提升建议 ▸")
        self.btn_stat.setObjectName("accBtn")
        self.btn_stat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stat.setToolTip("按当前技能重数估算精神/耐力上限、与 110/120/130 层目标的差距、通本需求，以及优先升哪些首领的精耐收益最高")
        sh.addWidget(self.btn_stat)
        root.addWidget(sbar)

        # ===== 筛选区（两行，分组清晰） =====
        bar = QFrame()
        bar.setObjectName("filterBar")
        bl = QVBoxLayout(bar)
        bl.setContentsMargins(12, 8, 12, 8)
        bl.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row1.addWidget(self._flabel("颜色"))
        self.g_color = ChipGroup(
            [("全部", "全部"), ("红", "红"), ("黄", "黄"), ("蓝", "蓝"), ("紫", "紫"),
             ("绿", "绿"), ("黑", "黑"), ("无", "无")],
            current="全部", on_change=self.refilter,
            palette={c: (COLOR_BG[c], COLOR_FG[c]) for c in COLOR_BG},
            text_palette=COLOR_TEXT,
            plain=("#3b5a8a", "#ffffff"),
        )
        for b in self.g_color.widgets():
            row1.addWidget(b)
        row1.addSpacing(6)
        row1.addWidget(self._sep())
        row1.addSpacing(6)
        row1.addWidget(self._flabel("占用"))
        self.g_cost = ChipGroup(
            [("全部", "全部"), ("1", "1星"), ("2", "2星"), ("3", "3星")],
            current="全部", on_change=self.refilter,
        )
        for b in self.g_cost.widgets():
            row1.addWidget(b)
        row1.addSpacing(6)
        row1.addWidget(self._sep())
        row1.addSpacing(6)
        row1.addWidget(self._flabel("调息"))
        self.g_cd = ChipGroup(
            [("全部", "全部"), ("0", "无"), ("10", "10s"), ("30", "30s"),
             ("60", "60s"), ("other", "其他")],
            current="全部", on_change=self.refilter,
        )
        for b in self.g_cd.widgets():
            row1.addWidget(b)
        row1.addStretch(1)
        bl.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        row2.addWidget(self._flabel("效果"))
        self.cb_type = QComboBox()
        self.cb_type.setMinimumWidth(132)
        self.cb_type.addItem("全部效果", "")
        for t in ("伤害", "精神打击", "耐力打击", "伤害增益", "打断", "驱散敌方增益",
                  "驱散友军减益", "恢复精神", "恢复耐力", "控制", "生存", "召唤", "解除控制", "其他"):
            self.cb_type.addItem(t, t)
        row2.addWidget(self.cb_type)
        row2.addSpacing(8)
        row2.addWidget(self._flabel("首领"))
        self.cb_boss = QComboBox()
        self.cb_boss.setMinimumWidth(132)
        row2.addWidget(self.cb_boss)
        row2.addSpacing(8)
        row2.addWidget(self._flabel("范围"))
        self.g_scope = ChipGroup(
            [("fav", "★ 常用"), ("all", "全部技能")],
            current="fav", on_change=self.refilter,
            palette={"fav": ("#8a6a1c", "#ffffff"), "all": ("#3b5a8a", "#ffffff")},
        )
        for b in self.g_scope.widgets():
            row2.addWidget(b)
        row2.addSpacing(8)
        row2.addWidget(self._flabel("只看"))
        self.g_learn = ChipGroup(
            [("all", "全部"), ("learned", "已学"), ("carry", "已携带")],
            current="all", on_change=self.refilter,
        )
        for b in self.g_learn.widgets():
            row2.addWidget(b)
        row2.addSpacing(8)
        self.edit_search = QLineEdit()
        self.edit_search.setPlaceholderText("搜索技能名 / 首领 / 效果 / 说明 …")
        self.edit_search.setMinimumWidth(150)
        self.edit_search.setClearButtonEnabled(True)
        row2.addWidget(self.edit_search, 1)
        self.btn_reset = QPushButton("重置筛选")
        self.btn_reset.setObjectName("accBtn")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        row2.addWidget(self.btn_reset)
        bl.addLayout(row2)
        root.addWidget(bar)

        # ===== 主体：左表格 + 右详情 =====
        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split, 1)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["技能", "首领", "占用", "破绽", "调息", "效果", "我的重数"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(30, 30))
        self.table.setMouseTracking(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setColumnWidth(0, 214)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 56)
        self.table.setColumnWidth(3, 48)
        self.table.setColumnWidth(4, 62)
        self.table.setColumnWidth(6, 92)
        split.addWidget(self.table)

        # 右侧详情：头部（图标用 QLabel 位图显示，避免富文本 <img> 在部分环境下丢失）+ 正文滚动
        detail_box = QFrame()
        detail_box.setObjectName("detailBox")
        detail_box.setMinimumWidth(300)
        dl = QVBoxLayout(detail_box)
        dl.setContentsMargins(10, 10, 10, 10)
        dl.setSpacing(6)

        head_row = QHBoxLayout()
        head_row.setSpacing(10)
        self.lbl_icon = QLabel()
        self.lbl_icon.setFixedSize(58, 58)
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head_row.addWidget(self.lbl_icon, 0, Qt.AlignmentFlag.AlignTop)
        self.lbl_head = QLabel("")
        self.lbl_head.setWordWrap(True)
        self.lbl_head.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_head.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.lbl_head.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        head_row.addWidget(self.lbl_head, 1)
        dl.addLayout(head_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.TextFormat.RichText)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        ui_style.set_qss(self.detail, "color:#d6dbe3; background:transparent;")
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.scroll.setWidget(self.detail)
        dl.addWidget(self.scroll, 1)

        # 我的设置：重数 + 携带（用按钮，携带状态一眼能看出）
        edit_row = QHBoxLayout()
        edit_row.setSpacing(6)
        self.lbl_edit = QLabel("我的重数")
        self.lbl_edit.setObjectName("fLabel")
        edit_row.addWidget(self.lbl_edit)
        self.spin_chong = QSpinBox()
        self.spin_chong.setRange(0, 13)
        self.spin_chong.setSuffix(" 重")
        self.spin_chong.setSpecialValueText("未学")
        self.spin_chong.setFixedWidth(78)
        self.spin_chong.setToolTip("改这里就是改当前账号的重数，自动保存到 data/accounts.yaml")
        edit_row.addWidget(self.spin_chong)
        self.btn_fav = QPushButton("☆ 收藏")
        self.btn_fav.setObjectName("favBtn")
        self.btn_fav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fav.setToolTip("收藏到「★ 常用」筛选（只影响本工具显示，不影响游戏）")
        edit_row.addWidget(self.btn_fav)
        self.btn_carry = QPushButton("☆ 设为携带")
        self.btn_carry.setObjectName("carryBtn")
        self.btn_carry.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_carry.setToolTip("每个账号最多携带 3 个技能；点击切换是否携带，立即写入 data/accounts.yaml")
        edit_row.addWidget(self.btn_carry)
        edit_row.addStretch(1)
        dl.addLayout(edit_row)
        split.addWidget(detail_box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([760, 380])

        # ===== 信号 =====
        self.cb_account.currentIndexChanged.connect(self._on_account_changed)
        self.btn_acc_new.clicked.connect(self._on_account_new)
        self.btn_acc_rename.clicked.connect(self._on_account_rename)
        self.btn_acc_del.clicked.connect(self._on_account_delete)
        self.cb_type.currentIndexChanged.connect(self.refilter)
        self.cb_boss.currentIndexChanged.connect(self.refilter)
        self.edit_search.textChanged.connect(self.refilter)
        self.btn_reset.clicked.connect(self._reset_filters)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        self.spin_chong.valueChanged.connect(self._on_chong_edited)
        self.btn_carry.clicked.connect(self._on_carry_clicked)
        self.btn_fav.clicked.connect(self._on_fav_clicked)
        self.btn_reload.clicked.connect(self._on_reload)
        self.btn_import.clicked.connect(self._on_import_clicked)
        self.btn_stat.clicked.connect(self._on_stat_detail)

        self._fill_bosses()
        self._fill_accounts()
        self.refilter()

    # ---------- 小工具 ----------
    @staticmethod
    def _flabel(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("fLabel")
        return lb

    @staticmethod
    def _sep() -> QLabel:
        lb = QLabel("｜")
        lb.setObjectName("fSep")
        return lb

    def _icon_for(self, s: dict):
        """技能图标（按 IconID 缓存）。"""
        iid = int(s.get("icon") or 0)
        if not iid:
            return None
        if iid in self._icons:
            ic = self._icons[iid]
            return ic if not ic.isNull() else None
        p = ICON_DIR / f"{iid}.png"
        ic = QIcon(str(p)) if p.exists() else QIcon()
        self._icons[iid] = ic
        return ic if not ic.isNull() else None

    def _icon_path(self, s: dict) -> str:
        iid = int(s.get("icon") or 0)
        if iid and (ICON_DIR / f"{iid}.png").exists():
            return (ICON_DIR / f"{iid}.png").as_uri()
        return ""

    # ---------- 数据 ----------
    def _fill_bosses(self):
        srcs = sorted({s.get("source", "") for s in self.skills if s.get("source")})
        self.cb_boss.blockSignals(True)
        self.cb_boss.clear()
        self.cb_boss.addItem("全部首领", "")
        for s in srcs:
            self.cb_boss.addItem(s, s)
        self.cb_boss.blockSignals(False)

    def _fill_accounts(self):
        acc = getattr(self.app, "accounts", None)
        names = acc.names() if acc else []
        active = acc.active if acc else ""
        self.cb_account.blockSignals(True)
        self.cb_account.clear()
        for n in names:
            self.cb_account.addItem(n, n)
        idx = self.cb_account.findData(active)
        if idx >= 0:
            self.cb_account.setCurrentIndex(idx)
        self.cb_account.blockSignals(False)

    def _mine(self) -> dict:
        return dict(getattr(self.app.profile, "skills", {}) or {})

    def _carry(self) -> list:
        return list(getattr(self.app.profile, "carry", []) or [])

    def _tier_ctx(self) -> tuple[int, int, int | None]:
        """(阶数, 本阶建议最低重数, 当前层数)。阶数由层数自动算。"""
        a = self.app
        tier = int(a._tier()) if hasattr(a, "_tier") else 9
        rules = ((a.cfg.get("prep") or {}) if hasattr(a, "cfg") else {}).get("min_chong_by_tier")
        req = int(required_chong(tier, rules))
        fl = getattr(a, "floor", None)
        return tier, req, (int(fl) if fl else None)

    def refresh(self):
        """外部数据（账号切换 / 重数改动 / 层数变化）后刷新。"""
        a = self.app
        mine = self._mine()
        tier, req, level = self._tier_ctx()
        if level:
            manual = bool(getattr(a, "tier_is_manual", lambda: False)())
            self.lbl_tier.setText(
                f'<b style="color:#ffffff;">{level}层</b> · '
                f'<b style="color:#7fd1ff;">{tier}阶</b> · 建议≥{req}重'
                + ('<span style="color:#ffd166;"> · 手调</span>' if manual else '')
            )
            self.lbl_tier.setToolTip("阶数默认随层数自动（1-10层=1阶…121-130层=13阶）；可在「备战」页顶栏直接改阶数")
        else:
            manual = bool(getattr(a, "tier_is_manual", lambda: False)())
            self.lbl_tier.setText(f'当前阶数：<b style="color:#7fd1ff;">{tier}阶</b> · 建议 ≥{req}重'
                                  + ('<span style="color:#ffd166;"> · 手调</span>' if manual else ''))
        self._fill_accounts()

        cur_name = self._cur_name
        self._loading = True
        self.table.setRowCount(len(self.rows))
        for i, s in enumerate(self.rows):
            self._fill_row(i, s, mine, tier, req)
        self._loading = False
        learned = sum(1 for s in self.skills if int(mine.get(s["name"], 0) or 0) > 0)
        self.lbl_count.setText(f"{len(self.rows)}/{len(self.skills)} · 已学 {learned}")
        self._update_stat_bar(mine)
        self._sync_selection(cur_name)

    def _favs(self) -> list:
        fav = getattr(self.app, "favorites", None)
        return list(getattr(fav, "items", []) or [])

    def _update_stat_bar(self, mine: dict | None = None):
        mine = self._mine() if mine is None else mine
        try:
            res = jingnai.compute(mine)
        except Exception as e:
            self.lbl_stat.setText(f'<span style="color:#ff9f6b;">精耐计算失败：{html.escape(str(e))}</span>')
            return
        sp, st = res["spirit"], res["stamina"]
        tgt = res["targets"][0]
        t_ok = next((t for t in res["targets"] if t["ok"]), None)
        if t_ok:
            gap = f'<span style="color:#7ee787;">已达标 {t_ok["label"]}（{t_ok["need"]:,}）</span>'
        else:
            gap = (f'<span style="color:#9fb3d1;">距 {tgt["label"]}({tgt["need"]:,}) 精差 '
                   f'<b style="color:#ff9f6b;">{tgt["spirit_gap"]:,.0f}</b> / 耐差 '
                   f'<b style="color:#ff9f6b;">{tgt["stamina_gap"]:,.0f}</b></span>')
        self.lbl_stat.setText(
            f'<span style="color:#8b95a5;">当前估算</span> '
            f'<b style="color:#7fd1ff;">精神 {sp:,.0f}</b> / <b style="color:#7fd1ff;">耐力 {st:,.0f}</b>　'
            f'{gap}　'
            f'<span style="color:#8b95a5;">通本(升11重)需</span> <b style="color:#ffd166;">{res["book"]}</b> 本　'
            f'<span style="color:#8b95a5;">已学</span> {res["learned"]} 个'
        )
        tip = ["按当前技能重数估算（公式同社区工具 cyan77/baizhan-skill，部分为推算值）"]
        for t in res["targets"]:
            if t["ok"]:
                tip.append(f'✓ {t["label"]}：目标 {t["need"]:,} 已达标')
            else:
                tip.append(f'{t["label"]}：目标 {t["need"]:,}，精差 {t["spirit_gap"]:,.0f}，耐差 {t["stamina_gap"]:,.0f}')
        if res["collection"]["detail"]:
            tip.append("收集奖励：" + "；".join(res["collection"]["detail"]))
        self.lbl_stat.setToolTip("\n".join(tip))

    def _fill_row(self, i, s, mine, tier, req):
        chong = int(mine.get(s["name"], 0) or 0)
        name = s["name"]
        carry = self._carry()
        carry_mark = name in carry

        fav_mark = name in self._favs()
        it = QTableWidgetItem(name + ("  ★携带" if carry_mark else "") + ("" if fav_mark else ""))
        ic = self._icon_for(s)
        if ic is not None:
            it.setIcon(ic)
        if carry_mark:
            it.setForeground(QColor("#ffd166"))
        elif chong:
            it.setForeground(QColor("#e6e9ef"))
        else:
            it.setForeground(QColor("#9aa4b2"))
        it.setToolTip((s.get("short") or s["name"]) + (f"　★ 当前携带" if carry_mark else ""))
        self.table.setItem(i, 0, it)

        it_src = QTableWidgetItem(s.get("source", ""))
        it_src.setForeground(QColor("#b8c2d0"))
        self.table.setItem(i, 1, it_src)

        cost = int(s.get("cost", 1) or 1)
        it_c = QTableWidgetItem("●" * cost)
        it_c.setForeground(QColor("#7fd1ff"))
        it_c.setToolTip(f"占用 {cost} 星")
        self.table.setItem(i, 2, it_c)

        col = s.get("color", "无")
        it_col = QTableWidgetItem(col)
        it_col.setForeground(QColor(COLOR_TEXT.get(col, "#9aa4b2")))
        it_col.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(i, 3, it_col)

        cd = int(s.get("cd", 0) or 0)
        self.table.setItem(i, 4, QTableWidgetItem(f"{cd}秒" if cd else "无调息"))

        it_t = QTableWidgetItem(" / ".join(s.get("types") or []))
        it_t.setForeground(QColor("#c3cad6"))
        self.table.setItem(i, 5, it_t)

        if chong <= 0:
            txt, col_hex, tip = "未学", "#6f7a8a", "该账号未学习此技能"
        elif chong >= req:
            txt, col_hex, tip = f"{chong}重 ✓", "#7ee787", f"{tier}阶建议 ≥{req}重，已达标"
        else:
            txt, col_hex, tip = f"{chong}重 ⚠", "#ff9f6b", f"{tier}阶建议 ≥{req}重，还差 {req - chong} 重"
        it_me = QTableWidgetItem(txt)
        it_me.setForeground(QColor(col_hex))
        it_me.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        it_me.setToolTip(tip + "\n双击可直接修改重数")
        self.table.setItem(i, 6, it_me)
        self.table.setRowHeight(i, 38)

    def refilter(self):
        c = self.g_color.value
        boss = self.cb_boss.currentData() or ""
        cost = self.g_cost.value
        cd = self.g_cd.value
        typ = self.cb_type.currentData()
        q = self.edit_search.text().strip().lower()
        mine = self._mine()
        carry = set(self._carry())
        sel = self.g_learn.value
        scope = getattr(self, "g_scope", None).value if getattr(self, "g_scope", None) is not None else "all"
        favs = set(self._favs())
        out = []
        for s in self.skills:
            # 范围：常用（收藏）/ 全部；搜索时自动跨范围查找，避免找不到
            if scope == "fav" and not q and s["name"] not in favs:
                continue
            if c != "全部" and s.get("color") != c:
                continue
            if boss and s.get("source") != boss:
                continue
            if cost != "全部" and str(int(s.get("cost", 1) or 1)) != cost:
                continue
            if cd != "全部":
                v = int(s.get("cd", 0) or 0)
                if cd == "other":
                    if v in (0, 10, 30, 60):
                        continue
                elif v != int(cd):
                    continue
            if typ and typ not in (s.get("types") or []):
                continue
            if q:
                hay = " ".join([s["name"], s.get("source") or "", " ".join(s.get("types") or []),
                                s.get("short") or "", s.get("desc") or ""]).lower()
                if q not in hay:
                    continue
            if sel == "learned" and int(mine.get(s["name"], 0) or 0) <= 0:
                continue
            if sel == "carry" and s["name"] not in carry:
                continue
            out.append(s)
        out.sort(key=lambda s: (COLOR_ORDER.get(s.get("color"), 9), -int(s.get("cd", 0)), s["name"]))
        self.rows = out
        self.refresh()

    def _reset_filters(self):
        self._loading = True
        self.g_color.set_value("全部")
        self.g_cost.set_value("全部")
        self.g_cd.set_value("全部")
        self.g_learn.set_value("all")
        if getattr(self, "g_scope", None) is not None:
            self.g_scope.set_value("fav")
        self.cb_type.setCurrentIndex(0)
        self.cb_boss.setCurrentIndex(0)
        self.edit_search.clear()
        self._loading = False
        self.refilter()

    def _sync_selection(self, name: str | None = None):
        if not self.rows:
            self._cur_name = None
            self.lbl_icon.clear()
            self.lbl_head.setText("")
            self.detail.setText('<div style="color:#8b95a5;padding:6px;">没有符合条件的技能，试试点「重置筛选」。</div>')
            self._set_edit_enabled(False)
            return
        row = -1
        if name:
            for i, s in enumerate(self.rows):
                if s["name"] == name:
                    row = i
                    break
        if row < 0:
            row = self.table.currentRow()
            if not (0 <= row < len(self.rows)):
                row = 0
        self._cur_name = self.rows[row]["name"]
        self.table.blockSignals(True)
        self.table.selectRow(row)
        self.table.blockSignals(False)
        self._show_detail(self.rows[row])

    def _set_edit_enabled(self, on: bool):
        for w in (self.spin_chong, self.btn_carry, self.btn_fav):
            w.setEnabled(on)

    def _on_select(self):
        if self._loading:
            return
        r = self.table.currentRow()
        if 0 <= r < len(self.rows):
            self._cur_name = self.rows[r]["name"]
            self._show_detail(self.rows[r])

    def select_by_name(self, name: str, switch_to_all: bool = True):
        """供其它面板跳转：定位到某技能。"""
        for i, s in enumerate(self.rows):
            if s["name"] == name:
                self._cur_name = name
                self.table.selectRow(i)
                self._show_detail(s)
                return True
        if switch_to_all:
            self._reset_filters()
            for i, s in enumerate(self.rows):
                if s["name"] == name:
                    self._cur_name = name
                    self.table.selectRow(i)
                    self._show_detail(s)
                    return True
        return False

    # ---------- 右侧详情 ----------
    def _icon_pixmap(self, s: dict):
        from PySide6.QtGui import QPixmap
        iid = int(s.get("icon") or 0)
        p = ICON_DIR / f"{iid}.png"
        if iid and p.exists():
            pm = QPixmap(str(p))
            if not pm.isNull():
                return pm.scaled(58, 58, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        return None

    def _show_detail(self, s: dict):
        name = s["name"]
        self._cur_name = name
        mine = self._mine()
        chong = int(mine.get(name, 0) or 0)
        carry = name in self._carry()
        tier, req, level = self._tier_ctx()
        acc_name = getattr(self.app.profile, "name", "自用")
        tier_name = f"{level}层 · {tier}阶" if level else f"{tier}阶"

        # 徽标：重数 + 本阶达标情况
        if chong:
            badge = (f'<span style="background-color:#16301f;color:#7ee787;font-weight:700;">'
                     f'&nbsp;{html.escape(acc_name)}：{chong} 重&nbsp;</span>')
            if chong >= req:
                ok = (f'<span style="color:#7ee787;">✓ 达到 {tier_name} 建议（≥{req} 重）</span>')
            else:
                ok = (f'<span style="color:#ff9f6b;">⚠ 低于 {tier_name} 建议（≥{req} 重，还差 {req - chong} 重）</span>')
        else:
            badge = (f'<span style="background-color:#2a3040;color:#9aa4b2;font-weight:700;">'
                     f'&nbsp;{html.escape(acc_name)}：未学习&nbsp;</span>')
            ok = f'<span style="color:#8b95a5;">{tier_name} 建议 ≥{req} 重</span>'
        if carry:
            ok += ' <span style="color:#ffd166;">★ 当前携带</span>'

        pm = self._icon_pixmap(s)
        self.lbl_icon.setPixmap(pm) if pm is not None else self.lbl_icon.clear()

        cd = int(s.get("cd", 0) or 0)
        cost = int(s.get("cost", 1) or 1)
        types = "、".join(s.get("types") or [])
        desc_html = render_desc(s.get("desc", ""), chong)

        head_html = (
            f'<div style="font-size:17px;font-weight:700;color:#ffffff;">{html.escape(name)}</div>'
            f'<div style="color:#6f7a8a;font-size:11px;margin-top:2px;">编号 {s.get("id", "")} · '
            f'掉落：{html.escape(s.get("source", "—"))}</div>'
            f'<div style="margin-top:4px;">{badge}</div>'
            f'<div style="font-size:12px;margin-top:2px;">{ok}</div>'
        )
        body_html = (
            '<div style="font-size:12px;line-height:1.8;">'
            f'<span style="color:#8b95a5;">占用：</span><span style="color:#7fd1ff;">{"●" * cost}</span>（{cost} 星）　'
            f'<span style="color:#8b95a5;">破绽：</span>{color_chip(s.get("color", "无"))}　'
            f'<span style="color:#8b95a5;">调息：</span><span style="color:#d6dbe3;">{f"{cd}秒" if cd else "无"}</span><br>'
            f'<span style="color:#8b95a5;">效果：</span><span style="color:#d6dbe3;">{html.escape(types or "—")}</span>'
            '</div>'
            '<div style="border-top:1px solid #2a3040;margin:8px 0;"></div>'
            '<div style="color:#7fd1ff;font-weight:700;font-size:13px;">技能介绍</div>'
            f'<div style="font-size:12px;color:#d6dbe3;line-height:1.65;margin-top:3px;">{desc_html}</div>'
        )
        if chong:
            body_html += ('<div style="color:#6f7a8a;font-size:11px;margin-top:6px;">'
                          '黄色数字 = 当前重数对应的数值，灰色为其他重数（1~13 重）。</div>')
        else:
            body_html += ('<div style="color:#6f7a8a;font-size:11px;margin-top:6px;">'
                          '灰色数字为 1~10 重对应数值；在下方填上重数后会自动高亮（1~13 重）。</div>')
        self.lbl_head.setText(head_html)
        self.detail.setText(body_html)

        # 编辑控件同步
        self._loading = True
        self._set_edit_enabled(True)
        self.spin_chong.setValue(chong)
        self._sync_carry_btn(carry)
        self._sync_fav_btn(name in self._favs())
        self._loading = False

    def _sync_fav_btn(self, faved: bool):
        self.btn_fav.setText("★ 已收藏" if faved else "☆ 收藏")
        self.btn_fav.setToolTip("已收藏到「★ 常用」筛选，点击取消" if faved else "点击收藏到「★ 常用」筛选（只影响本工具显示）")
        self.btn_fav.setProperty("faved", "true" if faved else "false")
        self.btn_fav.style().unpolish(self.btn_fav)
        self.btn_fav.style().polish(self.btn_fav)

    def _sync_carry_btn(self, carried: bool):
        self.btn_carry.setText("★ 携带中" if carried else "☆ 携带")
        self.btn_carry.setToolTip("当前携带中，点击取消" if carried else "设为携带（每个账号最多 3 个，立即保存）")
        self.btn_carry.setProperty("carried", "true" if carried else "false")
        self.btn_carry.style().unpolish(self.btn_carry)
        self.btn_carry.style().polish(self.btn_carry)

    # ---------- 编辑 ----------
    def _on_chong_edited(self, val: int):
        if self._loading or not self._cur_name:
            return
        name = self._cur_name
        self.app.set_skill_chong(name, int(val))
        self.refresh()

    def _on_carry_clicked(self):
        if self._loading or not self._cur_name:
            return
        name = self._cur_name
        want = name not in self._carry()
        ok, msg = self.app.set_carry(name, want)
        if not ok:
            self._loading = True
            self._sync_carry_btn(name in self._carry())
            self._loading = False
            QMessageBox.information(self, "携带提示", msg or "无法修改携带")
        else:
            self.refresh()      # 即使外面没接刷新，界面也立刻更新
    def _on_double_click(self, row: int, col: int):
        if col != 6 or not (0 <= row < len(self.rows)):
            return
        s = self.rows[row]
        cur = int(self._mine().get(s["name"], 0) or 0)
        val, ok = QInputDialog.getInt(self, f"修改重数 · {self.app.profile.name}",
                                      f"「{s['name']}」的重数（0 = 未学，1~13 重）：", cur, 0, 13, 1)
        if ok:
            self.app.set_skill_chong(s["name"], int(val))

    # ---------- 账号 ----------
    def _on_account_changed(self, idx: int):
        if self._loading or idx < 0:
            return
        name = self.cb_account.itemData(idx)
        if not name:
            return
        acc = getattr(self.app, "accounts", None)
        if acc and name != acc.active:
            self.app.switch_account(name)

    def _on_account_new(self):
        acc = getattr(self.app, "accounts", None)
        if acc is None:
            return
        name, ok = QInputDialog.getText(self, "新建账号", "角色名（建议与游戏内 ID 一致）：")
        if not ok:
            return
        name = (name or "").strip()
        if not name:
            return
        copy = QMessageBox.question(
            self, "要不要复制当前账号的数据？",
            f"新账号「{name}」是否复制当前账号「{acc.active}」的技能重数与携带？\n"
            "选“否”则是空白账号（全部未学）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        ) == QMessageBox.StandardButton.Yes
        okk, msg = self.app.add_account(name, copy_current=copy)
        if okk:
            self.refresh()
            self._on_select()
        else:
            QMessageBox.information(self, "新建失败", msg)

    def _on_account_rename(self):
        acc = getattr(self.app, "accounts", None)
        if acc is None:
            return
        name, ok = QInputDialog.getText(self, "重命名账号", "新的角色名：", text=acc.active)
        if not ok or not (name or "").strip():
            return
        okk, msg = self.app.rename_account(name.strip())
        if okk:
            self.refresh()
        else:
            QMessageBox.information(self, "重命名失败", msg)

    def _on_account_delete(self):
        acc = getattr(self.app, "accounts", None)
        if acc is None:
            return
        target = acc.active
        r = QMessageBox.question(
            self, "删除账号", f"确定删除账号「{target}」的技能记录吗？此操作不可撤销（会从 data/accounts.yaml 移除）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if r != QMessageBox.StandardButton.Yes:
            return
        okk, msg = self.app.delete_account(target)
        if okk:
            self.refresh()
        else:
            QMessageBox.information(self, "无法删除", msg)


    # ---------- 收藏 / 刷新 / 识别截图 / 精耐详情 ----------
    def _on_fav_clicked(self):
        if self._loading or not self._cur_name:
            return
        name = self._cur_name
        on = self.app.toggle_favorite(name)
        s = next((x for x in self.skills if x["name"] == name), None)
        self.refilter()
        if s is not None and not any(r["name"] == name for r in self.rows):
            # 在「★ 常用」页取消收藏后该技能会被筛掉：详情仍停留在它身上，方便再点一次收藏回来
            self._cur_name = name
            self.table.clearSelection()
            self._show_detail(s)
        else:
            self.select_by_name(name, switch_to_all=False)
        msg = f"「{name}」已{'加入' if on else '移出'}常用（收藏）"
        try:
            self.window().status(msg)
        except Exception:
            pass

    def _on_reload(self):
        """重新读取本地数据 + 账号（外部改了 yaml 或游戏截图导入后用）。"""
        self.skills = load_full_skills()
        self._icons.clear()
        try:
            jingnai.reload_meta()
        except Exception:
            pass
        try:
            self.app.reload_accounts()
        except Exception:
            pass
        self._fill_bosses()
        self._fill_accounts()
        self.refilter()
        try:
            self.window().status(f"已刷新：{len(self.skills)} 个技能 · 账号「{self.app.profile.name}」")
        except Exception:
            pass

    def _pick_image(self):
        """优先用剪贴板图片（Win+Shift+S 截完直接识别），没有则弹文件选择。"""
        cb = QApplication.clipboard()
        img = cb.image() if cb is not None else None
        if img is not None and not img.isNull():
            r = QMessageBox.question(
                self, "识别技能截图",
                "检测到剪贴板里有图片。\n是：识别剪贴板图片；否：选择图片文件。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if r == QMessageBox.StandardButton.Cancel:
                return None, "已取消"
            if r == QMessageBox.StandardButton.Yes:
                return img, ""
        path, _ = QFileDialog.getOpenFileName(self, "选择百战技能面板截图", "",
                                              "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return None, "已取消"
        return path, ""

    def _on_import_clicked(self):
        try:
            src, err = self._pick_image()
            if src is None:
                if err and err != "已取消":
                    self._msg("识别技能截图", err)
                return
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                from .skill_ocr import ocr_boxes_from_file, ocr_boxes_from_image, parse_skill_boxes
                if isinstance(src, str):
                    raw = ocr_boxes_from_file(src)
                else:
                    raw = ocr_boxes_from_image(src)
                names = [s["name"] for s in self.skills]
                found = parse_skill_boxes(raw, names)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as e:
            self._msg("识别失败", f"OCR 识别出错：{e}")
            return
        if not found:
            self._msg("没有识别到技能",
                      "没有从截图里匹配到「技能名 + 重数」。\n建议：截图只保留技能面板区域、文字清晰、不要带太多无关界面。")
            return
        self._apply_import_dialog(found)

    def _apply_import_dialog(self, found: dict):
        dlg = QDialog(self)
        dlg.setWindowTitle("识别结果 · 应用到当前账号")
        ui_style.set_qss(dlg, _DIALOG_QSS)
        dlg.resize(430, 480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"识别到 <b>{len(found)}</b> 个技能。请核对（可直接双击修改重数），"
            f"点「应用」后写入账号「{html.escape(self.app.profile.name)}」；<br>"
            "未识别到的技能保持原样不变。"
        ))
        tbl = QTableWidget(len(found), 2)
        tbl.setHorizontalHeaderLabels(["技能", "重数 (1~13)"])
        tbl.verticalHeader().setVisible(False)
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tbl.setColumnWidth(1, 110)
        cur = self._mine()
        for i, (name, lv) in enumerate(sorted(found.items(), key=lambda kv: (-kv[1], kv[0]))):
            it0 = QTableWidgetItem(name)
            it0.setFlags(it0.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it0.setToolTip(f"当前记录：{int(cur.get(name, 0) or 0)} 重 → 识别：{lv} 重")
            tbl.setItem(i, 0, it0)
            tbl.setItem(i, 1, QTableWidgetItem(str(int(lv))))
        lay.addWidget(tbl, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("应用")
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        changed = 0
        for i in range(tbl.rowCount()):
            name = tbl.item(i, 0).text()
            txt = (tbl.item(i, 1).text() if tbl.item(i, 1) else "").strip()
            try:
                lv = max(0, min(13, int(float(txt))))
            except Exception:
                continue
            if int(cur.get(name, 0) or 0) != lv:
                self.app.accounts.set_skill(name, lv)
                changed += 1
        if changed:
            self.app._after_profile_change()
            self.refresh()
            try:
                self.window().status(f"已从截图导入/更新 {changed} 个技能重数")
            except Exception:
                pass
        else:
            self._msg("识别结果", "识别到的重数与当前记录完全一致，无需修改。")

    @staticmethod
    def _msg(title: str, text: str):
        QMessageBox.information(None, title, text)

    def _on_stat_detail(self):
        mine = self._mine()
        res = jingnai.compute(mine)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"精耐详情 · {self.app.profile.name}")
        ui_style.set_qss(dlg, _DIALOG_QSS)
        dlg.resize(660, 620)
        lay = QVBoxLayout(dlg)
        html_box = QTextBrowser()
        html_box.setOpenExternalLinks(False)
        rows = [
            '<div style="font-size:15px;font-weight:700;color:#ffffff;">当前估算：精神 '
            f'<span style="color:#7fd1ff;">{res["spirit"]:,.0f}</span> / 耐力 '
            f'<span style="color:#7fd1ff;">{res["stamina"]:,.0f}</span></div>',
            '<div style="color:#8b95a5;font-size:12px;">公式：初始 10,000 + 各首领基础属性×最低重数倍率 + 招式收集奖励'
            '（参考社区工具 cyan77/baizhan-skill，3/10/20 本收集奖励部分为推算值，待实测校准）</div>',
            '<div style="margin-top:6px;color:#7fd1ff;font-weight:700;">目标与差距</div>',
        ]
        for t in res["targets"]:
            if t["ok"]:
                rows.append(f'<div style="color:#7ee787;">✓ {t["label"]}（目标 {t["need"]:,}）已达标</div>')
            else:
                rows.append(f'<div style="color:#d6dbe3;">{t["label"]}（目标 {t["need"]:,}）：'
                            f'精差 <span style="color:#ff9f6b;">{t["spirit_gap"]:,.0f}</span>，'
                            f'耐差 <span style="color:#ff9f6b;">{t["stamina_gap"]:,.0f}</span></div>')
        col = res["collection"]
        rows.append('<div style="margin-top:6px;color:#7fd1ff;font-weight:700;">招式收集奖励（已计入）</div>')
        if col["detail"]:
            rows.append('<div style="color:#d6dbe3;">' + "；".join(html.escape(x) for x in col["detail"])
                        + f'　合计 <b style="color:#7ee787;">+{col["total"]:.0f}</b> 精耐</div>')
        else:
            rows.append('<div style="color:#8b95a5;">暂无（同一重数集齐 3 个技能即可获得收集奖励）</div>')
        rows.append(f'<div style="margin-top:6px;color:#7fd1ff;font-weight:700;">通本需求：升到 11 重还需 '
                    f'<span style="color:#ffd166;">{res["book"]}</span> 本</div>'
                    '<div style="color:#8b95a5;font-size:12px;">0~8 重→9 重需 1 本；9→10 重需 2 本；10→11 重需 5 本</div>')
        rows.append('<div style="margin-top:8px;color:#7fd1ff;font-weight:700;">已提供精耐的首领（全部招式最低重数）</div>')
        got = [b for b in res["bosses"] if b["rank"] > 0]
        if got:
            for b in sorted(got, key=lambda x: -(x["spirit"] + x["stamina"])):
                rows.append(f'<div style="color:#d6dbe3;">{html.escape(b["name"])}（{html.escape(b["category"])}）'
                            f'最低 {b["rank"]} 重 → 精神 +{b["spirit"]:,.0f} / 耐力 +{b["stamina"]:,.0f}</div>')
        else:
            rows.append('<div style="color:#8b95a5;">还没有“全部技能都学过”的首领；优先按下面建议把某个首领的缺口补齐。</div>')
        sugg = jingnai.suggestions(mine, limit=12)
        rows.append('<div style="margin-top:8px;color:#7fd1ff;font-weight:700;">精耐提升建议（优先补缺口少、收益高的首领）</div>')
        if sugg:
            rows.append('<table cellspacing="0" cellpadding="3" style="font-size:12px;color:#d6dbe3;">'
                        '<tr style="color:#8b95a5;"><td>首领</td><td>最低重→目标</td><td>需补技能</td>'
                        '<td>+精神</td><td>+耐力</td></tr>')
            for s_ in sugg:
                need_txt = "、".join(f'{html.escape(n["name"])}({n["cur"]}→{n["to"]})' for n in s_["need"][:3])
                if s_["need_n"] > 3:
                    need_txt += f' 等{s_["need_n"]}个'
                rows.append(
                    f'<tr><td>{html.escape(s_["boss"])}</td><td>{s_["cur"]}→{s_["to"]} 重</td>'
                    f'<td>{need_txt}</td><td style="color:#7ee787;">+{s_["gain_spirit"]:,.0f}</td>'
                    f'<td style="color:#7ee787;">+{s_["gain_stamina"]:,.0f}</td></tr>')
            rows.append('</table>')
        else:
            rows.append('<div style="color:#8b95a5;">所有首领都已满重，无更多提升空间。</div>')
        html_box.setHtml('<div style="font-size:13px;line-height:1.6;">' + "".join(rows) + "</div>")
        lay.addWidget(html_box, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        bb.rejected.connect(dlg.reject)
        bb.accepted.connect(dlg.accept)
        lay.addWidget(bb)
        dlg.exec()
