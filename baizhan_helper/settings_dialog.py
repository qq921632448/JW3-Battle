# -*- coding: utf-8 -*-
"""设置面板：外观（独立面板）/ 功能与快捷键 / 关于与检查更新。"""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QSlider, QSizePolicy, QTabWidget, QVBoxLayout,
)

from . import ui_style, updater

_CSS = """
QDialog { background:#12151c; }
QLabel { color:#d6dbe3; font-size:13px; }
QLabel#sTitle { color:#ffffff; font-size:18px; font-weight:800; }
QLabel#sSec { color:#7fd1ff; font-weight:700; font-size:13px; margin-top:6px; }
QLabel#sHint { color:#8b95a5; font-size:12px; }
QLabel#sKeyName { color:#ffffff; font-weight:700; }
QLabel#sVersion { color:#e8edf5; font-size:14px; font-weight:700; }
QLabel#sLink { color:#ff7b72; font-size:13px; font-weight:600; }
QFrame#sCard { background:#171d28; border:1px solid #263044; border-radius:10px; }
QPushButton { background:#1f2735; border:1px solid #33405a; border-radius:6px; padding:6px 12px; color:#e6e9ef; }
QPushButton:hover { background:#2a3548; }
QPushButton#keyBtn { background:#171b24; border:1px solid #3a465e; border-radius:6px; padding:4px 10px;
                     color:#ffd166; font-weight:700; min-width:92px; }
QPushButton#keyBtn[capturing="true"] { border:1px solid #4c7dff; color:#ffffff; background:#22304a; }
QPushButton#keyBtn[conflict="true"] { border:1px solid #ff7b72; color:#ff9f6b; }
QPushButton#primary { background:#2b5fd9; border:1px solid #4c7dff; color:#ffffff; font-weight:700; }
QPushButton#seg { padding:7px 10px; font-size:12px; font-weight:700; border-radius:8px; }
QPushButton#seg[cur="true"] { background:#2b5fd9; border:1px solid #6ea8ff; color:#ffffff; }
QPushButton#skin { padding:8px 4px; font-size:11px; font-weight:700; border-radius:10px; }
QPushButton#skin[cur="true"] { border:2px solid #ffffff; color:#ffffff; }
QSlider::groove:horizontal { height:6px; background:#242c3c; border-radius:3px; }
QSlider::sub-page:horizontal { background:#4c7dff; border-radius:3px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; background:#ffffff; border-radius:7px; }
QCheckBox { color:#e6e9ef; font-size:13px; spacing:8px; }
QCheckBox::indicator { width:18px; height:18px; border-radius:5px; border:1px solid #3a465e; background:#171b24; }
QCheckBox::indicator:checked { background:#2b5fd9; border-color:#4c7dff; }
QPushButton#mini { padding:3px 10px; font-size:12px; }
QTabWidget::pane { border:1px solid #263044; border-radius:10px; background:#12151c; margin-top:6px; }
QTabBar::tab { background:#171d28; color:#9fb0c9; border:1px solid #263044; padding:8px 22px;
               border-top-left-radius:8px; border-top-right-radius:8px; margin-right:4px; font-weight:700; }
QTabBar::tab:selected { background:#22304a; color:#ffffff; border-color:#4c7dff; }
"""

_QT_KEY = {
    Qt.Key.Key_Escape: "esc", Qt.Key.Key_Tab: "tab", Qt.Key.Key_Backspace: "none",
    Qt.Key.Key_Delete: "none", Qt.Key.Key_Space: "space", Qt.Key.Key_Return: "enter",
    Qt.Key.Key_Insert: "insert", Qt.Key.Key_Home: "home", Qt.Key.Key_End: "end",
    Qt.Key.Key_PageUp: "page up", Qt.Key.Key_PageDown: "page down",
    Qt.Key.Key_Up: "up", Qt.Key.Key_Down: "down", Qt.Key.Key_Left: "left", Qt.Key.Key_Right: "right",
}


