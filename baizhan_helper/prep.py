"""开怪前备战窗口：队伍技能检查、推荐携带、成员技能编辑、BOSS 机制俯视动图。"""
from __future__ import annotations

import html
from urllib.parse import quote

from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QColor, QPainter, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QHBoxLayout, QHeaderView, QLabel,
    QFrame, QListWidget, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStyleOptionComboBox,
    QStylePainter, QStyledItemDelegate, QStyle, QTabWidget, QTableWidget, QTableWidgetItem,
    QTextBrowser, QVBoxLayout, QWidget,
)

from . import guides as G
from . import weekly as W
from .diagram import MechanicCanvas
from .floorpicker import FloorPickerDialog
from .mechanics import TYPE_INFO
from .recommender import COLOR_HEX
from .routes import VERDICT_COLOR
from .skills_tab import SkillsTab
from .boss_tab import BossPickerDialog
from .character_tab import CharacterTab
from .gallery_tab import GalleryTab
from .chips import ChipBar, MechGrid
from . import ui_style
from .settings_dialog import SettingsDialog
from .sheets import BottomProgress, LoadingOverlay, Sheet
from .team import parse_team_text

_CSS = """
QWidget#prepRoot { background:#0d1118; color:#e8edf5; font-family:"Microsoft YaHei"; font-size:13px; }
QLabel { color:#d6dbe3; }
QLabel#title { font-size:18px; font-weight:700; color:#ffffff; }
QLabel#sec { color:#9fc4ff; font-weight:700; font-size:13px; margin-top:4px; }
QLabel#hint { color:#8b98ad; font-size:12px; }
QTabWidget::pane { border:0; background:transparent; top:0px; }
QTabBar::tab { background:transparent; color:#8b98ad; padding:7px 16px; border:1px solid transparent;
               border-radius:9px; margin-right:4px; font-size:13px; }
QTabBar::tab:hover { color:#dce7ff; background:#141c2b; }
QTabBar::tab:selected { background:#1b2942; color:#ffffff; font-weight:700; border:1px solid #2f4a75; }
QPushButton#pick { background:#243044; border:1px solid #4c7dff; border-radius:6px; padding:5px 14px;
                   color:#ffffff; font-weight:700; }
QPushButton#pick:hover { background:#2d3d57; }
QTableWidget { background:#121826; alternate-background-color:#151d2c; gridline-color:#1e2739;
               border:1px solid #222c40; border-radius:10px; color:#e8edf5; }
QTableWidget::item { padding:2px 4px; }
QHeaderView::section { background:#182132; color:#8b98ad; border:0; padding:5px 8px; font-weight:700; }
QListWidget { background:#171b24; border:1px solid #2a3040; color:#e6e9ef; }
QListWidget::item { padding:5px 6px; }
QListWidget::item:selected { background:#243044; color:#ffffff; }
QPushButton { background:#1a2436; border:1px solid #2f3e58; border-radius:8px; padding:5px 12px; color:#dce7ff; }
QPushButton:hover { background:#243350; border-color:#6ea8ff; color:#ffffff; }
QComboBox, QSpinBox { background:#171b24; border:1px solid #2a3040; padding:3px 8px; border-radius:4px; color:#e6e9ef; }
QSpinBox:disabled { color:#6f7a8a; }
QSpinBox#tierSpin { font-weight:700; color:#ffffff; min-width:46px; }
QSpinBox#tierSpin[manual="true"] { color:#ffd166; border-color:#c9a227; }
QComboBox QAbstractItemView { background:#171b24; color:#e6e9ef; border:1px solid #2a3040;
                              selection-background-color:#243044; outline:0; }
QTextBrowser#routeInfo { background:#171b24; border:1px solid #2a3040; color:#e6e9ef; }
QLabel#status { color:#7f8ba3; font-size:12px; }
QScrollArea { background:transparent; border:0; }
QWidget#rightHost { background:transparent; }
""" + ui_style.COMMON_QSS + """
QFrame#heroBar { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #182640, stop:0.55 #141c2c, stop:1 #101622);
                 border:1px solid #283854; border-radius:12px; }
QLabel#title { font-size:19px; font-weight:800; color:#ffffff; }
QLabel#subTitle { color:#8b98ad; font-size:11px; }
QFrame#ctlBar { background:#121826; border:1px solid #222c40; border-radius:12px; }
QLabel#fLabel { color:#8b98ad; font-size:12px; font-weight:700; }
QPushButton#heroBtn { background:#1a2538; border:1px solid #324666; border-radius:9px; padding:6px 12px;
                      color:#dce7ff; font-size:12px; font-weight:600; }
QPushButton#heroBtn:hover { background:#24344f; border-color:#6ea8ff; color:#ffffff; }
QTextBrowser#routeInfo { background:#121826; border:1px solid #222c40; border-radius:10px; padding:4px; }
QFrame#canvasBox { background:#0f131c; border:1px solid #222c40; border-radius:10px; }
QFrame#mechInfo { background:#121826; border:1px solid #222c40; border-radius:10px; }
QScrollArea#rightBox { background:transparent; border:0; }
QWidget#subPage { background:transparent; }
QTabWidget#subTabs::pane { border:0; background:transparent; }
QTabWidget#subTabs QTabBar::tab { padding:6px 18px; font-size:13px; font-weight:600; }
QFrame#phaseBox { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #141f33, stop:1 #111826);
                  border:1px solid #24334d; border-radius:10px; }
QFrame#creditBox { background:#111826; border:1px solid #222c40; border-radius:10px; }
"""


class RouteDelegate(QStyledItemDelegate):
    """打法下拉：名称 + 「你：xx」+「队伍：xx」分段着色。

    颜色：绿=满足 / 黄=差一点 / 橙=勉强可用 / 红=不够。
    队友数据（OCR / 剪贴板 / 手动）一更新，下拉里的「队伍」段和颜色会跟着变。
    """

    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        return QSize(max(sz.width(), 420), max(sz.height(), 26))

    def paint(self, painter: QPainter, option, index):
        d = index.data(Qt.ItemDataRole.UserRole + 1)
        if not isinstance(d, dict):
            super().paint(painter, option, index)
            return
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.fillRect(option.rect, QColor("#243044"))
        elif hover:
            painter.fillRect(option.rect, QColor("#1d2431"))
        rect = option.rect.adjusted(7, 0, -7, 0)
        fm = option.fontMetrics
        x = rect.left()
        y = rect.top() + (rect.height() + fm.ascent() - fm.descent()) // 2
        label = d.get("label", "")
        painter.setPen(QColor("#ffffff") if selected else QColor("#e6e9ef"))
        painter.drawText(x, y, label)
        x += fm.horizontalAdvance(label) + 14
        for seg in d.get("segs", []):
            txt = seg.get("text", "")
            painter.setPen(QColor(seg.get("color", "#9aa4b2")))
            painter.drawText(x, y, txt)
            x += fm.horizontalAdvance(txt) + 12
        painter.restore()


class RouteCombo(QComboBox):
    """打法下拉：关闭状态自己画当前项，这样「你/队伍」两段也能带颜色。

    QComboBox 关闭时用样式纯文本画当前项、不走 delegate，所以这里重写 paintEvent。
    """

    def paintEvent(self, event):
        painter = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        opt.currentText = ""
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        idx = self.currentIndex()
        d = self.itemData(idx, Qt.ItemDataRole.UserRole + 1)
        if not isinstance(d, dict):
            return
        rect = self.rect().adjusted(9, 0, -26, 0)
        painter.setClipRect(rect)
        fm = self.fontMetrics()
        x = rect.left()
        y = rect.top() + (rect.height() + fm.ascent() - fm.descent()) // 2
        label = d.get("label", "")
        painter.setPen(QColor("#e6e9ef"))
        painter.drawText(x, y, label)
        x += fm.horizontalAdvance(label) + 14
        for seg in d.get("segs", []):
            txt = seg.get("text", "")
            painter.setPen(QColor(seg.get("color", "#9aa4b2")))
            painter.drawText(x, y, txt)
            x += fm.horizontalAdvance(txt) + 12


def _cell(text, color=None, bg=None, bold=False, editable=False) -> QTableWidgetItem:
    it = QTableWidgetItem(str(text))
    it.setToolTip(str(text))
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if color:
        it.setForeground(QColor(color))
    if bg:
        it.setBackground(QColor(bg))
    if bold:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    return it


