from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QFont
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QVBoxLayout, QWidget

from .recommender import COLOR_HEX
from . import ui_style


def _esc(s) -> str:
    return html.escape(str(s))


def _chip(color: str, label: str, big: bool = False) -> str:
    bg = COLOR_HEX.get(color, "#666666")
    fg = "#101010" if color in ("白", "黄", "绿") else "#ffffff"
    size = "22px" if big else "12px"
    return (f'<span style="background-color:{bg}; color:{fg}; font-size:{size}; '
            f'font-weight:700;">&nbsp;{_esc(label)}&nbsp;</span>')


def _fmt_time(sec) -> str:
    sec = int(max(0, sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


class Overlay(QWidget):
    """置顶半透明悬浮窗（仅展示信息，不发送任何按键）。

    调整方式：
      - 左键拖动移动位置；
      - 右键菜单：透明度预设 / 总是置顶 / 锁住位置 / 鼠标穿透 / 回到默认位置 / 打开备战 / 隐藏；
      - Ctrl+滚轮：微调透明度（25%~100%）；
      - 位置、透明度、置顶、锁定都会写回 state.json（下次启动沿用）。
    """

    def __init__(self, cfg=None, state=None, on_state=None, on_open_prep=None):
        super().__init__()
        self.cfg = cfg or {}
        self.state_cb = on_state or (lambda **kw: None)
        self.open_prep_cb = on_open_prep
        st = dict(state or {})
        self.click_through = False
        self.locked = bool(st.get("locked", False))
        self.topmost = bool(st.get("topmost", True))
        self.opacity = float(st.get("opacity", self.cfg.get("opacity", 0.96)))
        self.opacity = min(1.0, max(0.25, self.opacity))
        self._drag_offset = None
        self._drag_moved = False
        self.floor = None

        self.setWindowFlags(self._flags())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(int(self.cfg.get("width", 460)))
        self.setToolTip("左键拖动移动 · 右键菜单调透明度/置顶/锁定 · Ctrl+滚轮改透明度")

        root = QFrame(self)
        root.setObjectName("root")
        ui_style.set_qss(root, 
            "QFrame#root{background: rgba(16,18,24,240);"
            " border:1px solid rgba(255,255,255,36); border-radius:14px;}"
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

        inner = QVBoxLayout(root)
        inner.setContentsMargins(0, 0, 0, 0)
        self.body = QLabel()
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setWordWrap(True)
        self.body.setFont(QFont("Microsoft YaHei", 10))
        ui_style.set_qss(self.body, 
            "color:#e8e8e8; padding:12px 14px; font-size:13px; background: transparent;"
        )
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.body.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        root.setCursor(Qt.CursorShape.SizeAllCursor)
        inner.addWidget(self.body)

        self.move(int(st.get("x", self.cfg.get("x", 60))), int(st.get("y", self.cfg.get("y", 120))))
        self.setWindowOpacity(self.opacity)
        self.set_status("就绪")

    # ---------- 交互 ----------
    def _flags(self):
        f = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.topmost:
            f |= Qt.WindowType.WindowStaysOnTopHint
        return f

    def _apply_flags(self):
        vis = self.isVisible()
        self.setWindowFlags(self._flags())
        if vis:
            self.show()

    def _save_state(self, **kw):
        self.state_cb(x=self.x(), y=self.y(), opacity=self.opacity,
                      topmost=self.topmost, locked=self.locked, **kw)

    def set_opacity(self, value: float, save: bool = True):
        self.opacity = min(1.0, max(0.25, float(value)))
        self.setWindowOpacity(self.opacity)
        if save:
            self._save_state()

    def set_topmost(self, on: bool):
        self.topmost = bool(on)
        self._apply_flags()
        self._save_state()

    def set_locked(self, on: bool):
        self.locked = bool(on)
        self._save_state()

    def reset_position(self):
        self.move(int(self.cfg.get("x", 60)), int(self.cfg.get("y", 120)))
        self._save_state()

    def toggle_click_through(self) -> bool:
        self.click_through = not self.click_through
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.click_through)
        self.show()
        return self.click_through

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.locked and not self.click_through:
            self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._drag_moved = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_offset)
            self._drag_moved = True

    def mouseReleaseEvent(self, e):
        if self._drag_offset is not None:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            if self._drag_moved:
                self._save_state()

    def mouseDoubleClickEvent(self, e):
        # 双击标题区：在 40% 与当前之间快速切换透明度（方便看背后游戏）
        if e.button() == Qt.MouseButton.LeftButton:
            self.set_opacity(0.45 if self.opacity > 0.6 else 0.96)

    def wheelEvent(self, e):
        # Ctrl+滚轮（或按住 Alt）微调透明度；普通滚动不拦截
        if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            step = 0.05 if e.angleDelta().y() > 0 else -0.05
            self.set_opacity(round(self.opacity + step, 2))
            e.accept()
        else:
            e.ignore()

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        ui_style.set_qss(menu, 
            "QMenu{background:#171b24;color:#e6e9ef;border:1px solid #2a3040;padding:4px;}"
            "QMenu::item{padding:4px 22px 4px 12px;}"
            "QMenu::item:selected{background:#243044;}"
            "QMenu::item:disabled{color:#6f7a8a;}"
            "QMenu::separator{height:1px;background:#2a3040;margin:4px 6px;}"
        )
        info = menu.addAction(f"透明度 {int(round(self.opacity * 100))}%")
        info.setEnabled(False)
        grp = QActionGroup(menu)
        for val in (1.0, 0.85, 0.7, 0.55, 0.4, 0.25):
            act = QAction(f"透明度 {int(val * 100)}%", menu, checkable=True)
            act.setChecked(abs(self.opacity - val) < 0.02)
            act.triggered.connect(lambda _=False, v=val: self.set_opacity(v))
            grp.addAction(act)
            menu.addAction(act)
        hint = menu.addAction("Ctrl+滚轮 微调 / 双击快速切换")
        hint.setEnabled(False)
        menu.addSeparator()
        a_top = QAction("总是置顶", menu, checkable=True)
        a_top.setChecked(self.topmost)
        a_top.triggered.connect(lambda: self.set_topmost(a_top.isChecked()))
        menu.addAction(a_top)
        a_lock = QAction("锁住位置（禁止拖动）", menu, checkable=True)
        a_lock.setChecked(self.locked)
        a_lock.triggered.connect(lambda: self.set_locked(a_lock.isChecked()))
        menu.addAction(a_lock)
        a_ct = QAction("鼠标穿透（F7）", menu, checkable=True)
        a_ct.setChecked(self.click_through)
        a_ct.triggered.connect(self.toggle_click_through)
        menu.addAction(a_ct)
        menu.addSeparator()
        a_pos = QAction("回到默认位置", menu)
        a_pos.triggered.connect(self.reset_position)
        menu.addAction(a_pos)
        a_prep = QAction("打开备战窗口（F3）", menu)
        if self.open_prep_cb:
            a_prep.triggered.connect(self.open_prep_cb)
        else:
            a_prep.setEnabled(False)
        menu.addAction(a_prep)
        a_hide = QAction("隐藏悬浮窗（F9 再显示）", menu)
        a_hide.triggered.connect(self.hide)
        menu.addAction(a_hide)
        menu.exec(e.globalPos())

    # ---------- 渲染 ----------
    def set_status(self, text: str):
        self.body.setText(f'<div style="color:#8b95a5;font-size:12px;">{_esc(text)}</div>')
        self.adjustSize()

    def render(self, st: dict):
        boss = st.get("boss")
        brk = st.get("brk")
        nxt = st.get("nxt")
        nxt_in = st.get("nxt_in")
        elapsed = st.get("elapsed") or 0
        running = bool(st.get("timeline_running"))
        result = st.get("result")
        loadout = st.get("loadout")
        demo = bool(st.get("demo"))
        cooldowns = st.get("cooldowns") or {}
        team = st.get("team") or {}
        usage = st.get("usage") or {}
        cur_idx = st.get("cur_idx")

        p = []
        head = "百战助手 · 半自动" + (" · DEMO" if demo else "")
        p.append(f'<div style="color:#8b95a5;font-size:11px;">{head}</div>')

        fl = st.get("floor")
        title = _esc(fl["boss"]) if (fl and fl.get("boss")) else (_esc(boss["name"]) if boss else "未识别BOSS")
        if boss and boss.get("partial"):
            title += ' <span style="color:#ff9f6b;font-size:11px;font-weight:400;">⚠破绽轴待补全</span>'
        timer_txt = f"计时 {_fmt_time(elapsed)}" if running else "F3 备战 · F5 计时"
        p.append(
            f'<div style="font-size:17px;font-weight:700;color:#ffffff;">{title}'
            f'<span style="color:#8b95a5;font-size:11px;font-weight:400;">　{timer_txt} · F8换BOSS</span></div>'
        )
        if fl:
            seg = f'<span style="color:#7fd1ff;">{int(fl.get("level", 0))}层</span>'
            if fl.get("elite"):
                seg += ' <span style="color:#c792ea;">精英</span>'
            if fl.get("variant"):
                seg += ' <span style="color:#ff9f6b;font-weight:700;">异变</span>'
            if fl.get("tag") or fl.get("reward"):
                seg += (f' <span style="color:#ffd166;">{_esc(fl.get("tag", ""))}'
                        f'{(" " + str(int(fl.get("reward") or 0))) if fl.get("reward") else ""}</span>')
            tip = _esc(fl.get("desc", ""))
            p.append(f'<div style="font-size:11px;color:#9aa4b2;margin-top:1px;" title="{tip}">{seg}</div>')
        p.append('<div style="border-top:1px solid #2a2f3a;margin:7px 0;"></div>')

        # ---- 当前破绽 ----
        if brk:
            color = brk.get("color", "白")
            level = int(brk.get("level", 1))
            name = brk.get("name", "") or ""
            tags = []
            if brk.get("zhenyuan"):
                tags.append("★真元连闪")
            if color == "白":
                tags.append("任意色可打")
            if brk.get("rage"):
                tags.append(f"怒{brk['rage']}")
            tag_html = " ".join(
                f'<span style="color:#ffd166;font-size:12px;">{_esc(t)}</span>' for t in tags
            )
            p.append('<div style="color:#8b95a5;font-size:11px;">当前破绽</div>')
            p.append(
                f'<div style="margin-top:2px;">{_chip(color, f"{color}{level}", big=True)} '
                f'<span style="font-size:15px;color:#ffffff;font-weight:600;">{_esc(name)}</span> '
                f'{tag_html}</div>'
            )
        else:
            if boss and not boss.get("breaks"):
                p.append('<div style="color:#ff9f6b;font-size:12px;">该 BOSS 暂无破绽轴数据（F3 备战窗口可看技能/攻略链接）</div>')
            else:
                p.append('<div style="color:#8b95a5;font-size:12px;">当前无破绽（F10 手动推进 / 开启 detect）</div>')

        if nxt:
            n_in = f"{int(nxt_in)}s后" if nxt_in is not None else "下一个"
            nxt_lbl = f'{nxt["color"]}{nxt["level"]}'
            p.append(
                f'<div style="margin-top:4px;font-size:12px;color:#b7c0cc;">下一个：'
                f'{_chip(nxt["color"], nxt_lbl)} '
                f'{_esc(nxt.get("name", ""))} '
                f'<span style="color:#7fd1ff;">{n_in}</span></div>'
            )

        # ---- 自身推荐 ----
        if result and result.get("primary"):
            p.append('<div style="margin-top:9px;color:#7fd1ff;font-weight:700;font-size:13px;">推荐释放</div>')
            for i, r in enumerate(result["primary"][:3]):
                cd_tag = (f'<span style="color:#ff7b72;">CD {r["cd_left"]}s</span> '
                          if r.get("cd_left") else "")
                p.append(
                    f'<div style="margin-top:4px;">'
                    f'<span style="color:#ffd166;font-weight:700;">{i + 1}. {_esc(r["name"])}</span> '
                    f'<span style="color:#ffd166;">{r["chong"]}重</span> {cd_tag}'
                    f'<span style="color:#8b95a5;font-size:12px;">'
                    f'{_esc(r["color"])}·{r["cd"]}s·{_esc(r["role"])}·{r["break_level"]}级破</span>'
                    f'</div>'
                    f'<div style="color:#9aa4b2;font-size:11px;margin-left:14px;">'
                    f'{_esc("；".join(r["reasons"]))}</div>'
                )

        for w in (result or {}).get("warnings", []):
            p.append(f'<div style="color:#ff9f6b;font-size:12px;margin-top:4px;">⚠ {_esc(w)}</div>')

        if result and result.get("combos"):
            p.append('<div style="margin-top:8px;color:#c792ea;font-weight:700;font-size:13px;">融合破绽</div>')
            for c in result["combos"][:2]:
                p.append(f'<div style="font-size:12px;color:#d6dbe3;margin-left:2px;">{_esc(c["text"])}</div>')

        if result and result.get("offcolor"):
            p.append('<div style="margin-top:6px;color:#8b95a5;font-size:11px;">空放打精/耐（不吃破绽伤害，仍吃精耐加成）</div>')
            p.append(f'<div style="font-size:12px;color:#d6dbe3;">{_esc("、".join(result["offcolor"]))}</div>')

        # ---- 技能 CD ----
        if cooldowns:
            txt = " · ".join(
                f"{n} {int(sec) + 1}s" for n, sec in sorted(cooldowns.items(), key=lambda kv: kv[1])
            )
            p.append('<div style="margin-top:8px;color:#8b95a5;font-size:11px;">技能CD（F4 确认释放首选技能）</div>')
            p.append(f'<div style="font-size:12px;color:#ffd166;">{_esc(txt)}</div>')

        # ---- 队友监控 ----
        members = team.get("members") or []
        if members:
            p.append('<div style="margin-top:9px;color:#7fd1ff;font-weight:700;font-size:13px;">队友监控</div>')
            row = None
            if cur_idx is not None and team.get("plan_rows") and cur_idx < len(team["plan_rows"]):
                row = team["plan_rows"][cur_idx]
            for m in members:
                carry_map = m.get("carry") or {}
                src_skills = carry_map or m.get("skills") or {}
                carry = "、".join(
                    f"{n}{c}重" for n, c in sorted(src_skills.items(), key=lambda kv: -kv[1])[:3]
                ) or "未配置"
                carry_tag = "" if carry_map else "（未设携带，按拥有算）"
                assign = ""
                if row is not None:
                    cand = next((c for c in row["cands"] if c["member"] == m["name"]), None)
                    st_use = usage.get(f"{cur_idx}|{m['name']}", "unknown")
                    icon = {"used": "✓", "unused": "✗", "unknown": "?"}[st_use]
                    if cand:
                        col = "#7ee787" if st_use == "used" else ("#ff7b72" if st_use == "unused" else "#9aa4b2")
                        lvl = "" if cand["level_ok"] else "⚠保底"
                        sk_txt = _esc(cand["skill"]) if cand.get("combo") else f'{_esc(cand["skill"])}({cand["chong"]}重)'
                        assign = (f' <span style="color:{col};">→{sk_txt}'
                                  f'{lvl} {icon}</span>')
                    else:
                        assign = ' <span style="color:#ff9f6b;">→无可用技能 ⚠</span>'
                p.append(
                    f'<div style="font-size:12px;margin-top:2px;">'
                    f'<span style="color:#ffffff;font-weight:600;">{_esc(m["name"])}</span> '
                    f'<span style="color:#8b95a5;font-size:11px;">{_esc(carry)}{_esc(carry_tag)}</span>{assign}</div>'
                )

            if row is not None and row.get("gap"):
                b = row["break"]
                p.append(f'<div style="color:#ff9f6b;font-size:12px;margin-top:3px;">'
                         f'⚠ 本次{_esc(b["color"])}{b["level"]}破绽：全队无人有对应颜色技能</div>')
            elif row is not None and row.get("weak"):
                b = row["break"]
                p.append(f'<div style="color:#ff9f6b;font-size:12px;margin-top:3px;">'
                         f'⚠ 本次{_esc(b["color"])}{b["level"]}破绽：全队只能保底（等级不足）</div>')

            tl = team.get("loadout")
            if tl:
                items = []
                for pl in tl.get("plan", []):
                    picks = "、".join(
                        (f"{n}({c}重)" if c else f"{n}(无)") for n, c in pl.get("picks", [])
                    ) or "—"
                    items.append(f'{pl["member"]}: {picks}')
                p.append('<div style="margin-top:6px;color:#8b95a5;font-size:11px;">团队携带建议（每人3格）</div>')
                p.append(f'<div style="font-size:11px;color:#d6dbe3;">{_esc("；".join(items))}</div>')
                if tl.get("uncovered"):
                    p.append(f'<div style="color:#ff9f6b;font-size:11px;">团队缺口: {_esc("、".join(tl["uncovered"]))}</div>')

        # ---- 破绽轴 ----
        if boss and boss.get("breaks"):
            p.append('<div style="margin-top:9px;color:#8b95a5;font-size:11px;">本场破绽轴</div>')
            for i, b in enumerate(boss["breaks"]):
                active = (cur_idx is not None and i == cur_idx) or (
                    cur_idx is None and brk
                    and b["color"] == brk.get("color")
                    and int(b["level"]) == int(brk.get("level", 0))
                )
                bg = "background-color:#1f2a3a;" if active else ""
                t_txt = (f'<span style="color:#7fd1ff;font-size:11px;">[t={int(float(b["t"]))}s]</span> '
                         if b.get("t") is not None else "")
                zy = ' <span style="color:#ffd166;font-size:11px;">★真元</span>' if b.get("zhenyuan") else ""
                note = (f' <span style="color:#6f7a8a;font-size:11px;">{_esc(b["note"])}</span>'
                        if b.get("note") else "")
                lbl = f'{b["color"]}{b["level"]}'
                p.append(
                    f'<div style="{bg}margin-top:2px;padding:1px 2px;font-size:12px;">{t_txt}'
                    f'{_chip(b["color"], lbl)} '
                    f'<span style="color:#d6dbe3;">{_esc(b["name"])}</span>{zy}{note}</div>'
                )

        if boss and boss.get("tips"):
            p.append('<div style="margin-top:8px;color:#8b95a5;font-size:11px;">要点</div>')
            for t in boss["tips"][:2]:
                p.append(f'<div style="color:#b7c0cc;font-size:11px;margin-top:1px;">· {_esc(t)}</div>')

        # ---- 自身携带建议 ----
        if loadout:
            items = []
            for r in loadout:
                if r["have"] > 0:
                    s = f'{r["want"]}({r["have"]}重)'
                    if r.get("low"):
                        s += "⚠偏低"
                    if r["alt"]:
                        s += f'→可换{r["alt"]}({r["alt_chong"]}重)'
                else:
                    s = f'{r["want"]}(无)'
                    if r["alt"]:
                        s += f'→{r["alt"]}({r["alt_chong"]}重)'
                items.append(s)
            p.append('<div style="margin-top:8px;color:#8b95a5;font-size:11px;">本场推荐携带（按你的重数）</div>')
            p.append(f'<div style="font-size:11px;color:#d6dbe3;">{_esc("；".join(items))}</div>')

        p.append(
            '<div style="margin-top:9px;border-top:1px solid #2a2f3a;padding-top:6px;'
            'color:#5f6b7a;font-size:10px;">'
            'F2 导入队伍 · F3 备战/机制图 · F4 确认释放 · F5 计时 · F6 重置 · F7 穿透 · F8 换BOSS · F9 显隐 · F10 推进破绽'
            '<br>拖动移动 · 右键菜单调透明度/置顶/锁定 · Ctrl+滚轮改透明度 · 双击切换半透明</div>'
        )

        self.body.setText("".join(p))
        try:
            need = self.body.heightForWidth(self.width())
            if need and need > 0:
                self.body.setMinimumHeight(need)
        except Exception:
            pass
        self.adjustSize()
