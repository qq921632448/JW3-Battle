# -*- coding: utf-8 -*-
"""角色 TAB：按角色看 门派 / 精神耐力 / 通本 / 收集进度 / 高重技能 / 精耐提升建议。"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from . import jingnai, ui_style
from .chips import ChipBar, FlowLayout
from . import ui_style

_CSS = """
QWidget#charRoot { background:#0d1118; }
QScrollArea { background:transparent; border:0; }
QWidget#charHost { background:transparent; }
QLabel { color:#d6dbe3; font-size:13px; }
QLabel#cTitle { color:#ffffff; font-size:19px; font-weight:800; }
QLabel#cSec { color:#dce7ff; font-weight:700; font-size:14px; }
QLabel#cHint { color:#8b98ad; font-size:12px; }
QLabel#cName { color:#ffffff; font-size:22px; font-weight:800; }
QLabel#cSmall { color:#8b98ad; font-size:12px; }
QFrame#cHero { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #1b2b47, stop:0.6 #141d30, stop:1 #101622);
               border:1px solid #2b3d5c; border-radius:14px; }
QFrame#cCard { background:#131a27; border:1px solid #222d42; border-radius:12px; }
QFrame#cPlan { background:#121927; border:1px solid #222d42; border-radius:12px; }
QFrame#planRow { background:#161f30; border:1px solid #202b3f; border-radius:8px; }
QFrame#cStat { background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.06); border-radius:10px; }
QPushButton { background:#1b2434; border:1px solid #2f3e58; border-radius:8px; padding:5px 12px; color:#dce7ff; }
QPushButton:hover { background:#243350; border-color:#6ea8ff; color:#ffffff; }
QPushButton#cLink { background:transparent; border:0; color:#7fd1ff; padding:2px 4px; }
QPushButton#cLink:hover { color:#ffffff; }
QPushButton#cSkillChip { background:#182132; border:1px solid #28364e; border-radius:11px; padding:3px 10px; color:#c7d2e4; font-size:12px; }
QPushButton#cSkillChip:hover { border-color:#6ea8ff; color:#ffffff; }
QPushButton#cSkillChip[hi="true"] { color:#ffd166; border-color:#8a6a1c; background:#241d0f; }
QPushButton#cSchoolBtn { background:#221c0e; border:1px solid #6b5520; color:#ffd166; border-radius:8px; padding:3px 10px; font-size:12px; }
QPushButton#cSchoolBtn:hover { border-color:#ffd166; color:#ffffff; }
QFrame#schoolPanel { background:#111a29; border:1px solid #263650; border-radius:12px; }
QPushButton#schoolCard { background:#161f30; border:1px solid #263248; border-radius:10px; color:#d6dbe3;
                         padding:6px 4px; font-size:12px; }
QPushButton#schoolCard:hover { border-color:#6ea8ff; background:#1c2940; color:#ffffff; }
QPushButton#schoolCard[cur="true"] { background:#22304a; border:1px solid #6ea8ff; color:#ffffff; font-weight:700; }
QProgressBar { background:#1a2233; border:0; border-radius:4px; height:8px; }
QPushButton#cPrimary { background:#2b5fd9; border:1px solid #4c7dff; color:#ffffff; font-weight:700; }
QPushButton#cPrimary:hover { background:#3a6fe8; }
""" + ui_style.COMMON_QSS


class CharacterTab(QWidget):
    open_skills = Signal(str, str)   # (scope, skill_name)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("charRoot")
        ui_style.set_qss(self, _CSS)
        self._target_label = "110层"
        self._target_need = 36000
        self._weekly = set()
        self._school_panel_open = False
        self._new_panel_open = False
        self._custom_open = False
        self._new_err = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 8)
        outer.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.lbl_title = QLabel("角色")
        self.lbl_title.setObjectName("cTitle")
        top.addWidget(self.lbl_title)
        self.acc_bar = ChipBar(on_pick=self._on_acc, spacing=6)
        top.addWidget(self.acc_bar, 1)
        self.btn_new = QPushButton("＋ 新建角色")
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.clicked.connect(self._on_new)
        top.addWidget(self.btn_new)
        outer.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self.host = QWidget()
        self.host.setObjectName("charHost")
        self.v = QVBoxLayout(self.host)
        self.v.setContentsMargins(2, 2, 8, 12)
        self.v.setSpacing(10)
        self.scroll.setWidget(self.host)

    # ---------- 外部刷新 ----------
    def refresh(self):
        a = self.app
        names = a.accounts.names()
        active = a.accounts.active
        items = []
        for n in names:
            sc = getattr(a.accounts.accounts.get(n), "school", "")
            items.append((n, f"{n}　{sc}" if sc else n))
        self.acc_bar.set_items(items, current=active)
        self._rebuild()

    def _progress(self):
        """取主窗口底部进度条（不弹窗，100% 时完成切换）。"""
        return getattr(self.window(), "bottom_progress", None)

    def _on_acc(self, name):
        if name and name != self.app.accounts.active:
            bp = self._progress()
            if bp is not None:
                bp.run(f"正在切换角色：{name}", work=lambda: self.app.switch_account(name),
                       after=self.refresh, duration_ms=320)
            else:
                self.app.switch_account(name)
                self.refresh()

    def _on_new(self):
        """展开/收起「新建角色」内嵌面板（不弹 QInputDialog / QMessageBox 小窗口）。"""
        self._new_panel_open = not self._new_panel_open
        self._new_err = ""
        self._rebuild()

    def _do_new(self):
        edit = getattr(self, "_new_edit", None)
        name = (edit.text() if edit is not None else "").strip()
        if not name:
            self._new_err = "请先填写角色名"
            self._rebuild()
            return
        chk = getattr(self, "_new_chk", None)
        copy = bool(chk.isChecked()) if chk is not None else True
        ok, msg = self.app.add_account(name, copy_current=copy)
        if ok:
            self._new_panel_open = False
            self._new_err = ""
            self.refresh()
        else:
            self._new_err = msg or "新建失败"
            self._rebuild()

    def _cancel_new(self):
        self._new_panel_open = False
        self._new_err = ""
        self._rebuild()

    def _on_edit_school(self):
        """展开/收起门派图标选择面板（不弹任何窗口）；展开时置顶方便挑选。"""
        self._school_panel_open = not self._school_panel_open
        self._rebuild()
        if self._school_panel_open:
            self.scroll.verticalScrollBar().setValue(0)

    def _on_pick_school(self, name: str):
        """点门派图标立即生效：不弹窗、不重建整页，保持当前滚动位置。"""
        cur = getattr(self.app.accounts.current(), "school", "") or ""
        if (name or "") != cur:
            self.app.set_school(name)
        school = name or ""
        # 门派网格保持展开（方便连续挑选），只更新当前选中高亮，页面高度与滚动位置完全不变
        panel = getattr(self, "_school_panel_widget", None)
        if panel is not None:
            for b in panel.findChildren(QPushButton):
                if b.objectName() == "schoolCard":
                    b.setProperty("cur", "true" if b.text() == school else "false")
                    b.style().unpolish(b)
                    b.style().polish(b)
        # 只局部更新 Hero 的门派图标/按钮与顶部角色胶囊，不重建整页
        icon = getattr(self, "lbl_school_icon", None)
        if icon is not None:
            pm = ui_style.school_pixmap(school)
            if not pm.isNull():
                icon.setPixmap(pm.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))
            else:
                icon.setText("门")
        btn = getattr(self, "btn_school", None)
        if btn is not None:
            col = ui_style.SCHOOL_COLORS.get(school, "#ffd166")
            btn.setText((f"{school}  ▾" if school else "选择门派  ▾"))
            ui_style.set_qss(btn, 
                f"QPushButton#cSchoolBtn{{background:#221c0e;border:1px solid #6b5520;color:{col};"
                "border-radius:8px;padding:3px 10px;font-size:12px;font-weight:700;}"
                "QPushButton#cSchoolBtn:hover{border-color:#ffd166;color:#ffffff;}"
            )
        a = self.app
        items = []
        for n in a.accounts.names():
            sc = getattr(a.accounts.accounts.get(n), "school", "")
            items.append((n, f"{n}　{sc}" if sc else n))
        self.acc_bar.set_items(items, current=a.accounts.active)

    def _new_panel(self):
        """内嵌的「新建角色」卡片：角色名输入 + 是否复制当前角色技能 + 创建/取消（不弹窗）。"""
        card = QFrame()
        card.setObjectName("schoolPanel")
        v = QVBoxLayout(card)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(8)
        t = QLabel("新建角色")
        ui_style.set_qss(t, "color:#ffffff;font-weight:700;font-size:13px;")
        v.addWidget(t)
        row = QHBoxLayout()
        row.setSpacing(8)
        edit = QLineEdit()
        edit.setPlaceholderText(f"角色名（建议与游戏内 ID 一致，当前：{self.app.accounts.active}）")
        edit.setMinimumWidth(240)
        self._new_edit = edit
        row.addWidget(edit, 1)
        chk = QCheckBox("复制当前角色技能重数")
        chk.setChecked(True)
        self._new_chk = chk
        row.addWidget(chk)
        btn_ok = QPushButton("创建")
        btn_ok.setObjectName("cPrimary")
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.clicked.connect(self._do_new)
        row.addWidget(btn_ok)
        btn_no = QPushButton("取消")
        btn_no.setObjectName("cLink")
        btn_no.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_no.clicked.connect(self._cancel_new)
        row.addWidget(btn_no)
        v.addLayout(row)
        if self._new_err:
            e = QLabel(self._new_err)
            ui_style.set_qss(e, "color:#ff9f6b;font-size:12px;")
            v.addWidget(e)
        return card

    def _school_panel(self, cur: str):
        """全部门派图标网格：点图标即选门派（与游戏门派图标一致）。"""
        card = QFrame()
        card.setObjectName("schoolPanel")
        v = QVBoxLayout(card)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(8)
        head = QHBoxLayout()
        t = QLabel("选择门派（与游戏门派图标一致）")
        ui_style.set_qss(t, "color:#ffffff;font-weight:700;font-size:13px;")
        head.addWidget(t)
        head.addStretch(1)
        btn_close = QPushButton("收起")
        btn_close.setObjectName("cLink")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.clicked.connect(self._on_edit_school)
        head.addWidget(btn_close)
        v.addLayout(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        cols = 7
        for i, sc in enumerate(ui_style.SCHOOLS):
            b = QPushButton(sc)
            b.setObjectName("schoolCard")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("cur", "true" if sc == cur else "false")
            pm = ui_style.school_pixmap(sc)
            if not pm.isNull():
                b.setIcon(QIcon(pm))
                b.setIconSize(QSize(34, 34))
            b.setMinimumHeight(58)
            b.setSizePolicy(b.sizePolicy().horizontalPolicy(), b.sizePolicy().verticalPolicy())
            col = ui_style.SCHOOL_COLORS.get(sc, "#9aa4b2")
            ui_style.set_qss(b, 
                "QPushButton#schoolCard{background:#161f30;border:1px solid #263248;border-radius:10px;"
                f"color:{col};padding:6px 4px;font-size:12px;}}"
                "QPushButton#schoolCard:hover{border-color:#6ea8ff;background:#1c2940;color:#ffffff;}"
                "QPushButton#schoolCard[cur=\"true\"]{background:#22304a;border:1px solid #6ea8ff;color:#ffffff;font-weight:700;}"
            )
            b.clicked.connect(lambda _=False, n=sc: self._on_pick_school(n))
            grid.addWidget(b, i // cols, i % cols)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        v.addLayout(grid)
        return card

    # ---------- 构建 ----------
    def _destroy(self, w):
        """隐藏并延迟销毁子控件。

        严禁 setParent(None)：Qt 会把可见子控件瞬间提升为顶层窗口，
        表现为「一堆小窗口乱弹」，与门派/角色数据本身毫无关系。
        """
        w.hide()
        w.deleteLater()

    def _clear(self):
        self._school_panel_widget = None
        while self.v.count():
            it = self.v.takeAt(0)
            w = it.widget()
            if w is not None:
                self._destroy(w)
            elif it.layout() is not None:
                self._clear_layout(it.layout())

    def _clear_layout(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                self._destroy(w)
            elif it.layout() is not None:
                self._clear_layout(it.layout())

    def _sec(self, text: str, extra: str = ""):
        row = QHBoxLayout()
        row.setSpacing(6)
        bar = QLabel("")
        bar.setFixedSize(3, 15)
        ui_style.set_qss(bar, "background:#6ea8ff;border-radius:1px;")
        row.addWidget(bar)
        lb = QLabel(text)
        lb.setObjectName("cSec")
        row.addWidget(lb)
        if extra:
            ex = QLabel(extra)
            ex.setObjectName("cHint")
            row.addWidget(ex)
        row.addStretch(1)
        return row

    def _stat_tile(self, label: str, value: str, sub: str, color: str):
        f = QFrame()
        f.setObjectName("cStat")
        l = QVBoxLayout(f)
        l.setContentsMargins(14, 10, 14, 10)
        l.setSpacing(1)
        t = QLabel(label)
        t.setObjectName("cSmall")
        l.addWidget(t)
        v = QLabel(value)
        ui_style.set_qss(v, f"color:{color};font-size:22px;font-weight:800;")
        l.addWidget(v)
        s = QLabel(sub)
        s.setObjectName("cSmall")
        l.addWidget(s)
        return f

    def _progress_row(self, label: str, have: int, total: int, color: str, scope: str):
        row = QHBoxLayout()
        row.setSpacing(10)
        lb = QLabel(label)
        lb.setFixedWidth(120)
        row.addWidget(lb)
        pb = QProgressBar()
        pb.setRange(0, max(1, total))
        pb.setValue(have)
        pb.setTextVisible(False)
        pb.setFixedHeight(8)
        ui_style.set_qss(pb, f"QProgressBar{{background:#1a2233;border:0;border-radius:4px;}}"
                         f"QProgressBar::chunk{{background:{color};border-radius:4px;}}")
        row.addWidget(pb, 1)
        val = QLabel(f"{have} / {total}")
        val.setFixedWidth(84)
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ui_style.set_qss(val, "color:#e8edf5;font-weight:700;")
        row.addWidget(val)
        btn = QPushButton("查看 ▸")
        btn.setObjectName("cLink")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda _=False, sc=scope: self.open_skills.emit(sc, ""))
        row.addWidget(btn)
        return row

    def _rebuild(self):
        # 重建前记住滚动位置：清空旧控件会触发滚动条范围重算并把位置冲掉，
        # 用一次性 rangeChanged 守卫在布局重算期间持续还原，80ms 后解除。
        sb = self.scroll.verticalScrollBar()
        keep_pos = sb.value()
        guard = [True]

        def _keep_scroll(_lo, _hi):
            # 只在滚动范围足以容纳原位置时还原，避免中途 maximum=0 把位置压成 0
            if guard[0] and _hi >= keep_pos:
                sb.setValue(keep_pos)

        sb.rangeChanged.connect(_keep_scroll)

        def _release_guard():
            guard[0] = False
            try:
                sb.rangeChanged.disconnect(_keep_scroll)
            except (RuntimeError, TypeError):
                pass
            try:
                if sb.maximum() >= keep_pos:
                    sb.setValue(keep_pos)
            except RuntimeError:
                pass

        QTimer.singleShot(160, _release_guard)
        a = self.app
        acc = a.accounts.current()
        skills = dict(acc.skills or {})
        meta = jingnai.load_meta()
        res = jingnai.compute(skills, meta)
        self._clear()
        v = self.v

        # ===== Hero 卡：角色 + 门派 + 三属性 =====
        hero = QFrame()
        hero.setObjectName("cHero")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(18, 14, 16, 14)
        hl.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(4)
        name_row = QHBoxLayout()
        name_row.setSpacing(10)
        school = getattr(acc, "school", "") or ""
        self.lbl_school_icon = QLabel("")
        self.lbl_school_icon.setFixedSize(46, 46)
        self.lbl_school_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pm = ui_style.school_pixmap(school) if school else ui_style.school_pixmap("")
        if not pm.isNull():
            self.lbl_school_icon.setPixmap(pm.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation))
        else:
            self.lbl_school_icon.setText("门")
            ui_style.set_qss(self.lbl_school_icon, 
                "color:#8b98ad;font-size:18px;font-weight:800;background:#1a2436;border:1px dashed #3a4a66;border-radius:10px;")
        name_row.addWidget(self.lbl_school_icon)
        nm = QLabel(acc.name)
        nm.setObjectName("cName")
        name_row.addWidget(nm)
        sc_col = ui_style.SCHOOL_COLORS.get(school, "#ffd166")
        self.btn_school = QPushButton(
            (f"{school}  ▾" if school else "选择门派  ▾") + ("　（点击切换）" if self._school_panel_open else "")
        )
        self.btn_school.setObjectName("cSchoolBtn")
        ui_style.set_qss(self.btn_school, 
            f"QPushButton#cSchoolBtn{{background:#221c0e;border:1px solid #6b5520;color:{sc_col};"
            "border-radius:8px;padding:3px 10px;font-size:12px;font-weight:700;}"
            "QPushButton#cSchoolBtn:hover{border-color:#ffd166;color:#ffffff;}")
        self.btn_school.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_school.setToolTip("点击展开全部门派图标，点图标选择（与游戏门派图标一致）")
        self.btn_school.clicked.connect(self._on_edit_school)
        name_row.addWidget(self.btn_school)
        name_row.addStretch(1)
        left.addLayout(name_row)
        sub = QLabel(f"已学 {res['learned']} 个技能 · 当前携带 {len(acc.carry or [])}/3"
                     + (f" · {' / '.join(acc.carry or [])}" if acc.carry else ""))
        sub.setObjectName("cSmall")
        sub.setWordWrap(True)
        left.addWidget(sub)
        col = res["collection"]
        c_lb = QLabel(f"收集奖励已计入 +{col['total']:,.0f} 精耐（3/10/20 本收集，部分为推算值）")
        c_lb.setObjectName("cSmall")
        left.addWidget(c_lb)
        left.addStretch(1)
        hl.addLayout(left, 1)
        hl.addWidget(self._stat_tile("精神值", f"{res['spirit']:,.0f}", "按技能重数估算", "#6ea8ff"))
        hl.addWidget(self._stat_tile("耐力值", f"{res['stamina']:,.0f}", "按技能重数估算", "#7ee787"))
        hl.addWidget(self._stat_tile("通本需求", f"{res['book']} 本", "升至 11 重（详解）", "#ffd166"))
        v.addWidget(hero)
        if self._new_panel_open:
            v.addWidget(self._new_panel())
        if self._school_panel_open:
            self._school_panel_widget = self._school_panel(school)
            v.addWidget(self._school_panel_widget)
        else:
            self._school_panel_widget = None

        # ===== 技能收集进度 =====
        v.addLayout(self._sec("技能收集进度", "点「查看」跳到技能列表"))
        prog_card = QFrame()
        prog_card.setObjectName("cCard")
        pl = QVBoxLayout(prog_card)
        pl.setContentsMargins(14, 10, 10, 10)
        pl.setSpacing(8)
        favs = [n for n in (getattr(a.favorites, "items", []) or []) if n in set(jingnai.all_meta_skills(meta))]
        trad = jingnai.tradable_set(meta)
        all_sk = jingnai.all_meta_skills(meta)
        fav_have = sum(1 for n in favs if int(skills.get(n, 0) or 0) > 0)
        trad_have = sum(1 for n in trad if int(skills.get(n, 0) or 0) > 0)
        all_have = sum(1 for n in all_sk if int(skills.get(n, 0) or 0) > 0)
        pl.addLayout(self._progress_row("常用（收藏）技能", fav_have, len(favs), "#6ea8ff", "fav"))
        pl.addLayout(self._progress_row("可交易技能", trad_have, len(trad), "#c08cff", "all"))
        pl.addLayout(self._progress_row("现有技能", all_have, len(all_sk), "#7ee787", "all"))
        v.addWidget(prog_card)

        # ===== 高重技能 =====
        v.addLayout(self._sec("高重技能数量"))
        hi = QHBoxLayout()
        hi.setSpacing(8)
        cnt11 = sum(1 for x in skills.values() if int(x or 0) == 11)
        cnt12 = sum(1 for x in skills.values() if int(x or 0) == 12)
        cnt13 = sum(1 for x in skills.values() if int(x or 0) == 13)
        ge11 = sum(1 for x in skills.values() if int(x or 0) >= 11)
        hi.addWidget(self._stat_tile("11 重", f"{cnt11} 项", f"11 重及以上共 {ge11} 项", "#c08cff"))
        hi.addWidget(self._stat_tile("12 重", f"{cnt12} 项", f"12 重及以上共 {cnt12 + cnt13} 项", "#ff9f6b"))
        hi.addWidget(self._stat_tile("13 重", f"{cnt13} 项", "满重技能", "#ffd166"))
        v.addLayout(hi)

        # ===== 已学技能 =====
        v.addLayout(self._sec("该角色已学技能", "点技能名跳到技能列表看详情/改重数"))
        if skills:
            box = QFrame()
            box.setObjectName("cCard")
            fl = FlowLayout(box, margin=10, spacing=6)
            ordered = sorted(skills.items(), key=lambda kv: (-int(kv[1] or 0), kv[0]))
            for n, c in ordered:
                b = QPushButton(f"{n} · {int(c)}重")
                b.setObjectName("cSkillChip")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setProperty("hi", "true" if int(c or 0) >= 11 else "false")
                b.clicked.connect(lambda _=False, nn=n: self.open_skills.emit("all", nn))
                fl.addWidget(b)
            v.addWidget(box)
        else:
            e = QLabel("这个角色还没录技能重数：可到「技能列表」改，或在那里点「📷 识别技能截图」导入。")
            e.setObjectName("cHint")
            e.setWordWrap(True)
            v.addWidget(e)

        # ===== 精耐提升建议 =====
        v.addLayout(self._sec("精耐提升建议", "选目标层数 → 两套达标方案（估算，非穷举最优）"))
        tgt_card = QFrame()
        tgt_card.setObjectName("cCard")
        tl = QVBoxLayout(tgt_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(8)
        trow = QHBoxLayout()
        trow.setSpacing(8)
        lb = QLabel("目标")
        lb.setObjectName("cSmall")
        trow.addWidget(lb)
        self.tgt_bar = ChipBar(on_pick=self._on_target, spacing=6)
        self.tgt_bar.set_items([(f"{lb} · {need:,}", f"{lb} · {need:,}") for lb, need in jingnai.TARGETS]
                               + [("custom", "自定义目标…")],
                               current=f"{self._target_label} · {self._target_need:,}"
                               if any(l == self._target_label and n == self._target_need for l, n in jingnai.TARGETS)
                               else "custom")
        trow.addWidget(self.tgt_bar, 1)
        tl.addLayout(trow)
        if self._custom_open:
            tl.addWidget(self._custom_panel())
        target_ok = res["spirit"] >= self._target_need and res["stamina"] >= self._target_need
        weekly = set()
        try:
            for f in (a.weekly or {}).get("floors", []):
                weekly.add(f.get("boss") or "")
        except Exception:
            pass
        weekly.discard("")
        self._weekly = weekly
        info = QLabel(
            f"目标：精神、耐力各 <b style='color:#ffffff;'>{self._target_need:,}</b>　"
            + (f"<span style='color:#7ee787;'>✓ 双项已达标</span>" if target_ok else
               f"<span style='color:#ff9f6b;'>精神还差 {max(0, self._target_need - res['spirit']):,.0f} · "
               f"耐力还差 {max(0, self._target_need - res['stamina']):,.0f}</span>")
            + f"　<span style='color:#8b98ad;font-size:12px;'>本周上班首领 {len(weekly)} 个</span>"
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        tl.addWidget(info)
        v.addWidget(tgt_card)

        if target_ok:
            okb = QLabel("当前精神/耐力已满足该目标，无需再提升。")
            ui_style.set_qss(okb, "color:#7ee787;")
            v.addWidget(okb)
        else:
            plans = [
                ("方案 A", "紫书 / 本周首领优先", jingnai.plan_target(
                    skills, self._target_need, self._target_need, meta, weekly, mode="priority", max_steps=30)),
                ("方案 B", "少升重备选", jingnai.plan_target(
                    skills, self._target_need, self._target_need, meta, weekly, mode="min_upgrade", max_steps=30)),
            ]
            prow = QHBoxLayout()
            prow.setSpacing(10)
            for tag, sub_t, pl in plans:
                prow.addWidget(self._plan_card(tag, sub_t, pl), 1)
            v.addLayout(prow)
        v.addStretch(1)

    def _plan_card(self, tag: str, subtitle: str, pl: dict):
        f = QFrame()
        f.setObjectName("cPlan")
        l = QVBoxLayout(f)
        l.setContentsMargins(12, 10, 12, 10)
        l.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        badge = QLabel(tag)
        ui_style.set_qss(badge, "background:#22304a;color:#9fd0ff;font-weight:700;border-radius:6px;padding:2px 8px;font-size:12px;")
        head.addWidget(badge)
        st = QLabel(subtitle)
        ui_style.set_qss(st, "color:#ffffff;font-weight:700;")
        head.addWidget(st)
        head.addStretch(1)
        if pl["ok"]:
            ok = QLabel("✓ 双项达标")
            ui_style.set_qss(ok, "color:#7ee787;font-weight:700;")
            head.addWidget(ok)
        l.addLayout(head)
        if not pl["actions"]:
            l.addWidget(QLabel("没有可提升的首领（技能已满重或缺少数据）。"))
            return f
        merged = []
        for act in pl["actions"]:
            if merged and merged[-1]["boss"] == act["boss"] and merged[-1]["to"] == act["cur"]:
                m = merged[-1]
                m["to"] = act["to"]
                m["need"] = sorted(set(m["need"]) | set(act["need"]))
                m["tradable"] = sorted(set(m["tradable"]) | set(act["tradable"]))
                m["gain_spirit"] += act["gain_spirit"]
                m["gain_stamina"] += act["gain_stamina"]
                m["kind"] = act["kind"] if act["kind"] != "其他" else m["kind"]
            else:
                merged.append({**act, "need": list(act["need"]), "tradable": list(act["tradable"])})
        summary = QLabel(
            f"差 <b style='color:#ffd166;'>{len(merged)}</b> 个首领 · 共升 "
            f"<b style='color:#ffd166;'>{pl['raise_n']}</b> 重　→　预计精神 "
            f"<b style='color:#6ea8ff;'>{pl['result_spirit']:,.0f}</b> / 耐力 "
            f"<b style='color:#7ee787;'>{pl['result_stamina']:,.0f}</b>"
            + ("" if pl["ok"] else
               f"　<span style='color:#ff9f6b;'>仍差 精 {max(0, pl['target_spirit'] - pl['result_spirit']):,.0f} / "
               f"耐 {max(0, pl['target_stamina'] - pl['result_stamina']):,.0f}</span>")
        )
        summary.setTextFormat(Qt.TextFormat.RichText)
        summary.setWordWrap(True)
        l.addWidget(summary)
        for m in merged:
            rowf = QFrame()
            rowf.setObjectName("planRow")
            rl = QHBoxLayout(rowf)
            rl.setContentsMargins(8, 5, 8, 5)
            rl.setSpacing(8)
            kind = m["kind"]
            kcol = "#c08cff" if kind == "紫书" else ("#7ee787" if kind == "本周首领" else "#8b98ad")
            dot = QLabel("●")
            ui_style.set_qss(dot, f"color:{kcol};font-size:10px;")
            rl.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            txt = QVBoxLayout()
            txt.setSpacing(0)
            names = "、".join(m["need"][:3]) + (f" 等{len(m['need'])}项" if len(m["need"]) > 3 else "")
            t1 = QLabel(f"<b style='color:#ffffff;'>{m['boss']}</b>"
                        f"<span style='color:{kcol};'>　{kind}</span>"
                        f"<span style='color:#8b98ad;'>　{names}</span>")
            t1.setTextFormat(Qt.TextFormat.RichText)
            t1.setWordWrap(True)
            txt.addWidget(t1)
            rl.addLayout(txt, 1)
            rgt = QVBoxLayout()
            rgt.setSpacing(0)
            a1 = QLabel(f"{m['cur']} → {m['to']} 重")
            a1.setAlignment(Qt.AlignmentFlag.AlignRight)
            ui_style.set_qss(a1, "color:#ffd166;font-weight:700;")
            rgt.addWidget(a1)
            a2 = QLabel(f"+精 {m['gain_spirit']:,.0f} / +耐 {m['gain_stamina']:,.0f}")
            a2.setAlignment(Qt.AlignmentFlag.AlignRight)
            ui_style.set_qss(a2, "color:#7ee787;font-size:12px;")
            rgt.addWidget(a2)
            rl.addLayout(rgt)
            l.addWidget(rowf)
        return f

    def _on_target(self, val: str):
        if val == "custom":
            self._custom_open = True
            self._rebuild()
            return
        self._custom_open = False
        for lb, need in jingnai.TARGETS:
            if val == f"{lb} · {need:,}":
                self._target_label, self._target_need = lb, need
                break
        self._rebuild()

    def _apply_custom_target(self):
        sp = getattr(self, "_custom_spin", None)
        if sp is not None:
            self._target_label = "自定义"
            self._target_need = int(sp.value())
        self._custom_open = False
        self._rebuild()

    def _custom_panel(self):
        """内嵌的「自定义目标」输入（不弹 QInputDialog）。"""
        card = QFrame()
        card.setObjectName("schoolPanel")
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)
        lb = QLabel("自定义目标：精神 / 耐力各")
        ui_style.set_qss(lb, "color:#d6dbe3;font-size:13px;")
        row.addWidget(lb)
        sp = QSpinBox()
        sp.setRange(10000, 200000)
        sp.setSingleStep(1000)
        sp.setValue(int(self._target_need))
        sp.setSuffix(" 点")
        sp.setFixedWidth(130)
        self._custom_spin = sp
        row.addWidget(sp)
        btn_ok = QPushButton("确定")
        btn_ok.setObjectName("cPrimary")
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.clicked.connect(self._apply_custom_target)
        row.addWidget(btn_ok)
        btn_no = QPushButton("取消")
        btn_no.setObjectName("cLink")
        btn_no.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_no.clicked.connect(lambda: self._on_target(""))
        row.addWidget(btn_no)
        row.addStretch(1)
        return card