def _setup_table(tbl: QTableWidget, headers, widths=None, editable=False):
    tbl.setColumnCount(len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.verticalHeader().setVisible(False)
    tbl.verticalHeader().setDefaultSectionSize(27)
    tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tbl.setAlternatingRowColors(True)
    tbl.setShowGrid(True)
    tbl.setWordWrap(False)
    tbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    tbl.setEditTriggers(
        QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        if editable else QAbstractItemView.EditTrigger.NoEditTriggers
    )
    hdr = tbl.horizontalHeader()
    hdr.setStretchLastSection(False)
    hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    widths = widths or {}
    stretch_col = widths.get("stretch")
    for i in range(len(headers)):
        if i == stretch_col:
            hdr.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        else:
            tbl.setColumnWidth(i, int(widths.get(i, 110)))


class PrepWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self._loading = False
        self.setWindowTitle("百战助手 · 开怪前检查与机制图解")
        self.setObjectName("prepRoot")
        ui_style.set_qss(self, _CSS)
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else None
        w0 = min(1180, (avail.width() - 40) if avail else 1180)
        h0 = min(840, (avail.height() - 60) if avail else 840)
        self.resize(max(960, w0), max(620, h0))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(4)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        prep_page = QWidget()
        self.tabs.addTab(prep_page, "备战 · 开怪前检查与机制")
        root = QVBoxLayout(prep_page)
        root.setContentsMargins(12, 10, 12, 8)
        root.setSpacing(6)

        # ---- 顶栏：标题 + 快捷按钮 ----
        hero = QFrame()
        hero.setObjectName("heroBar")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(14, 8, 10, 8)
        hl.setSpacing(8)
        tbox = QVBoxLayout()
        tbox.setSpacing(0)
        title = QLabel("百战助手")
        title.setObjectName("title")
        tbox.addWidget(title)
        sub = QLabel("v0.15.0 · 只读屏提示 · 不发送按键 · 开怪前检查与机制图解")
        sub.setObjectName("subTitle")
        tbox.addWidget(sub)
        hl.addLayout(tbox)
        hl.addStretch(1)
        self.btn_boss = QPushButton("秦雷 ▸")
        self.btn_boss.setObjectName("heroBtn")
        self.btn_boss.setMinimumWidth(104)
        self.btn_boss.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_boss.setToolTip("弹出 BOSS 图鉴（普通 / 异象 / 精英分组），点卡片直接切到该 BOSS 的备战页")
        hl.addWidget(self.btn_boss)
        self.btn_floor = QPushButton("本周层数 ▸")
        self.btn_floor.setObjectName("heroBtn")
        self.btn_floor.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_floor.setToolTip("弹出本周 1-130 层地图（头像 + 名字 + 精英/异变 + 词缀），点卡片直接切到该层 BOSS")
        hl.addWidget(self.btn_floor)
        self.btn_settings = QPushButton("⚙ 设置")
        self.btn_settings.setObjectName("heroBtn")
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.setToolTip("悬浮窗透明度 + 所有快捷键自定义（按键捕获、冲突检测、立即生效）")
        hl.addWidget(self.btn_settings)
        root.addWidget(hero)

        # ---- 控制条：阶数胶囊 + 打法胶囊（自动换行，无滚动条） ----
        ctl = QFrame()
        ctl.setObjectName("ctlBar")
        cv = QVBoxLayout(ctl)
        cv.setContentsMargins(12, 8, 12, 8)
        cv.setSpacing(6)
        tier_box = QWidget()
        tier_box.setObjectName("tierBox")
        r1 = QHBoxLayout(tier_box)
        r1.setContentsMargins(0, 0, 0, 0)
        r1.setSpacing(6)
        lbl_tier = QLabel("阶数")
        lbl_tier.setObjectName("fLabel")
        lbl_tier.setToolTip("精英与异象 BOSS 在不同阶数有技能变化，可切换查看；普通 BOSS 无阶数差异故隐藏")
        self.lbl_tier_cap = lbl_tier
        r1.addWidget(lbl_tier)
        self.g_tier = ChipBar(on_pick=self._on_tier_picked, spacing=4, single_row=True,
                              tip_fn=self._tier_tip)
        self.g_tier.set_items([(t, str(t)) for t in range(8, 14)], current=self.app._tier())
        r1.addWidget(self.g_tier)
        self.lbl_tier_mode = QLabel("自动")
        self.lbl_tier_mode.setObjectName("hint")
        self.lbl_tier_mode.setMinimumWidth(30)
        r1.addWidget(self.lbl_tier_mode)
        tier_hint = QLabel("")
        tier_hint.setObjectName("hint")
        self.lbl_tier_hint = tier_hint
        r1.addWidget(tier_hint)
        r1.addStretch(1)
        cv.addWidget(tier_box)
        self.tier_box = tier_box
        r2 = QHBoxLayout()
        r2.setSpacing(8)
        lbl_route = QLabel("打法")
        lbl_route.setObjectName("fLabel")
        lbl_route.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lbl_route.setContentsMargins(0, 4, 0, 0)
        r2.addWidget(lbl_route)
        self.route_bar = ChipBar(on_pick=self._on_route_picked, spacing=6)
        self.route_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.route_bar.setToolTip("一个 BOSS 多种打法：颜色随你/队友技能实时变化（绿=满足 · 黄=差一点 · 橙=勉强 · 红=不够）；悬停看详情")
        r2.addWidget(self.route_bar, 1)
        cv.addLayout(r2)
        root.addWidget(ctl)
        self.btn_capture = QPushButton("识别屏幕队伍")
        self.btn_capture.setToolTip("只读：截取 config.yaml 里 detect.team_region 区域并 OCR 枫影「百战信息」面板，只读取显示信息，不修改游戏/插件数据")
        self.btn_clip = QPushButton("剪贴板导入")
        self.btn_clip.setToolTip("如果面板/团队工具能复制出文字，直接读剪贴板")
        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setToolTip("重新计算适配、推荐携带与机制列表")

        # ---- 攻略源工具栏（动态获取 / 作者攻略包） ----
        gbar = QHBoxLayout()
        gbar.setSpacing(6)
        self.lbl_guide = QLabel("")
        self.lbl_guide.setObjectName("hint")
        # 允许被压缩（否则长文案会把整个窗口最小宽度撑大，右侧内容被挤出屏幕）
        self.lbl_guide.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_guide.setMinimumWidth(60)
        gbar.addWidget(self.lbl_guide, 1)
        self.btn_online = QPushButton("更新网络攻略")
        self.btn_online.setToolTip("从魔盒搜索 + B站搜索实时抓取「还没有内置打法」的 BOSS 攻略（后台运行，不卡界面）")
        self.btn_pack_sync = QPushButton("同步作者攻略")
        self.btn_pack_sync.setToolTip("从攻略源地址拉取作者发布的最新打法（data/guide_pack.json）；本地 data/my_routes.yaml 优先，不会被覆盖")
        self.btn_pack_url = QPushButton("设置攻略源")
        self.btn_pack_url.setToolTip("填写作者发布的 guide_pack.json 直链（或本地路径）")
        self.btn_pack_pub = QPushButton("生成攻略包")
        self.btn_pack_pub.setToolTip("作者用：把当前内置打法 + 本地自定义（data/my_routes.yaml）打包成 dist/guide_pack.json，上传到任意直链分享给别人")
        for b in (self.btn_online, self.btn_pack_sync, self.btn_pack_url, self.btn_pack_pub):
            gbar.addWidget(b)
        gbar.addSpacing(8)
        for b in (self.btn_capture, self.btn_clip, self.btn_refresh):
            gbar.addWidget(b)
        root.addLayout(gbar)

        # ---- 主体：子 TAB（① 开怪检查 / ② 打法说明 / ③ 机制与展示） ----
        self.sub_tabs = QTabWidget()
        self.sub_tabs.setObjectName("subTabs")
        root.addWidget(self.sub_tabs, 1)

        # ===== 子 TAB ①：开怪前检查（原左侧三张表，全宽显示） =====
        chk_page = QWidget()
        chk_page.setObjectName("subPage")
        cl = QVBoxLayout(chk_page)
        cl.setContentsMargins(2, 8, 2, 4)
        cl.setSpacing(4)
        sec1 = QLabel("① 开怪前检查：破绽 → 需要什么技能/重数 → 全队谁有")
        sec1.setObjectName("sec")
        cl.addWidget(sec1)
        self.tbl_check = QTableWidget()
        _setup_table(self.tbl_check, ["破绽", "触发", "需要", "达标人选（重数）", "结论"],
                     widths={0: 58, 1: 130, 2: 170, "stretch": 3, 4: 150})
        self.tbl_check.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        cl.addWidget(self.tbl_check)

        sec2 = QLabel("② 推荐携带（每人 3 格，按重数排序；对比当前携带）")
        sec2.setObjectName("sec")
        cl.addWidget(sec2)
        self.tbl_loadout = QTableWidget()
        _setup_table(self.tbl_loadout, ["成员", "推荐 1", "推荐 2", "推荐 3", "当前携带", "备注"],
                     widths={0: 70, 1: 130, 2: 130, 3: 130, 4: 170, "stretch": 5})
        self.tbl_loadout.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        cl.addWidget(self.tbl_loadout)

        sec3 = QLabel("③ 队伍成员（双击“拥有技能”列可改，格式：引燃8 黑煞9 天诛9）")
        sec3.setObjectName("sec")
        cl.addWidget(sec3)
        self.tbl_members = QTableWidget()
        _setup_table(self.tbl_members, ["成员", "精", "耐", "拥有技能", "当前携带", "来源"],
                     widths={0: 76, 1: 72, 2: 72, "stretch": 3, 4: 210, 5: 96}, editable=True)
        self.tbl_members.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        cl.addWidget(self.tbl_members)

        self.lbl_gap = QLabel("")
        self.lbl_gap.setObjectName("hint")
        self.lbl_gap.setWordWrap(True)
        cl.addWidget(self.lbl_gap)
        cl.addStretch(1)
        chk_scroll = QScrollArea()
        chk_scroll.setWidgetResizable(True)
        chk_scroll.setFrameShape(QFrame.Shape.NoFrame)
        chk_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        chk_scroll.setWidget(chk_page)
        self.sub_tabs.addTab(chk_scroll, "① 开怪检查")

        # ===== 子 TAB ②：打法说明（文本描述整块，宽屏大文档） =====
        route_page = QWidget()
        route_page.setObjectName("subPage")
        rl = QVBoxLayout(route_page)
        rl.setContentsMargins(2, 8, 2, 4)
        rl.setSpacing(8)
        self.txt_route = QTextBrowser()
        self.txt_route.setObjectName("routeInfo")
        self.txt_route.setOpenExternalLinks(True)
        self.txt_route.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        self.txt_route.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.txt_route.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.txt_route.setMinimumHeight(180)
        self.txt_route.setToolTip("打法说明 / 门槛 / 步骤 / 摘录；蓝色链接可直接点开（B站视频或魔盒攻略）")
        rl.addWidget(self.txt_route, 1)
        # 参考资料来源（单独一块，客观标注参考出处与作者，不做授权/致谢表述）
        credit_card = QFrame()
        credit_card.setObjectName("creditBox")
        crl = QVBoxLayout(credit_card)
        crl.setContentsMargins(12, 8, 12, 10)
        crl.setSpacing(4)
        crt = QLabel("📚 参考资料来源")
        crt.setObjectName("sec")
        crl.addWidget(crt)
        self.lbl_credits = QLabel("")
        self.lbl_credits.setWordWrap(True)
        self.lbl_credits.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_credits.setOpenExternalLinks(True)
        self.lbl_credits.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_credits.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        crl.addWidget(self.lbl_credits)
        rl.addWidget(credit_card)
        self.sub_tabs.addTab(route_page, "② 打法说明")

        # ===== 子 TAB ③：机制与展示（阶段 + 技能卡片 + 动图 + 文字） =====
        mech_page = QWidget()
        mech_page.setObjectName("subPage")
        ml = QVBoxLayout(mech_page)
        ml.setContentsMargins(2, 8, 2, 4)
        ml.setSpacing(6)
        # 当前阶数技能变化 / 新增技能（仅精英/异象 BOSS 显示，重点强调）
        tier_card = QFrame()
        tier_card.setObjectName("phaseBox")
        tcl = QVBoxLayout(tier_card)
        tcl.setContentsMargins(12, 6, 12, 6)
        tcl.setSpacing(2)
        self.lbl_tier_changes = QLabel("")
        self.lbl_tier_changes.setWordWrap(True)
        self.lbl_tier_changes.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_tier_changes.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_tier_changes.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        tcl.addWidget(self.lbl_tier_changes)
        ml.addWidget(tier_card)
        self.tier_change_card = tier_card

        # 阶段与技能循环：结构化分行展示（开局/随机池/循环/破绽/转阶段）
        phase_card = QFrame()
        phase_card.setObjectName("phaseBox")
        phl = QVBoxLayout(phase_card)
        phl.setContentsMargins(12, 6, 12, 6)
        phl.setSpacing(3)
        self._flow_rows = {}
        for key, cap, col in [
            ("opening", "开局必放", "#7fd1ff"),
            ("pool", "随机技能池", "#c3cad6"),
            ("cycle", "循环规则", "#ffd166"),
            ("breaks", "技能→破绽", "#7ee787"),
            ("transitions", "转阶段条件", "#ff9f6b"),
        ]:
            row = QHBoxLayout()
            row.setSpacing(8)
            lb = QLabel(cap)
            ui_style.set_qss(lb, f"QLabel{{color:{col};font-weight:700;font-size:12px;min-width:74px;}}")
            row.addWidget(lb)
            val = QLabel("")
            val.setWordWrap(True)
            val.setTextFormat(Qt.TextFormat.RichText)
            val.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            row.addWidget(val, 1)
            self._flow_rows[key] = val
            phl.addLayout(row)
        self.lbl_phases = QLabel("")
        self.lbl_phases.setWordWrap(True)
        self.lbl_phases.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_phases.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_phases.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.lbl_phases.linkActivated.connect(self._on_phase_link)
        phl.addWidget(self.lbl_phases)
        ml.addWidget(phase_card)
        self.phase_card = phase_card

        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        ml.addLayout(mrow, 1)
        # 左：机制卡片网格（可竖向滚动）
        left_col = QVBoxLayout()
        left_col.setSpacing(4)
        mrow.addLayout(left_col, 2)
        sec4 = QLabel("本打法机制（点选看动图：绿点=玩家，红点=BOSS）")
        sec4.setObjectName("sec")
        sec4.setWordWrap(True)
        self.lbl_mech_title = sec4
        left_col.addWidget(sec4)
        self.mech_scroll = QScrollArea()
        self.mech_scroll.setWidgetResizable(True)
        self.mech_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.mech_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mech_scroll.setMinimumHeight(180)
        self.mech_host = QWidget()
        self.mech_host.setObjectName("rightHost")
        mhl = QVBoxLayout(self.mech_host)
        mhl.setContentsMargins(0, 0, 4, 0)
        mhl.setSpacing(6)
        self.mech_grid = MechGrid(cols=2)
        self.mech_grid.picked.connect(self._on_mech_picked)
        mhl.addWidget(self.mech_grid)
        mhl.addStretch(1)
        self.mech_scroll.setWidget(self.mech_host)
        left_col.addWidget(self.mech_scroll, 1)
        # 右：动图 + 机制文字 + 破绽轴
        right_col = QVBoxLayout()
        right_col.setSpacing(4)
        mrow.addLayout(right_col, 3)
        cbox = QFrame()
        cbox.setObjectName("canvasBox")
        cbl = QVBoxLayout(cbox)
        cbl.setContentsMargins(4, 4, 4, 4)
        self.canvas = MechanicCanvas()
        self.canvas.setFixedHeight(232)
        self.canvas.setMinimumWidth(300)
        cbl.addWidget(self.canvas)
        right_col.addWidget(cbox)
        self.lbl_mech = QLabel("")
        self.lbl_mech.setWordWrap(True)
        self.lbl_mech.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_mech.setMinimumHeight(30)
        self.lbl_mech.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.lbl_mech.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        mbox = QFrame()
        mbox.setObjectName("mechInfo")
        mbl = QVBoxLayout(mbox)
        mbl.setContentsMargins(10, 8, 10, 8)
        mbl.addWidget(self.lbl_mech)
        right_col.addWidget(mbox)
        self.lbl_breaks = QLabel("")
        self.lbl_breaks.setWordWrap(True)
        self.lbl_breaks.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_breaks.setObjectName("hint")
        self.lbl_breaks.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right_col.addWidget(self.lbl_breaks)
        right_col.addStretch(1)
        self.sub_tabs.addTab(mech_page, "③ 机制与展示")

        self.lbl_status = QLabel("就绪：枫影面板仅只读识别（截屏 OCR / 剪贴板），不修改游戏或插件数据；改完 config 或导入队伍后点刷新")
        self.lbl_status.setObjectName("status")
        self.lbl_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_status.setMinimumWidth(80)
        root.addWidget(self.lbl_status)

        # ---- 窗口内嵌面板（Sheet）+ 加载过渡层（带底部进度百分比）：切换 BOSS/层数 不再弹独立小窗口 ----
        self.sheet = Sheet(self)
        self.loading = LoadingOverlay(self)
        self.bottom_progress = BottomProgress(self)
        self.loading.raise_()

        # ---- 第二个 TAB：角色（按角色看技能/精耐/提升建议） ----
        self.char_tab = CharacterTab(self.app)
        self._idx_char = self.tabs.addTab(self.char_tab, "角色 · 技能/精耐建议")
        self.char_tab.open_skills.connect(self._on_open_skills)

        # ---- 第三个 TAB：技能列表（可按颜色/首领/占用/调息/效果筛选） ----
        self.skills_tab = SkillsTab(self.app)
        self._idx_skills = self.tabs.addTab(self.skills_tab, "技能列表")

        # ---- 第四个 TAB：江湖图集（按门派/来源浏览公开作品，强调作者署名） ----
        self.gallery_tab = GalleryTab(self.app)
        self._idx_gallery = self.tabs.addTab(self.gallery_tab, "江湖图集")
        self._gallery_loaded = False
        self.tabs.currentChanged.connect(self._on_tab_changed)

        # ---- 信号 ----
        self.btn_boss.clicked.connect(self._on_open_boss_picker)
        self.btn_floor.clicked.connect(self._on_pick_boss)
        self.btn_settings.clicked.connect(self._on_open_settings)
        self.tbl_members.itemChanged.connect(self._on_member_edited)
        self.btn_capture.clicked.connect(self._on_capture)
        self.btn_clip.clicked.connect(self._on_clipboard)
        self.btn_refresh.clicked.connect(self._on_refresh)
        self.btn_online.clicked.connect(self._on_online_sync)
        self.btn_pack_sync.clicked.connect(self._on_pack_sync)
        self.btn_pack_url.clicked.connect(self._on_set_guide_url)
        self.btn_pack_pub.clicked.connect(self._on_publish_pack)

        self.refresh()

    # ---------- 刷新 ----------
    def status(self, text: str):
        self.lbl_status.setText(text)

    def refresh(self):
        self._loading = True
        try:
            a = self.app
            b = a.boss()
            fl = getattr(a, "floor_info", None)
            full_txt = ""
            if fl:
                lv = int(fl["level"])
                full_txt = f"{lv}层 · {b['name'] if b else '—'}"
                if fl.get("elite"):
                    full_txt += " · 精英"
                if fl.get("variant"):
                    full_txt += " · 异象"
                if fl.get("tag") or fl.get("reward"):
                    full_txt += f" · {fl.get('tag', '')} {int(fl.get('reward') or 0)}".rstrip()
                self.btn_floor.setText(f"本周 {lv}层 ▸")
            else:
                self.btn_floor.setText("本周层数 ▸")
            self.btn_floor.setToolTip("弹出本周 1-130 层地图，点击任意层卡片直接切到该层 BOSS"
                                      + (f"\n当前：{full_txt}" if full_txt else "")
                                      + "\n" + (a.weekly_status or ""))
            self.btn_boss.setText(f"{b['name'] if b else '选 BOSS'} ▸")
            self.btn_boss.setToolTip("弹出 BOSS 图鉴（普通 / 异象 / 精英分组），点卡片切换 BOSS")

            tier = int(a._tier()) if hasattr(a, "_tier") else 9
            tier = max(8, min(13, tier))
            manual = bool(getattr(a, "tier_is_manual", lambda: False)())
            self._tier_manual = manual
            applicable = a.tier_applicable()
            self.tier_box.setVisible(applicable)
            opts = a.tier_options()
            self.g_tier.set_items([(t, lab) for t, lab, _ex in opts], current=tier)
            self.lbl_tier_mode.setText("手调" if manual else "自动")
            ui_style.set_qss(self.lbl_tier_mode, "color:#ffd166;font-size:12px;font-weight:700;" if manual else "color:#8b95a5;font-size:12px;")
            self.lbl_tier_hint.setText(a.tier_delta_text(tier))
            self._render_tier_changes(tier)
            self.lbl_guide.setText(a.guide_status_text() if hasattr(a, "guide_status_text") else "")

            self._render_routes()
            self.canvas.set_names([m.name for m in a.team_members][:3])
            self._render_route_info()
            self._render_check()
            self._render_loadout()
            self._render_members()
            self._render_mechanics()
            self._render_breaks()
            self._render_flow()
            self._render_phases()
            self._render_credits()
            for tbl in (self.tbl_check, self.tbl_loadout, self.tbl_members):
                tbl.setFixedHeight(32 + max(1, tbl.rowCount()) * 27 + 4)
            if getattr(self, "skills_tab", None) is not None:
                self.skills_tab.refresh()
            if getattr(self, "char_tab", None) is not None:
                try:
                    self.char_tab.refresh()
                except Exception as e:
                    print("[char_tab] refresh:", e)
        finally:
            self._loading = False

    def _render_routes(self):
        """填充打法胶囊：★=按你技能推荐，颜色随你/队友结论变化（绿=满足 · 黄=差一点 · 橙=勉强 · 红=不够）。"""
        a = self.app
        rec = a.route_rec or {}
        routes = rec.get("routes") or []
        cur_id = a.cur_route["id"] if a.cur_route else None
        items, tips, vcols = [], {}, {}
        for r in routes:
            rid = r["id"]
            star = "★ " if r.get("is_recommended") else ""
            label = f"{star}{r['name']}"
            items.append((rid, label))
            fs, ft = r["fit_self"], r["fit_team"]
            cov = r.get("coverage") or {}
            vcols[rid] = VERDICT_COLOR.get(fs["verdict"], "#9aa4b2")
            tip = [f"{label}：你 {fs['verdict_text']}"]
            if r.get("auto"):
                tip.append("魔盒 + B站 实时搜索汇总的攻略链接（未整理文字机制/门槛）")
            if fs.get("missing"):
                tip.append("你还差：" + "；".join(fs["missing"]))
            if cov.get("items"):
                tip.append("队伍：" + ("全部门槛已满足" if cov["all_ok"]
                                      else "缺 " + "；".join(cov["missing"])))
                for nm in cov.get("members", []):
                    got = cov["by_member"].get(nm) or []
                    tip.append(f"  {nm}：" + ("、".join(got) if got else "未承担门槛"))
            elif not r.get("auto"):
                tip.append("队伍：这套打法无硬性门槛")
            tips[rid] = "\n".join(tip)

        def style_fn(val, checked):
            c = vcols.get(val, "#9aa4b2")
            if checked:
                return ("#22304a", "#ffffff", c, c)
            return ("#1b2029", "#ffffff", c, "#2a3342")

        self.route_bar._style_fn = style_fn
        self.route_bar._tip_fn = lambda rid: tips.get(rid, "")
        self.route_bar.set_items(items, current=cur_id if cur_id in dict(items) else None)
        self.route_bar.setVisible(bool(routes))

    def _render_route_info(self):
        """右侧上方：当前打法说明、门槛、个人/队伍适配、步骤、攻略来源链接。"""
        a = self.app
        rec = a.route_rec or {}
        r = a.cur_route
        if not r:
            b = a.boss()
            name = b["name"] if b else ""
            fl = getattr(a, "floor_info", None)
            extra = ""
            if fl and (fl.get("tag") or fl.get("reward") or fl.get("effect")):
                extra = (
                    '<div style="color:#ffd166;font-size:12px;">本层词缀：'
                    f'{html.escape(fl.get("effect", ""))}'
                    + (f'（{html.escape(fl.get("tag", ""))} {int(fl.get("reward") or 0)}）' if fl.get("tag") or fl.get("reward") else "")
                    + f'　{html.escape(fl.get("desc", ""))}</div>'
                )
            q = quote(name or "百战")
            links = (
                f'<div style="margin-top:6px;font-size:12px;">'
                f'<a href="https://www.jx3box.com/fb/baizhan" style="color:#7fd1ff;">[魔盒] 百战异闻录地图/首领数据</a>　'
                f'<a href="https://www.bilibili.com/search?keyword={quote("剑网3 百战 " + (name or ""))}" style="color:#7fd1ff;">[B站搜索] 剑网3 百战 {html.escape(name or "")} 打法</a><br>'
                f'<a href="https://www.jx3box.com/search?keyword={quote("百战 " + (name or ""))}" style="color:#7fd1ff;">[魔盒搜索] {html.escape(name or "")} 攻略</a>'
                f'</div>'
            )
            self.txt_route.setHtml(
                '<div style="font-size:13px;">'
                f'<div style="font-size:15px;font-weight:700;color:#ffffff;">{html.escape(name or "未选择BOSS")}'
                + (f'<span style="color:#8b95a5;font-size:12px;font-weight:400;">　{int(fl["level"])}层</span>' if fl else "")
                + '</div>'
                + extra
                + '<div style="color:#8b95a5;margin-top:6px;font-size:12px;">该 BOSS 暂无内置/网络/攻略包打法（可能不在本周 130 层地图里）。</div>'
                + '<div style="color:#8b95a5;margin-top:4px;font-size:12px;">点上方「更新网络攻略」可从魔盒 + B站自动抓取；也可以在「技能列表」TAB 里按首领筛选查看它的招式与说明。</div>'
                + links
                + '</div>'
            )
            return

        fs, ft = r["fit_self"], r["fit_team"]
        cov = r.get("coverage") or {}
        badges = []
        fl = getattr(a, "floor_info", None)
        variant_note = ""
        if fl and fl.get("boss") and a.boss() and fl["boss"] != a.boss()["name"]:
            variant_note = ('<div style="background-color:#33260f;color:#ffd166;font-size:12px;padding:2px 6px;margin:2px 0;">'
                            f'本层是「{html.escape(fl["boss"])}」，机制/打法暂沿用基础首领「{html.escape(a.boss()["name"])}」的数据，'
                            '实际以游戏内为准。</div>')
        if r.get("is_default") and not r.get("auto"):
            badges.append('<span style="background-color:#243044;color:#7fd1ff;">&nbsp;普遍打法&nbsp;</span>')
        if r.get("auto"):
            badges.append('<span style="background-color:#1b2a44;color:#7fd1ff;">&nbsp;动态获取&nbsp;</span>')
        elif r.get("is_recommended"):
            badges.append('<span style="background-color:#1f3a2a;color:#7ee787;">&nbsp;★ 推荐给你&nbsp;</span>')
        else:
            badges.append('<span style="background-color:#2a3040;color:#9aa4b2;">&nbsp;可选打法&nbsp;</span>')

        def fit_line(label, fit, detailed=True):
            col = VERDICT_COLOR.get(fit["verdict"], "#9aa4b2")
            s = (f'<span style="color:#9aa4b2;">{label}：</span>'
                 f'<span style="color:{col};font-weight:700;">{fit["verdict_text"]}</span>')
            if detailed:
                if fit["met"]:
                    s += f' <span style="color:#7ee787;">{"；".join(html.escape(x) for x in fit["met"])}</span>'
                if fit["missing"]:
                    s += f' <span style="color:#ff9f6b;">缺：{"；".join(html.escape(x) for x in fit["missing"])}</span>'
            return f'<div style="font-size:12px;">{s}</div>'

        # ---- 队伍门槛落地：哪条门槛由谁满足 ----
        team_lines = []
        if cov.get("items"):
            for it in cov["items"]:
                if it["ok"]:
                    who = "、".join(it.get("owners", [])) if it["kind"] in ("high", "min_chong") else (it["owner"] or "—")
                    team_lines.append(
                        f'<span style="color:#7ee787;">✓ {html.escape(it["text"])} → {html.escape(who)}</span>'
                    )
                else:
                    team_lines.append(
                        f'<span style="color:#ff7b72;">✗ {html.escape(it["text"])} 无人达标</span>'
                    )
            member_bits = []
            for nm in cov.get("members", []):
                got = cov["by_member"].get(nm) or []
                if got:
                    member_bits.append(
                        f'<span style="color:#d6dbe3;">{html.escape(nm)}</span>'
                        f'<span style="color:#8b95a5;">：{html.escape("、".join(got))}</span>'
                    )
                else:
                    member_bits.append(
                        f'<span style="color:#8b95a5;">{html.escape(nm)}：未承担门槛（可负责机制/奶/辅助）</span>'
                    )
            team_detail = (
                '<div style="font-size:12px;color:#8b95a5;">门槛落地（谁满足）：<br>'
                + "　".join(team_lines)
                + '</div><div style="font-size:12px;margin-top:1px;">'
                + "<br>".join(member_bits) + "</div>"
            )
        else:
            team_detail = ('<div style="font-size:12px;color:#8b95a5;">这套打法没有硬性技能门槛</div>'
                           if not r.get("auto") else "")

        # ---- 总横幅：你 + 队友是否都满足 ----
        if r.get("auto"):
            banner = ('<div style="background-color:#1b2a44;color:#9fd0ff;font-weight:700;'
                      'padding:3px 6px;margin:3px 0;">📺 网络自动攻略：没有人工整理的门槛，直接点下面「攻略来源」看视频/图文</div>')
        elif fs["verdict"] in ("fit", "ok") and (cov.get("all_ok", True) if cov.get("items") else True):
            banner = ('<div style="background-color:#16301f;color:#7ee787;font-weight:700;'
                      'padding:3px 6px;margin:3px 0;">✓ 你符合条件，队伍已覆盖这套打法的全部门槛</div>')
        elif fs["verdict"] in ("fit", "ok") and cov.get("items") and not cov.get("all_ok"):
            banner = ('<div style="background-color:#33260f;color:#ffd166;font-weight:700;'
                      'padding:3px 6px;margin:3px 0;">你符合条件；队友还差：'
                      + html.escape("；".join(cov.get("missing", [])))
                      + "</div>")
        else:
            miss = "；".join(fs.get("missing", [])) or "技能重数不足"
            banner = ('<div style="background-color:#331a1a;color:#ff9f6b;font-weight:700;'
                      'padding:3px 6px;margin:3px 0;">你还不满足：' + html.escape(miss) + "</div>")

        team_head = (f'<span style="color:#7ee787;font-weight:700;">满足</span>'
                     if cov.get("all_ok") else
                     f'<span style="color:#ff9f6b;font-weight:700;">缺 {len(cov.get("missing", []))} 项</span>'
                     if cov.get("items") else
                     '<span style="color:#9aa4b2;">无门槛</span>')

        note = ""
        if rec.get("note"):
            note = (f'<div style="color:#ffd166;font-size:12px;">提示：{html.escape(rec["note"])}</div>')

        excerpt_html = ""
        if r.get("excerpt"):
            src_line = ""
            if r.get("excerpt_url"):
                src_line = (f' <a href="{html.escape(r["excerpt_url"], quote=True)}" style="color:#7fd1ff;">'
                            f'（原文：{html.escape(r.get("excerpt_title") or "魔盒攻略")}）</a>')
            else:
                src_line = f'（{html.escape(r.get("excerpt_title") or "魔盒攻略")}）'
            body = html.escape(r["excerpt"]).replace("\n", "<br>")
            excerpt_html = (
                '<div style="margin-top:5px;background:#182130;border-left:3px solid #4c7dff;'
                'padding:5px 8px;font-size:12px;line-height:1.65;color:#cfd8e6;">'
                f'<div style="color:#7fd1ff;font-weight:700;">📖 魔盒攻略摘录{src_line}</div>'
                f'<div style="margin-top:2px;">{body}</div></div>'
            )

        steps = "".join(f"<li>{html.escape(x)}</li>" for x in (r.get("steps") or []))
        steps_html = (
            f'<div style="margin-top:4px;"><span style="color:#7fd1ff;font-weight:700;">步骤：</span>'
            f'<ol style="margin:2px 0 0 18px;padding:0;">{steps}</ol></div>' if steps else ""
        )

        src_all = list(rec.get("sources") or [])
        if r.get("source"):
            src_all.append(r["source"])
        seen = set()
        links = []
        type_label = {t: G.source_type_label(t) for t in
                      ("jx3box", "bilibili", "bilibili_search", "jx3box_search", "other")}
        for s in src_all:
            url = str(s.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            tag = type_label.get(s.get("type"), s.get("type") or "攻略")
            links.append(
                f'<a href="{html.escape(url, quote=True)}" title="{html.escape(url, quote=True)}" '
                f'style="color:#7fd1ff;">[{tag}] {html.escape(s.get("title", url))}</a>'
            )
        src_html = (
            '<div style="margin-top:4px;font-size:12px;color:#8b95a5;">攻略来源（点击打开）：<br>'
            + "<br>".join(links) + "</div>" if links else ""
        )

        if r.get("auto"):
            fit_block = ""
            need_line = '<div style="color:#8b95a5;margin-top:2px;">门槛：网络自动攻略（不设技能门槛，直接看链接）</div>'
        else:
            fit_block = (f'<div style="margin-top:2px;">{fit_line("你", fs)}'
                         f'<div style="font-size:12px;"><span style="color:#9aa4b2;">队伍：</span>{team_head}</div></div>'
                         f'{team_detail}')
            need_line = f'<div style="color:#8b95a5;margin-top:2px;">门槛：{html.escape(r.get("need_text") or "无")}</div>'

        self.txt_route.setHtml(
            f'<div style="font-size:12px;">'
            f'<div style="font-size:15px;font-weight:700;color:#ffffff;">{html.escape(r["name"])}　{" ".join(badges)}</div>'
            f'{variant_note}'
            f'{need_line}'
            f'{banner}'
            f'{note}'
            f'<div style="color:#d6dbe3;margin-top:2px;">{html.escape(r.get("summary") or "")}</div>'
            + ("" if r.get("auto") else f'<div style="color:#9aa4b2;margin-top:2px;">分工：{html.escape(r.get("team") or "—")}</div>')
            + f'{fit_block}'
            f'{excerpt_html}'
            f'{steps_html}'
            f'</div>'
        )

    def _render_tier_changes(self, tier: int):
        """强调当前阶数 BOSS 的技能变化与新增技能（仅精英/异象 BOSS）。"""
        a = self.app
        if not a.tier_applicable():
            self.tier_change_card.setVisible(False)
            return
        self.tier_change_card.setVisible(True)
        changes = a.boss_tier_changes(tier) or []
        extras = a.tier_extras(tier) or []
        extra_names = {str(e.get("name")) for e in extras}
        cat = a.boss_category()
        if not changes:
            self.lbl_tier_changes.setText(ui_style.html_css(
                f'<span style="color:#ffd166;font-weight:700;">{cat} BOSS · {tier} 阶</span>'
                '<span style="color:#8b98ad;">　本阶暂无明确阶数差异记录，技能沿用低阶。</span>'
            ))
            return
        rows = [
            f'<div><span style="color:#ffd166;font-weight:800;">{cat} BOSS · {tier} 阶技能变化</span>'
            f'<span style="color:#8b98ad;font-size:12px;">（本阶新增/变化 {len(extras)} 项，含低阶起沿用共 {len(changes)} 项；依据公开攻略整理）</span></div>'
        ]
        for e in changes[:10]:
            nm = html.escape(str(e.get("name") or ""))
            badge = html.escape(str(e.get("badge") or ""))
            detail = html.escape(str(e.get("detail") or ""))
            hi = nm in extra_names
            bcol = "#ff7b72" if badge == "本阶新增" else ("#7fd1ff" if badge == "后续改动" else "#9fb0c9")
            rows.append(
                f'<div style="margin-top:3px;line-height:1.45;">'
                f'<span style="color:{bcol};font-weight:700;font-size:11px;">[{badge}]</span> '
                f'<span style="color:{"#ffffff" if hi else "#d6dbe3"};font-weight:{"800" if hi else "600"};">{nm}</span>'
                f'<span style="color:#8b98ad;font-size:11px;">　{detail[:110]}</span></div>'
            )
        self.lbl_tier_changes.setText(ui_style.html_css("".join(rows)))

    def _render_flow(self):
        """结构化展示：开局必放 → 随机技能池 → 循环规则 → 技能对应破绽 → 转阶段条件。"""
        flow = self.app.boss_flow() or {}
        _BREAK_COL = {"白": "#f0f4ff", "黄": "#ffd166", "红": "#ff7b72",
                      "蓝": "#6ea8ff", "绿": "#7ee787", "黑": "#a78bfa", "紫": "#c08cff"}

        def chips(items, color="#c3cad6", sep=" → "):
            return sep.join(
                f'<span style="color:{color};font-weight:600;">{html.escape(str(x))}</span>'
                for x in (items or []) if x
            ) or '<span style="color:#8b98ad;">—</span>'

        self._flow_rows["opening"].setText(ui_style.html_css(chips(flow.get("opening"), "#7fd1ff")))
        self._flow_rows["pool"].setText(ui_style.html_css(chips(flow.get("pool"), "#c3cad6", " / ") + (
            f' <span style="color:#8b98ad;font-size:11px;">（共 {len(flow.get("pool") or [])} 个）</span>' if flow.get("pool") else "")))
        self._flow_rows["cycle"].setText(ui_style.html_css(chips(flow.get("cycle"), "#ffd166", "；")
                                                          if flow.get("cycle") else '<span style="color:#8b98ad;">按破绽/技能循环处理</span>'))
        br = []
        for x in (flow.get("breaks") or [])[:12]:
            marks = "".join(
                f'<span style="color:{_BREAK_COL.get(str(m)[0], "#e8edf5")};font-weight:800;">{html.escape(str(m))}</span>'
                for m in (x.get("marks") or [])
            )
            br.append(f'{html.escape(str(x.get("skill") or ""))} <b>→</b> {marks}')
        self._flow_rows["breaks"].setText(ui_style.html_css(
            "　|　".join(br) if br else '<span style="color:#8b98ad;">该 BOSS 无固定颜色等级破绽映射</span>'))
        tr = []
        for x in (flow.get("transitions") or [])[:5]:
            to = html.escape(str(x.get("to") or ""))
            cond = html.escape(str(x.get("cond") or ""))
            tr.append(f'<div style="margin:1px 0;">[<span style="color:#ffd166;">{to}</span>] {cond}</div>')
        self._flow_rows["transitions"].setText(ui_style.html_css(
            "".join(tr) if tr else '<span style="color:#8b98ad;">无明显转阶段条件（全程循环）</span>'))

    def _render_phases(self):
        """BOSS 阶段：每个阶段有哪些技能、什么条件进入下阶段（点技能名可定位到机制卡片）。"""
        a = self.app
        phases = []
        try:
            phases = a.boss_phases() or []
        except Exception as e:
            print("[prep] phases:", e)
        if not phases:
            self.lbl_phases.setText(ui_style.html_css(
                '<span style="color:#8b98ad;font-size:12px;">该 BOSS 暂无阶段数据（多为单阶段循环 BOSS，按破绽/技能循环处理）。</span>'
            ))
            return
        rows = ['<span style="color:#9fc4ff;font-weight:700;">BOSS 阶段：</span>']
        for i, ph in enumerate(phases):
            name = html.escape(str(ph.get("name") or f"第{i + 1}阶段"))
            cond = html.escape(str(ph.get("cond") or ""))
            note = html.escape(str(ph.get("note") or ""))
            skills = [str(x) for x in (ph.get("skills") or [])]
            if i > 0:
                rows.append(
                    '<div style="margin:2px 0 2px 4px;color:#ffd166;font-size:12px;">'
                    f'↓ 进入条件：{cond or "—"}</div>'
                )
            else:
                rows.append(
                    f'<div style="margin-top:3px;color:#7ee787;font-size:12px;">开场：{cond or "—"}</div>'
                )
            links = []
            for sk in skills:
                links.append(
                    f'<a href="skill:{html.escape(sk, quote=True)}" style="color:#cfe1ff;text-decoration:none;">{html.escape(sk)}</a>'
                )
            sk_html = "　".join(links) if links else '<span style="color:#8b98ad;">（无新增技能）</span>'
            rows.append(
                f'<div style="margin:1px 0 0 4px;font-size:12px;">'
                f'<span style="background:#22304a;color:#9fd0ff;font-weight:700;border-radius:5px;padding:1px 7px;">{name}</span>'
                f'　<span style="color:#d6dbe3;">技能：</span>{sk_html}'
                + (f'　<span style="color:#8b98ad;">（{note}）</span>' if note else "")
                + "</div>"
            )
        self.lbl_phases.setText(ui_style.html_css("".join(rows)))

    def _on_phase_link(self, url: str):
        if not url or not url.startswith("skill:"):
            return
        name = url[len("skill:"):]
        mechs = self.mechs_cache or []
        for i, mc in enumerate(mechs):
            if mc.get("name") == name or name in (mc.get("name") or ""):
                self._mech_idx = i
                self.mech_grid.set_current(i)
                self._show_mech(i)
                return

    def _render_credits(self):
        """参考资料来源：客观列出所参考的公开攻略/工具作者与链接，不代表取得授权。"""
        a = self.app
        parts = []
        # 当前 BOSS 打法的来源（作者信息）
        rec = a.route_rec or {}
        src_all = list(rec.get("sources") or [])
        if a.cur_route and a.cur_route.get("source"):
            src_all.append(a.cur_route["source"])
        seen = set()
        for s_ in src_all:
            url = str(s_.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            tag = G.source_type_label(s_.get("type"))
            author = str(s_.get("author") or "").strip()
            who = f'<span style="color:#ffd166;font-weight:700;">{html.escape(author)}</span>　' if author else ""
            parts.append(
                f'<div style="margin:1px 0;font-size:12px;">{who}'
                f'<a href="{html.escape(url, quote=True)}" style="color:#7fd1ff;">[{tag}] {html.escape(str(s_.get("title") or url))}</a></div>'
            )
        # 参考出处（魔盒攻略 / 参考工具 / B站视频等）
        credits = []
        try:
            credits = a.credits() or []
        except Exception:
            credits = []
        if credits:
            bits = []
            for c in credits:
                nm = html.escape(str(c.get("name") or ""))
                role = html.escape(str(c.get("role") or ""))
                url = str(c.get("url") or "")
                uid = html.escape(str(c.get("uid") or ""))
                nm_html = (f'<a href="{html.escape(url, quote=True)}" style="color:#ffd166;font-weight:700;text-decoration:none;">{nm}</a>'
                           if url else f'<span style="color:#ffd166;font-weight:700;">{nm}</span>')
                bits.append(f'<span style="white-space:nowrap;">{nm_html}'
                            + (f'<span style="color:#8b98ad;">（ID {uid}）</span>' if uid else "")
                            + f'<span style="color:#9fb0c9;"> · {role}</span></span>')
            parts.append(
                '<div style="margin-top:4px;color:#8b98ad;font-size:12px;">以下公开攻略/工具为本工具的参考来源（版权归原作者所有）：</div>'
                '<div style="font-size:12px;line-height:1.9;">' + "　".join(bits) + "</div>"
            )
        parts.append(
            '<div style="margin-top:4px;color:#8b98ad;font-size:11px;">'
            '以上内容仅作个人查阅与整理参考，未取得原作者授权，也不代表其背书；版权归原作者所有。</div>'
        )
        self.lbl_credits.setText(ui_style.html_css("".join(parts)))

    def _render_check(self):
        a = self.app
        chk = getattr(a, "team_chk", None) or {}
        rows = chk.get("rows", [])
        self.tbl_check.setRowCount(len(rows))
        for i, row in enumerate(rows):
            b = row["break"]
            color = row["color"]
            bg = COLOR_HEX.get(color, "#666666")
            fg = "#101010" if color in ("白", "黄", "绿") else "#ffffff"
            self.tbl_check.setItem(i, 0, _cell(f"{color}{row['level']}", fg, bg, bold=True))
            trig = b.get("name", "")
            if b.get("zhenyuan"):
                trig += " ★"
            self.tbl_check.setItem(i, 1, _cell(trig))
            self.tbl_check.setItem(i, 2, _cell(row["need_text"]))

            best = row.get("best")
            fusion = row.get("fusion")
            if best:
                mark = "✓" if row["status"] == "ok" else ("⚠等级不足" if not best["level_ok"] else "⚠重数偏低")
                txt = f'{best["member"]} · {best["skill"]}({best["chong"]}重) {mark}'
            elif fusion:
                txt = "团队融合: " + " + ".join(f'{p["member"]}({p["skill"]})' for p in fusion["parts"])
            else:
                txt = "— 全队无人能打"
            self.tbl_check.setItem(i, 3, _cell(txt))

            if row["status"] == "ok":
                st, stc, stbg = "✓ 达标", "#7ee787", QColor(74, 222, 128, 34)
            elif row["status"] == "weak":
                st, stc, stbg = "⚠ 只能保底/重数不足", "#ff9f6b", QColor(251, 191, 36, 34)
            else:
                st, stc, stbg = "✗ 缺口", "#ff7b72", QColor(255, 86, 86, 40)
            self.tbl_check.setItem(i, 4, _cell(st, stc, stbg, bold=True))

            tips = [f'需要：{row["need_text"]}']
            for c in row["cands"]:
                tag = "✓达标" if (c["level_ok"] and c["chong_ok"]) else ("等级不足" if not c["level_ok"] else "重数偏低")
                carry = "" if c["carry_known"] else "（未设携带，按拥有算）"
                tips.append(f'{c["member"]} · {c["skill"]}({c["chong"]}重·{c["color"]}系) {tag}{carry}')
            if fusion:
                tips.append(fusion["text"])
            if b.get("note"):
                tips.append("备注：" + b["note"])
            tip = "\n".join(tips)
            for col in range(5):
                it = self.tbl_check.item(i, col)
                if it:
                    it.setToolTip(tip)

    def _render_loadout(self):
        a = self.app
        tl = a.team_loadout or {}
        plan = tl.get("plan", [])
        req = int((getattr(a, "team_chk", None) or {}).get("req_chong", 8))
        self.tbl_loadout.setRowCount(len(plan))
        by_name = {m.name: m for m in a.team_members}
        for i, pl in enumerate(plan):
            m = by_name.get(pl["member"])
            self.tbl_loadout.setItem(i, 0, _cell(pl["member"], bold=True))
            picks = pl.get("picks", [])
            carry = m.carry_map() if m else {}
            for j in range(3):
                if j < len(picks):
                    n, c = picks[j]
                    low = c < req
                    txt = f"{n}({c}重)" + (" ⚠" if low else "")
                    self.tbl_loadout.setItem(i, 1 + j, _cell(txt, "#ff9f6b" if low else None))
                else:
                    self.tbl_loadout.setItem(i, 1 + j, _cell("—"))
            carry_txt = "、".join(f"{n}{c}" for n, c in carry.items()) or "未设置"
            self.tbl_loadout.setItem(i, 4, _cell(carry_txt, "#8b95a5" if not carry else None))
            if not carry:
                note, ncol = "未设置携带（按拥有技能检查）", "#ff9f6b"
            else:
                missing = [n for n, _ in picks if n not in carry]
                extra = [n for n in carry if n not in [p[0] for p in picks]]
                if missing:
                    note = "建议换带: " + "、".join(missing)
                    if extra:
                        note += "；可换下: " + "、".join(extra)
                    ncol = "#ff9f6b"
                else:
                    note, ncol = "✓ 已带齐", "#7ee787"
            self.tbl_loadout.setItem(i, 5, _cell(note, ncol))

    def _render_members(self):
        a = self.app
        members = a.team_members
        self.tbl_members.setRowCount(len(members))
        src = {"manual": "手动", "ocr": "枫影OCR·只读", "clipboard": "剪贴板"}
        for i, m in enumerate(members):
            self.tbl_members.setItem(i, 0, _cell(m.name, bold=True))
            self.tbl_members.setItem(i, 1, _cell(m.jing if m.jing is not None else "—"))
            self.tbl_members.setItem(i, 2, _cell(m.nai if m.nai is not None else "—"))
            txt = " ".join(f"{n}{c}" for n, c in sorted((m.skills or {}).items(), key=lambda kv: -int(kv[1] or 0)))
            self.tbl_members.setItem(i, 3, _cell(txt, editable=True))
            cm = m.carry_map()
            self.tbl_members.setItem(i, 4, _cell("、".join(f"{n}{c}" for n, c in cm.items()) or "未设置",
                                                 "#7ee787" if cm else "#8b95a5"))
            self.tbl_members.setItem(i, 5, _cell(src.get(m.source, m.source or "手动"), "#8b95a5"))
        # 成员技能/携带列在刷新后保持合理宽度
        self.tbl_members.setColumnWidth(4, 170)
        self.tbl_members.setColumnWidth(5, 86)

    def _render_mechanics(self):
        a = self.app
        b = a.boss()
        mechs = a.route_mechanics() if b else []
        cur_name = None
        if getattr(self, "_mech_idx", None) is not None and 0 <= self._mech_idx < len(self.mechs_cache or []):
            cur_name = self.mechs_cache[self._mech_idx].get("name")
        self.mechs_cache = list(mechs)
        self._loading = True
        idx = 0
        items = []
        for k, mc in enumerate(mechs):
            tl = TYPE_INFO.get(mc["type"], {}).get("label", mc["type"])
            if len(tl) > 14:
                tl = tl.split("（")[0]
            items.append((k, mc["name"], tl))
            if cur_name and mc["name"] == cur_name:
                idx = k
        self.mech_grid.set_items(items, current=idx if mechs else None)
        self._mech_idx = idx if mechs else None
        self._loading = False
        self.mech_grid.setVisible(bool(mechs))
        self.mech_scroll.setVisible(bool(mechs))
        self.canvas.setVisible(bool(mechs))
        self.lbl_mech_title.setVisible(bool(mechs))
        if mechs:
            self._show_mech(idx)
        else:
            self.canvas.set_mechanic(None)
            self.lbl_mech.setText(ui_style.html_css(
                '<div style="color:#8b95a5;">该 BOSS 暂无机制数据。可在 <b>data/mechanics.yaml</b> 的 '
                f'{html.escape(b["name"] if b else "")} 下添加，type 支持 cone/circle/rect/donut/spread/stack/'
                'raid/jump/solo_jump/interrupt/dispel/reflect/adds/heal/cart/leap/chase；'
                '也可运行 <b>tools/build_mechanics.py</b> 从魔盒攻略原文重新生成。</div>'
            ))

    def _show_mech(self, idx: int):
        a = self.app
        b = a.boss()
        mechs = a.route_mechanics() if b else []
        if not (0 <= idx < len(mechs)):
            return
        mc = dict(mechs[idx])
        if not mc.get("stance") and hasattr(a, "boss_stance"):
            mc["stance"] = a.boss_stance()
        self.canvas.set_mechanic(mc)
        type_label = TYPE_INFO.get(mc["type"], {}).get("label", mc["type"])
        cast = f'<span style="color:#ffd166;">读条 {float(mc["cast"]):g}s</span>　' if mc.get("cast") else ""
        warn = ('<div style="color:#ff9f6b;font-size:12px;margin-top:3px;">'
                '⚠ 该机制/参数来自社区资料整理，请按当前版本核对</div>') if mc.get("verify") else ""
        st = mc.get("stance") or (a.boss_stance() if hasattr(a, "boss_stance") else "")
        stance = ('<div style="color:#7ee787;font-weight:700;margin-top:3px;">'
                  f'站位：{html.escape(str(st))}</div>') if st else ""
        self.lbl_mech.setText(ui_style.html_css(
            f'<div style="font-size:15px;font-weight:700;color:#ffffff;">{html.escape(mc["name"])}'
            f'<span style="font-size:12px;font-weight:400;color:#7fd1ff;">　[{type_label}]</span>　{cast}</div>'
            f'<div style="color:#d6dbe3;margin-top:3px;">机制：{html.escape(mc["text"])}</div>'
            + (f'<div style="color:#9fb3d1;margin-top:2px;font-size:12px;">另一版攻略补充：{html.escape(mc["extra"])}</div>'
               if mc.get("extra") else "")
            + stance
            + f'<div style="color:#7ee787;margin-top:3px;">躲避：{html.escape(mc["dodge"])}</div>'
            f'{warn}'
        ))

    def _render_breaks(self):
        a = self.app
        b = a.boss()
        if not b or not b.get("breaks"):
            self.lbl_breaks.setText("")
            return
        parts = []
        for x in b["breaks"]:
            bg = COLOR_HEX.get(x["color"], "#666666")
            fg = "#101010" if x["color"] in ("白", "黄", "绿") else "#ffffff"
            t = f'{int(float(x["t"]))}s ' if x.get("t") is not None else ""
            zy = "★" if x.get("zhenyuan") else ""
            parts.append(
                f'<span style="color:#7fd1ff;">{t}</span>'
                f'<span style="background-color:{bg};color:{fg};font-weight:700;">&nbsp;{x["color"]}{x["level"]}&nbsp;</span>'
                f' {html.escape(x.get("name", ""))}{zy}'
            )
        self.lbl_breaks.setText(ui_style.html_css('<span style="color:#8b95a5;">破绽轴：</span>' + "　".join(parts)))

    # ---------- 交互 ----------
    def _run_with_loading(self, text: str, work=None, after=None, sub: str = "", close_sheet: bool = True):
        """窗口内加载过渡：显示配图 + 底部进度百分比，执行 work（切 BOSS/层数等），完成后收尾。"""
        self.loading.start(text, sub or "数据来自本地攻略库 · 只读显示，不修改游戏")
        self.loading.set_progress(28)
        QApplication.processEvents()

        def step():
            self.loading.set_progress(62)
            QApplication.processEvents()
            try:
                if work is not None:
                    work()
            except Exception as e:
                print("[prep] switch:", e)
            self.loading.set_progress(88)
            QApplication.processEvents()
            try:
                if after is not None:
                    after()
            except Exception as e:
                print("[prep] after:", e)
            if close_sheet and self.sheet.isVisible():
                self.sheet.close()
            self.loading.set_progress(100)
            self.loading.finish(220)

        QTimer.singleShot(90, step)

    def show_floor_picker(self):
        """在本窗口内嵌显示「本周层数」面板（不弹独立小窗口）。"""
        from .floorpicker import FloorPickerPanel

        panel = FloorPickerPanel(self.app, parent=self)
        panel.picked.connect(self._on_floor_picked_sheet)
        self.sheet.open("本周百战地图 · 点卡片切换层数", panel, width=1180, height=780)

    def _on_floor_picked_sheet(self, level: int):
        lv = int(level)
        self._run_with_loading(
            f"正在切换到 {lv} 层…",
            work=lambda: self.app.set_floor(lv, source="picker"),
            after=self._after_switch,
            sub="正在计算适配、推荐携带与机制图解",
        )

    def _after_switch(self):
        self.refresh()
        a = self.app
        b = a.boss()
        fl = getattr(a, "floor_info", None)
        if b:
            msg = f"已切换到 {b['name']}"
            if fl:
                msg = f"已切换到 {int(fl['level'])}层 · {b['name']}"
                if fl.get("tag") or fl.get("reward"):
                    msg += f"（{fl.get('tag', '')} {int(fl.get('reward') or 0)}）".replace(" 0）", "）")
            self.status(msg)

    def _on_pick_boss(self):
        self.show_floor_picker()

    # ---------- 动态攻略 / 攻略包 ----------    # ---------- 动态攻略 / 攻略包 ----------
    def _on_online_sync(self):
        a = self.app
        started = a.start_online_refresh(
            force=True,
            on_done=lambda msg: (self.refresh(), self.status(msg)),
            on_progress=lambda msg: self.status(msg),
        )
        if started:
            self.status("正在从魔盒 + B站 获取缺失 BOSS 的攻略（后台进行，可继续操作）…")
            self.btn_online.setEnabled(False)
            self.btn_online.setText("获取中…")
            self._watch_online()

    def _watch_online(self):
        from PySide6.QtCore import QTimer
        th = getattr(self.app, "_guide_thread", None)
        if th is not None and th.isRunning():
            QTimer.singleShot(400, self._watch_online)
            return
        self.btn_online.setEnabled(True)
        self.btn_online.setText("更新网络攻略")

    def _on_pack_sync(self):
        a = self.app
        if not a.guide_url():
            self._on_set_guide_url()
        if not a.guide_url():
            return
        ok = a.start_pack_sync(on_done=lambda msg: (self.refresh(), self.status(msg)))
        if ok:
            self.status("正在同步作者攻略包…")

    def _on_set_guide_url(self):
        from PySide6.QtWidgets import QInputDialog
        cur = self.app.guide_url()
        text, ok = QInputDialog.getText(
            self, "设置攻略源",
            "作者发布的 guide_pack.json 地址（http/https 直链，或本地文件路径）：", text=cur,
        )
        if not ok:
            return
        self.app.set_guide_url((text or "").strip())
        self.status("已保存攻略源地址" + ("：" + self.app.guide_url() if self.app.guide_url() else "（已清空）"))
        self.refresh()

    def _on_publish_pack(self):
        from PySide6.QtWidgets import QInputDialog, QMessageBox
        note, ok = QInputDialog.getText(self, "生成攻略包", "版本说明（可留空，比如：补充哈桑/牡丹打法）：")
        if not ok:
            return
        path, err = self.app.publish_guide_pack(note=note or "")
        if err:
            QMessageBox.warning(self, "生成失败", err)
            return
        self.refresh()
        self.status(f"攻略包已生成：{path}（上传到任意直链后，把链接发给别人填「设置攻略源」）")
        QMessageBox.information(
            self, "攻略包已生成",
            f"已导出到：\n{path}\n\n"
            "分享方法：把这个 guide_pack.json 上传到能直链访问的地方\n"
            "（GitHub/Gitee raw、对象存储、静态托管等），\n"
            "其他人点「设置攻略源」填链接，再点「同步作者攻略」即可拿到你改的打法。\n"
            "本地 data/my_routes.yaml 的修改优先级最高，不会被同步覆盖。",
        )

    def _on_boss_changed(self, idx: int):
        if self._loading or idx < 0:
            return
        self.app.set_boss_index(idx, refresh_prep=False)
        self.refresh()

    def closeEvent(self, ev):
        try:
            self.gallery_tab.shutdown()
        except Exception:
            pass
        super().closeEvent(ev)

    def _on_tab_changed(self, idx: int):
        """首次切到「江湖图集」时才拉取作品，避免启动即联网。"""
        if idx == getattr(self, "_idx_gallery", -1) and not self._gallery_loaded:
            self._gallery_loaded = True
            try:
                self.gallery_tab.load()
            except Exception as e:
                print("[gallery] load:", e)

    def _tier_tip(self, val: int):
        """阶数胶囊提示：明确说明该阶相对低阶多出的技能/机制。"""
        a = self.app
        return a.tier_delta_text(int(val))

    def _on_tier_picked(self, val: int):
        if self._loading:
            return
        self.app.set_tier(int(val), refresh_prep=False)
        self.refresh()
        delta = self.app.tier_delta_text(int(val))
        self.status(f"{val} 阶 · {delta}")

    def _on_route_picked(self, rid):
        if self._loading or not rid:
            return
        self.app.set_route(rid, refresh_prep=False)
        self.refresh()
        r = self.app.cur_route
        if r:
            self.status(f"已切换到打法「{r['name']}」（只影响提示/携带建议，不改游戏数据）")

    def _on_mech_picked(self, idx):
        if self._loading:
            return
        self._mech_idx = idx
        try:
            self.mech_grid.set_current(idx)
        except Exception:
            pass
        self._show_mech(idx)

    def _on_boss_chosen(self, name: str):
        self.tabs.setCurrentIndex(0)
        self.refresh()
        self.status(f"已切换到 BOSS「{name}」——可见它的机制图解、破绽轴与打法")

    def _on_open_boss_picker(self):
        """在本窗口内嵌显示 BOSS 图鉴面板（不弹独立小窗口）；选中后走加载过渡切换。"""
        from .boss_tab import BossTab

        tab = BossTab(self.app)
        tab.boss_chosen.connect(self._on_boss_picked_sheet)
        self.sheet.open("BOSS 图鉴 · 选择 BOSS", tab, width=1060, height=720)

    def _on_boss_picked_sheet(self, name: str):
        self._run_with_loading(
            f"正在切换到 BOSS「{name}」…",
            work=lambda: self.app.select_boss(name),
            after=lambda: (self._after_switch(), self.sub_tabs.setCurrentIndex(2)),
            sub="正在加载该 BOSS 的阶段、机制动图与打法",
        )

    def _on_open_settings(self):
        dlg = SettingsDialog(self.app, self)
        dlg.exec()
        self.refresh()
        self.status("设置已更新（透明度/快捷键即时生效）")

    def _on_open_skills(self, scope: str = "all", name: str = ""):
        self.tabs.setCurrentIndex(self._idx_skills)
        st = self.skills_tab
        st.g_scope.set_value("fav" if scope == "fav" else "all")
        st.refilter()
        if name:
            st.select_by_name(name, switch_to_all=False)
        elif scope == "fav":
            st.g_scope.set_value("fav")
            st.refilter()

    def _on_member_edited(self, item: QTableWidgetItem):
        if self._loading or item.column() != 3:
            return
        self._loading = True
        try:
            self.app.update_member_skills(item.row(), item.text())
        finally:
            self._loading = False
        self.refresh()
        self.status(f"已更新 {self.app.team_members[item.row()].name} 的技能")

    def _on_refresh(self):
        self.app.recompute()
        self.refresh()
        self.status("已刷新")

    def _on_clipboard(self):
        a = self.app
        text = QApplication.clipboard().text() or ""
        lines = parse_team_text(text, a.skills, [m.name for m in a.team_members])
        if not lines:
            self.status("剪贴板里没解析出队伍信息（需要含 玩家名 + 技能名 + 重数）")
            return
        n = a.apply_team_lines(lines, source="clipboard", allow_new=True)
        self.refresh()
        self.status(f"已从剪贴板导入 {n} 人（携带/重数/精耐）")

    def _on_capture(self):
        a = self.app
        lines, err = a.capture_team()
        if err:
            self.status(err)
            return
        n = a.apply_team_lines(lines, source="ocr")
        self.refresh()
        self.status(f"已从枫影面板只读识别 {n} 人（只读取显示信息，不修改游戏/插件数据；名字对不上请改角色名）")