def _key_name(ev) -> str | None:
    k = ev.key()
    if k in _QT_KEY:
        return _QT_KEY[k]
    if Qt.Key.Key_F1 <= k <= Qt.Key.Key_F12:
        return f"f{k - Qt.Key.Key_F1 + 1}"
    if Qt.Key.Key_A <= k <= Qt.Key.Key_Z:
        base = chr(ord("a") + (k - Qt.Key.Key_A))
    elif Qt.Key.Key_0 <= k <= Qt.Key.Key_9:
        base = chr(ord("0") + (k - Qt.Key.Key_0))
    elif Qt.Key.Key_F13 <= k <= Qt.Key.Key_F24:
        base = f"f{k - Qt.Key.Key_F1 + 1}"
    else:
        return None
    mods = ev.modifiers()
    parts = []
    if mods & Qt.KeyboardModifier.ControlModifier:
        parts.append("ctrl")
    if mods & Qt.KeyboardModifier.AltModifier:
        parts.append("alt")
    if mods & Qt.KeyboardModifier.ShiftModifier and base.isalpha():
        parts.append("shift")
    parts.append(base)
    return "+".join(parts)


class KeyCaptureButton(QPushButton):
    captured = Signal(str)

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = (key or "none").lower()
        self._capturing = False
        self.setObjectName("keyBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(self._start)
        self._refresh()

    def _refresh(self, conflict=False):
        self.setText("按下新按键…" if self._capturing else (self.key.upper() if self.key not in ("", "none") else "未设置"))
        self.setProperty("capturing", "true" if self._capturing else "false")
        self.setProperty("conflict", "true" if conflict else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_conflict(self, on: bool):
        self._refresh(on)

    def _start(self):
        self._capturing = True
        self._refresh()
        self.setFocus()

    def keyPressEvent(self, ev):
        if not self._capturing:
            super().keyPressEvent(ev)
            return
        if ev.key() == Qt.Key.Key_Escape:
            self._capturing = False
            self._refresh()
            return
        name = _key_name(ev)
        if name is None:
            return
        self._capturing = False
        self.key = name
        self._refresh()
        self.captured.emit(name)

    def focusOutEvent(self, ev):
        if self._capturing:
            self._capturing = False
            self._refresh()
        super().focusOutEvent(ev)


class SettingsDialog(QDialog):
    update_requested = Signal()

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("设置 · 百战助手")
        self.setModal(True)
        self.resize(720, 690)
        ui_style.set_qss(self, _CSS)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(8)
        t = QLabel("设置")
        t.setObjectName("sTitle")
        root.addWidget(t)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_appearance(), "外观")
        self.tabs.addTab(self._build_function(), "功能与快捷键")
        self.tabs.addTab(self._build_about(), "关于与更新")
        root.addWidget(self.tabs, 1)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        okb = bb.button(QDialogButtonBox.StandardButton.Ok)
        okb.setText("保存并应用")
        okb.setObjectName("primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)
        self._check_conflicts()

    def _sec(self, text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("sSec")
        return lb

    # ---------------- 外观独立面板 ----------------
    def _build_appearance(self):
        page = QFrame()
        page.setObjectName("appearancePanel")
        v = QVBoxLayout(page)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(6)

        h = QLabel("界面外观")
        h.setObjectName("sTitle")
        v.addWidget(h)
        tip = QLabel("配色模式与皮肤即时生效并自动记住；背景图片只影响界面观感，不改动任何角色与机制数据。")
        tip.setObjectName("sHint")
        tip.setWordWrap(True)
        v.addWidget(tip)

        # 配色模式（深色 / 浅色 / 跟随系统）
        v.addWidget(self._sec("配色模式"))
        card = QFrame()
        card.setObjectName("sCard")
        ml = QHBoxLayout(card)
        ml.setContentsMargins(10, 8, 10, 8)
        ml.setSpacing(8)
        self._mode_btns = {}
        for key, lab in [("dark", "深色"), ("light", "浅色"), ("system", "跟随系统")]:
            b = QPushButton(lab)
            b.setObjectName("seg")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._on_mode(k))
            ml.addWidget(b, 1)
            self._mode_btns[key] = b
        v.addWidget(card)
        self._sync_mode_btns()

        # 皮肤色卡
        v.addWidget(self._sec("皮肤"))
        scard = QFrame()
        scard.setObjectName("sCard")
        gl = QGridLayout(scard)
        gl.setContentsMargins(10, 10, 10, 10)
        gl.setHorizontalSpacing(8)
        gl.setVerticalSpacing(8)
        self._skin_btns: dict[str, QPushButton] = {}
        themes = list(ui_style.theme_list())
        ncol = 6
        for i, (key, label, swatch) in enumerate(themes):
            b = QPushButton(f"●  {label}")
            b.setObjectName("skin")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"{label}（点击即时切换）")
            ui_style.set_qss(b, 
                f"QPushButton#skin{{background:#171d28;border:1px solid #33405a;color:{swatch};}}"
                "QPushButton#skin:hover{border-color:#6ea8ff;}"
                'QPushButton#skin[cur="true"]{border:2px solid #ffffff;color:#ffffff;background:#22304a;}'
            )
            b.clicked.connect(lambda _=False, k=key: self._on_skin(k))
            gl.addWidget(b, i // ncol, i % ncol)
            self._skin_btns[key] = b
        b = QPushButton("✎  自定义")
        b.setObjectName("skin")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip("自选主色调生成整套配色")
        ui_style.set_qss(b, 
            f"QPushButton#skin{{background:#171d28;border:1px solid #33405a;color:{ui_style.CUSTOM_COLOR};}}"
            "QPushButton#skin:hover{border-color:#6ea8ff;}"
            'QPushButton#skin[cur="true"]{border:2px solid #ffffff;color:#ffffff;background:#22304a;}'
        )
        b.clicked.connect(self._on_custom_color)
        gl.addWidget(b, len(themes) // ncol, len(themes) % ncol)
        self._skin_btns["custom"] = b
        v.addWidget(scard)
        self._sync_skin_btns()

        # 背景图片 + 模糊 + 遮罩
        v.addWidget(self._sec("背景图片"))
        bcard = QFrame()
        bcard.setObjectName("sCard")
        bl = QVBoxLayout(bcard)
        bl.setContentsMargins(10, 8, 10, 8)
        bl.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.lbl_bg = QLabel(ui_style.BG_IMAGE or "未设置（使用纯色背景）")
        self.lbl_bg.setObjectName("sHint")
        self.lbl_bg.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.lbl_bg, 1)
        btn_pick = QPushButton("选择图片")
        btn_pick.setObjectName("mini")
        btn_pick.clicked.connect(self._on_pick_bg)
        row.addWidget(btn_pick)
        btn_clr = QPushButton("恢复默认")
        btn_clr.setObjectName("mini")
        btn_clr.clicked.connect(self._on_clear_bg)
        row.addWidget(btn_clr)
        bl.addLayout(row)

        rb = QHBoxLayout()
        rb.addWidget(QLabel("背景模糊"))
        self.s_blur = QSlider(Qt.Orientation.Horizontal)
        self.s_blur.setRange(0, 24)
        self.s_blur.setValue(int(ui_style.BG_BLUR))
        self.lbg_blur = QLabel(f"{self.s_blur.value()}")
        self.lbg_blur.setMinimumWidth(30)
        rb.addWidget(self.s_blur, 1)
        rb.addWidget(self.lbg_blur)
        self.s_blur.valueChanged.connect(self._on_bg_blur)
        bl.addLayout(rb)

        rd = QHBoxLayout()
        rd.addWidget(QLabel("背景遮罩"))
        self.s_dim = QSlider(Qt.Orientation.Horizontal)
        self.s_dim.setRange(0, 80)
        self.s_dim.setValue(int(ui_style.BG_DIM))
        self.lbg_dim = QLabel(f"{self.s_dim.value()}%")
        self.lbg_dim.setMinimumWidth(36)
        rd.addWidget(self.s_dim, 1)
        rd.addWidget(self.lbg_dim)
        self.s_dim.valueChanged.connect(self._on_bg_dim)
        bl.addLayout(rd)
        v.addWidget(bcard)
        v.addStretch(1)
        return page

    def _sync_mode_btns(self):
        for k, b in self._mode_btns.items():
            b.setProperty("cur", "true" if k == ui_style.THEME_MODE else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    def _sync_skin_btns(self):
        cur = ui_style.current_theme()
        for k, b in self._skin_btns.items():
            on = (k == cur) or (k == "custom" and cur == "custom")
            b.setProperty("cur", "true" if on else "false")
            b.style().unpolish(b)
            b.style().polish(b)

    def _on_mode(self, mode: str):
        self.app.set_theme_mode(mode)
        self._sync_mode_btns()
        self._sync_skin_btns()

    def _on_skin(self, key: str):
        self.app.set_theme(key, mode="dark")
        self._sync_mode_btns()
        self._sync_skin_btns()

    def _on_custom_color(self):
        c = QColorDialog.getColor(QColor(ui_style.CUSTOM_COLOR), self, "选择界面主色调")
        if c.isValid():
            self.app.set_custom_color(c.name())
            self._sync_mode_btns()
            self._sync_skin_btns()

    def _on_pick_bg(self):
        p, _ = QFileDialog.getOpenFileName(self, "选择背景图片", "", "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p:
            self.app.set_background(p)
            self.lbl_bg.setText(p)

    def _on_clear_bg(self):
        self.app.set_background("")
        self.lbl_bg.setText("未设置（使用纯色背景）")

    def _on_bg_blur(self, v: int):
        self.lbg_blur.setText(f"{v}")
        self.app.set_background(None, blur=v)

    def _on_bg_dim(self, v: int):
        self.lbg_dim.setText(f"{v}%")
        self.app.set_background(None, dim=v)

    # ---------------- 功能与快捷键 ----------------
    def _build_function(self):
        page = QFrame()
        v = QVBoxLayout(page)
        v.setContentsMargins(14, 12, 14, 10)
        v.setSpacing(8)
        v.addWidget(self._sec("悬浮窗"))
        card = QFrame()
        card.setObjectName("sCard")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(10)
        cl.addWidget(QLabel("透明度"))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(25, 100)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        try:
            cur = int(round(float(getattr(self.app.overlay, "opacity", 0.96)) * 100))
        except Exception:
            cur = 96
        self.slider.setValue(max(25, min(100, cur)))
        cl.addWidget(self.slider, 1)
        self.lbl_op = QLabel(f"{self.slider.value()}%")
        self.lbl_op.setMinimumWidth(46)
        self.lbl_op.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        cl.addWidget(self.lbl_op)
        v.addWidget(card)
        self.slider.valueChanged.connect(self._on_opacity)
        hint1 = QLabel("拖动即时生效，自动记住；也可在悬浮窗上 Ctrl+滚轮 微调、双击切半透明。")
        hint1.setObjectName("sHint")
        hint1.setWordWrap(True)
        v.addWidget(hint1)

        v.addWidget(self._sec("音效"))
        scard = QFrame()
        scard.setObjectName("sCard")
        sl = QHBoxLayout(scard)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(10)
        self.chk_mute = QCheckBox("关闭音效（默认关闭）")
        self.chk_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_mute.setChecked(bool(getattr(self.app, "sound_muted", True)))
        self.chk_mute.setToolTip("勾选=不播放任何提示音（默认）；取消勾选=新破绽出现时播放提示音")
        self.chk_mute.toggled.connect(self._on_mute)
        sl.addWidget(self.chk_mute)
        sl.addStretch(1)
        self.btn_beep = QPushButton("试听")
        self.btn_beep.setObjectName("mini")
        self.btn_beep.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_beep.setToolTip("试听提示音（不受开关影响）")
        self.btn_beep.clicked.connect(self._on_beep)
        sl.addWidget(self.btn_beep)
        v.addWidget(scard)

        v.addWidget(self._sec("快捷键（点击按键框 → 按下新按键；Esc 取消，Delete 清除=禁用）"))
        self._captures: dict[str, KeyCaptureButton] = {}
        self._defaults = {k: d for k, _l, d in self.app.HOTKEY_ACTIONS}
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        cur_hk = self.app.effective_hotkeys()
        for row, (key, label, default) in enumerate(self.app.HOTKEY_ACTIONS):
            lb = QLabel(label)
            lb.setObjectName("sKeyName")
            grid.addWidget(lb, row, 0)
            cap = KeyCaptureButton(cur_hk.get(key, default))
            cap.captured.connect(lambda _k, kk=key: self._on_captured(kk))
            grid.addWidget(cap, row, 1, alignment=Qt.AlignmentFlag.AlignLeft)
            self._captures[key] = cap
        v.addLayout(grid)
        self.lbl_conflict = QLabel("")
        self.lbl_conflict.setObjectName("sHint")
        self.lbl_conflict.setWordWrap(True)
        v.addWidget(self.lbl_conflict)
        hint2 = QLabel("若某些快捷键一直不生效，多半是与其他软件/游戏按键冲突或被系统占用——在这里换成别的键再点「保存并应用」。")
        hint2.setObjectName("sHint")
        hint2.setWordWrap(True)
        v.addWidget(hint2)
        btn_def = QPushButton("恢复默认快捷键")
        btn_def.clicked.connect(self._reset_defaults)
        v.addWidget(btn_def, alignment=Qt.AlignmentFlag.AlignLeft)

        v.addWidget(self._sec("只读识别区域标定（框选后自动写入 config.yaml）"))
        crow = QHBoxLayout()
        c1 = QPushButton("标定枫影「百战信息」面板")
        c1.setCursor(Qt.CursorShape.PointingHandCursor)
        c1.clicked.connect(lambda: self._on_calibrate("team"))
        crow.addWidget(c1)
        c2 = QPushButton("标定 DBM 倒计时条")
        c2.setCursor(Qt.CursorShape.PointingHandCursor)
        c2.clicked.connect(lambda: self._on_calibrate("dbm"))
        crow.addWidget(c2)
        crow.addStretch(1)
        v.addLayout(crow)
        v.addStretch(1)
        return page

    def _on_calibrate(self, mode: str):
        """内置标定：隐藏设置窗 → 全屏半透明框选 → 自动保存并恢复设置窗。"""
        from . import calibrate
        self._calib_mode = mode
        self.hide()
        self._calib = calibrate.CalibrationOverlay(mode=mode, on_result=self._on_calib_done)
        self._calib.show()

    def _on_calib_done(self, rect):
        self._calib = None
        if rect:
            x, y, w, h = [int(v) for v in rect]
            key = "team_region" if getattr(self, "_calib_mode", "team") == "team" else "dbm_region"
            ui_style.save_config_section("detect", enabled=True, **{key: [x, y, w, h]})
            try:
                self.app.cfg.setdefault("detect", {})["enabled"] = True
                self.app.cfg["detect"][key] = [x, y, w, h]
            except Exception:
                pass
            QMessageBox.information(self, "标定完成",
                                    f"已写入 config.yaml → detect.{key} = [{x}, {y}, {w}, {h}]\n并自动启用只读识别。")
        self.show()

    # ---------------- 关于与检查更新 ----------------
    def _build_about(self):
        page = QFrame()
        v = QVBoxLayout(page)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(10)
        title = QLabel("百战助手")
        title.setObjectName("sTitle")
        v.addWidget(title)
        desc = QLabel("剑网3百战备战与机制辅助工具。只读屏提示，不发送按键、不读内存、不注入游戏。")
        desc.setWordWrap(True)
        v.addWidget(desc)

        card = QFrame()
        card.setObjectName("sCard")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(10)
        vb = QVBoxLayout()
        vb.setSpacing(4)
        self.lbl_version = QLabel(f"版本 {updater.APP_VERSION} · {self.app.update_status()}")
        self.lbl_version.setObjectName("sVersion")
        vb.addWidget(self.lbl_version)
        gh = QLabel(f"GitHub: {updater.REPO_URL}")
        gh.setObjectName("sLink")
        gh.setCursor(Qt.CursorShape.PointingHandCursor)
        gh.mousePressEvent = lambda _e: QDesktopServices.openUrl(QUrl(updater.REPO_URL))
        vb.addWidget(gh)
        cl.addLayout(vb, 1)
        self.btn_check = QPushButton("检查更新")
        self.btn_check.setObjectName("primary")
        self.btn_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check.clicked.connect(self._on_check_update)
        cl.addWidget(self.btn_check)
        v.addWidget(card)
        self.app.update_checked.connect(self._on_update_result)

        self.lbl_notes = QLabel("")
        self.lbl_notes.setObjectName("sHint")
        self.lbl_notes.setWordWrap(True)
        v.addWidget(self.lbl_notes)

        v.addWidget(self._sec("隐私说明"))
        priv = QLabel(
            "本工具仅从公开 GitHub 仓库检查版本，不统计使用人数、不上传设备信息或游戏数据；"
            "角色技能、门派、设置均只保存在本地文件。"
        )
        priv.setObjectName("sHint")
        priv.setWordWrap(True)
        v.addWidget(priv)
        v.addStretch(1)
        return page

    def _on_check_update(self):
        self.btn_check.setEnabled(False)
        self.lbl_version.setText(f"版本 {updater.APP_VERSION} · 正在检查…")
        self.app.check_update(interactive=True)

    def _on_update_result(self, info: dict, err: str, manual: bool):
        if not manual:
            return
        self.btn_check.setEnabled(True)
        if err:
            self.lbl_version.setText(f"版本 {updater.APP_VERSION} · 检查失败，请稍后重试")
            self.lbl_notes.setText(str(err)[:160])
            return
        ver = str(info.get("version") or "")
        if ver and updater.is_newer(ver):
            self.lbl_version.setText(f"版本 {updater.APP_VERSION} · 发现新版本 {ver}")
            self.lbl_notes.setText(str(info.get("notes") or "")[:400])
        else:
            self.lbl_version.setText(f"版本 {updater.APP_VERSION} · 已是最新版本")
            self.lbl_notes.setText("")

    # ---------------- 通用行为 ----------------
    def _on_mute(self, checked: bool):
        try:
            self.app.set_sound_muted(bool(checked))
        except Exception as e:
            print("[settings] sound:", e)

    def _on_beep(self):
        try:
            self.app.beep()
        except Exception:
            pass

    def _on_opacity(self, v: int):
        self.lbl_op.setText(f"{v}%")
        try:
            self.app.overlay.set_opacity(v / 100.0)
        except Exception as e:
            print("[settings] opacity:", e)

    def _reset_defaults(self):
        for key, cap in self._captures.items():
            cap.key = self._defaults[key]
            cap._refresh()
        self._check_conflicts()

    def _on_captured(self, key):
        self._check_conflicts()

    def _dups(self) -> list[str]:
        seen, dups = {}, []
        for key, cap in self._captures.items():
            k = (cap.key or "none").lower()
            if k in ("", "none"):
                continue
            if k in seen:
                dups.append(k)
            seen[k] = key
        return dups

    def _check_conflicts(self):
        dups = set(self._dups())
        for cap in self._captures.values():
            cap.set_conflict((cap.key or "none").lower() in dups)
        if dups:
            self.lbl_conflict.setText("⚠ 快捷键冲突：" + "、".join(sorted(k.upper() for k in dups))
                                      + " 被多个功能占用，请改掉其中一个。")
        else:
            self.lbl_conflict.setText("")

    def _save(self):
        self._check_conflicts()
        if self._dups():
            QMessageBox.warning(self, "快捷键冲突", "有多个功能用了同一个按键，请先修改冲突的快捷键。")
            return
        mapping = {k: (cap.key or "none") for k, cap in self._captures.items()}
        err = self.app.set_hotkeys(mapping)
        if err:
            QMessageBox.warning(self, "快捷键部分未生效",
                                "已保存，但部分快捷键注册失败：\n" + err + "\n\n可以换一个不冲突的按键再试。")
        self.accept()
