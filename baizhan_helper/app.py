from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication

from . import guides as G
from . import ui_style
from . import updater
from . import weekly as W
from .accounts import Accounts
from .cooldowns import Cooldowns
from .favorites import Favorites
from .mechanics import load_mechanics, resolve_route_mechanics
from .overlay import Overlay
import yaml

from .profile import load_bosses, load_config, load_profile, load_skills
from .recommender import recommend, required_chong, suggest_loadout
from .routes import find_route, load_routes, recommend_route
from .team import Member, parse_skills_text, plan_team, suggest_team_loadout, team_check
from .timeline import Timeline

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state.json"


def load_phases(path) -> dict:
    """读取 data/phases.yaml -> {boss名: [阶段, ...]}。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    out = {}
    for boss, v in (data.get("bosses") or {}).items():
        out[boss] = list((v or {}).get("phases") or [])
    return out


def load_credits(path) -> list[dict]:
    """读取 data/credits.yaml -> 参考资料来源列表。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    return list(data.get("credits") or [])


def load_tier_deltas(path) -> dict[int, list[dict]]:
    """读取各阶新增技能/机制；无新增的阶数不在界面提供切换。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    out: dict[int, list[dict]] = {}
    for k, v in (data.get("tiers") or {}).items():
        try:
            out[int(k)] = list(v or [])
        except (TypeError, ValueError):
            pass
    return out


def load_phase_flows(path) -> dict:
    """读取 data/phase_flows.yaml -> {BOSS名: flow}。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return dict(data.get("bosses") or {})
    except Exception:
        return {}


def load_boss_meta(path) -> dict:
    """读取 data/boss_meta.yaml -> {BOSS名: {category, ...}}。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return dict(data.get("bosses") or {})
    except Exception:
        return {}


def load_boss_tiers(path) -> dict:
    """读取 data/boss_tier_deltas.yaml -> {BOSS名: {category, tiers}}。"""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return dict(data.get("bosses") or {})
    except Exception:
        return {}


def load_state() -> dict:
    if not STATE.exists():
        return {}
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def save_state(data: dict) -> None:
    try:
        STATE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        print("[state] 保存失败:", e)


class HotkeyBridge(QObject):
    sig = Signal(str)


class OnlineGuideThread(QThread):
    """后台抓取 魔盒 + B站 网络攻略（不阻塞界面）。"""
    progressed = Signal(str)
    done = Signal(dict, str)

    def __init__(self, root, targets, force: bool = False, parent=None):
        super().__init__(parent)
        self.root = root
        self.targets = list(targets)
        self.force = force

    def run(self):
        try:
            cache, msg = G.update_online_cache(
                self.root, self.targets, force=self.force,
                log=lambda s: self.progressed.emit(s),
            )
        except Exception as e:
            cache, msg = G.load_online_cache(self.root), f"网络攻略获取失败：{e}"
        self.done.emit(cache, msg)


class PackSyncThread(QThread):
    """后台同步作者攻略包。"""
    done = Signal(dict, str)

    def __init__(self, url: str, root, parent=None):
        super().__init__(parent)
        self.url = url
        self.root = root

    def run(self):
        pack, err = G.download_pack(self.url, self.root)
        self.done.emit(pack or {}, err)


class App(QObject):
    update_checked = Signal(dict, str, bool)   # (版本信息, 错误信息, 是否手动触发)

    def __init__(self, demo: bool = False, boss_name: str | None = None):
        super().__init__()
        self.state = load_state()
        self.cfg = load_config(ROOT / "config.yaml")
        self.accounts = Accounts(ROOT, self.cfg)      # 多账号技能档案（data/accounts.yaml）
        self.profile = self.accounts.profile()
        self.favorites = Favorites(ROOT)              # 常用（收藏）技能 data/favorites.yaml
        self.skills = load_skills(ROOT / "data" / "skills.yaml")
        self.bosses = load_bosses(ROOT / "data" / "bosses.yaml")
        self.mechanics = load_mechanics(ROOT / "data" / "mechanics.yaml")
        self.phases = load_phases(ROOT / "data" / "phases.yaml")
        self.phase_flows = load_phase_flows(ROOT / "data" / "phase_flows.yaml")
        self._credits = load_credits(ROOT / "data" / "credits.yaml")
        self.tier_deltas = load_tier_deltas(ROOT / "data" / "tier_deltas.yaml")
        self.boss_meta = load_boss_meta(ROOT / "data" / "boss_meta.yaml")
        self.boss_tiers = load_boss_tiers(ROOT / "data" / "boss_tier_deltas.yaml")
        # 攻略：内置 routes.yaml ← 网络自动攻略 ← 作者攻略包 ← 本地 my_routes.yaml
        self._base_routes = load_routes(ROOT / "data" / "routes.yaml")
        self._online = G.load_online_cache(ROOT)
        self.routes, self.routes_meta = G.merge_routes(ROOT, self._base_routes, self._online)
        self._guide_thread = None
        self._pack_thread = None
        self.route_choice: dict[str, str] = {}   # BOSS 名 -> 用户手动选的打法 id
        self.route_rec: dict = {}
        self.cur_route: dict | None = None

        # 本周 130 层地图（每周一开服自动拉取；失败用缓存）
        self.weekly, self.weekly_msg = W.load_weekly()
        self.weekly_status = W.status_text(self.weekly)
        if self.weekly_msg:
            print("[weekly]", self.weekly_msg)
        self.floor: int | None = None
        self.floor_info: dict | None = None
        ov = self.state.get("tier_override")
        self.tier_override: int | None = int(ov) if ov else None   # 备战页手调的阶数（换层自动清除）
        # 音效：默认关闭（设置面板里可开）
        sm = self.state.get("sound_muted")
        self.sound_muted: bool = True if sm is None else bool(sm)
        self._synth: dict | None = None

        # 外观与更新（从 config.yaml → ui 段恢复）
        uicfg = self.cfg.get("ui") or {}
        ui_style.THEME_MODE = str(uicfg.get("theme_mode") or "dark")
        ui_style.LAST_DARK_THEME = str(uicfg.get("last_dark_theme") or "dark_blue")
        ui_style.CUSTOM_COLOR = str(uicfg.get("custom_color") or "#6ea8ff")
        ui_style.BG_IMAGE = str(uicfg.get("background") or "")
        ui_style.BG_BLUR = int(uicfg.get("bg_blur") or 0)
        ui_style.BG_DIM = int(uicfg.get("bg_dim") if uicfg.get("bg_dim") is not None else 35)
        self.auto_update = bool(uicfg.get("auto_check_update", True))
        self.update_info: dict = {}
        self.update_error: str = ""
        self._update_manual = False
        self._updating = False
        self._checker = updater.UpdateChecker(self)
        self._checker.done.connect(self._on_update_checked)
        qapp = QApplication.instance()
        if qapp is not None:
            qapp.aboutToQuit.connect(self._cleanup)

        self.boss_idx = 0
        start_floor = None
        if boss_name:
            idx = next((i for i, b in enumerate(self.bosses)
                        if b["name"] == boss_name or boss_name in b.get("aliases", [])), None)
            if idx is not None:
                self.boss_idx = idx
            cands = [f for f in (self.weekly or {}).get("floors", [])
                     if f["boss"] == boss_name or boss_name in f["boss"]]
            cands.sort(key=lambda f: (f["level"] < 81, f["level"]))
            if cands:
                start_floor = cands[0]["level"]
        if start_floor is None:
            start_floor = self.state.get("last_floor")
        if start_floor is not None and not W.floor_info(self.weekly, start_floor):
            start_floor = None
        if start_floor is None and self.weekly and self.weekly.get("floors"):
            start_floor = 81 if W.floor_info(self.weekly, 81) else int(self.weekly["floors"][0]["level"])
        self._start_floor = int(start_floor) if start_floor is not None else None

        self.demo = demo
        self.timeline = Timeline()
        self.cooldowns = Cooldowns()
        self.usage: dict[str, str] = {}     # "破绽索引|成员" -> used/unused/unknown
        self.ocr_break = None
        self.ocr_break_ts = 0.0
        self.team_members: list[Member] = []
        self.team_plan: list = []
        self.team_loadout: dict = {}
        self.team_chk: dict = {}
        self.prep = None
        self.cur = None
        self.nxt = None
        self.nxt_in = None
        self.cur_idx = None
        self.result = None
        self._last_sig = None
        self._dirty = True

        self._hotkey_handles = []
        self._keyboard = None
        self.bridge = HotkeyBridge()
        self.bridge.sig.connect(self.on_hotkey)

        self.overlay = Overlay(
            self.cfg.get("overlay", {}),
            state=self.state.get("overlay") or {},
            on_state=self._on_overlay_state,
            on_open_prep=self.open_prep,
        )
        self.overlay.show()

        self._init_team()
        if self._start_floor is not None:
            self.set_floor(self._start_floor, source="start", notify=False, save=False, reset=False)
        else:
            self._rebuild_team()
        self._setup_hotkeys()

        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start(500)

        # 每 30 分钟检查一次「本周地图」是否过期（周一 07:00 开服后自动换新），不重启也能更新
        self._week_timer = QTimer(self)
        self._week_timer.timeout.connect(self._check_week)
        self._week_timer.start(30 * 60 * 1000)

        self.demo_timer = QTimer(self)
        self.demo_timer.timeout.connect(self._demo_manual_tick)

        if demo:
            self._start_demo()
        else:
            det = self.cfg.get("detect", {}) or {}
            if det.get("enabled") and det.get("dbm_region"):
                self.start_detector(det)

        self._compute()
        self.render()

        # 启动后台任务：① 网络攻略过期/缺失时自动刷新 ② 配置了作者攻略源且到期时自动同步
        QTimer.singleShot(900, self._startup_guides)

    # ---------- 状态持久化（悬浮窗位置/透明度/置顶/上次层数） ----------
    def _on_overlay_state(self, **kw):
        ov = dict(self.state.get("overlay") or {})
        ov.update(kw)
        self.state["overlay"] = ov
        save_state(self.state)

    def _save_state(self, **kw):
        self.state.update(kw)
        save_state(self.state)

    # ---------- 层数 / BOSS ----------
    def _resolve_boss(self, name: str):
        """层数 BOSS 名 → bosses.yaml 记录（精确 → 别名包含，如 程沐华·青年 归到 程沐华）。"""
        for i, b in enumerate(self.bosses):
            if b["name"] == name:
                return i, b
        for i, b in enumerate(self.bosses):
            for al in [b["name"]] + list(b.get("aliases") or []):
                if al and (al in name or name in al):
                    return i, b
        return -1, None

    def set_floor(self, level: int, source: str = "", notify: bool = True,
                  save: bool = True, reset: bool = True):
        """切到本周地图的某一层（层数决定 BOSS；异变/新 BOSS 没有内置数据也能显示）。"""
        fl = W.floor_info(self.weekly, level)
        if not fl:
            return False
        old_floor = self.floor
        if old_floor is not None and int(old_floor) != int(level):
            self.tier_override = None      # 换层：阶数恢复按层数自动计算
        self.floor = int(level)
        self.floor_info = fl
        idx, _b = self._resolve_boss(fl["boss"])
        self.boss_idx = idx
        self._synth = None
        if idx < 0:
            self._synth = {
                "name": fl["boss"], "aliases": [fl["boss"]], "breaks": [],
                "recommend": [], "tips": [], "partial": False, "synthetic": True,
            }
        if reset:
            self._hard_reset()
            self.timeline.reset()
        self._rebuild_team()
        if self.demo and reset:
            self._start_demo()
        self._compute()
        self.render()
        if notify:
            self.refresh_prep()
        if save:
            self._save_state(last_floor=self.floor, tier_override=self.tier_override)
        return True

    def _check_week(self):
        if not W.is_current(W.read_cache()):
            msg = self.refresh_weekly()
            print("[weekly] 自动刷新:", msg or "成功")
            if self.prep is not None and self.prep.isVisible():
                self.prep.refresh()

    def refresh_weekly(self) -> str:
        """强制联网刷新本周 130 层地图。返回提示文字。"""
        w, msg = W.load_weekly(force=True, timeout=10)
        if w:
            self.weekly = w
            self.weekly_status = W.status_text(w)
            if self.floor is not None:
                if W.floor_info(self.weekly, self.floor):
                    self.set_floor(self.floor, source="weekly", reset=False, save=False)
                else:
                    self.floor = None
                    self.floor_info = None
        err = msg or (self.weekly_msg if not w else "")
        self.render()
        if err:
            print("[weekly]", err)
        return err

    # ---------- 数据 ----------
    def boss(self):
        if self._synth:
            return self._synth
        if not self.bosses or self.boss_idx is None or self.boss_idx < 0:
            return None
        return self.bosses[self.boss_idx % len(self.bosses)]

    def _prep_cfg(self) -> dict:
        return self.cfg.get("prep", {}) or {}

    def _tier(self) -> int:
        """当前阶数（只取 8~13 阶：低阶没有压力也没意义）。
        优先用手调的阶数；否则按层数算（1-10 层 = 1 阶 … 121-130 层 = 13 阶）；没选层数用账号兜底。"""
        if self.tier_override:
            return max(8, min(13, int(self.tier_override)))
        t = None
        if self.floor:
            t = W.tier_of_floor(self.floor)
        if not t:
            t = int(getattr(self.profile, "tier", 9) or 9)
        return max(8, min(13, int(t)))

    def tier_is_manual(self) -> bool:
        """当前阶数是否来自手调（与层数推导值不同）。"""
        if not self.tier_override:
            return False
        derived = W.tier_of_floor(self.floor) if self.floor else None
        return self.tier_override != derived

    def boss_category(self) -> str:
        """当前 BOSS 分类：普通 / 精英 / 异象。仅精英与异象 BOSS 有阶数技能变化。"""
        b = self.boss()
        if not b:
            return "普通"
        m = (self.boss_meta or {}).get(b["name"]) or {}
        cat = str(m.get("category") or "")
        if cat in ("普通", "精英", "异象"):
            return cat
        fl = getattr(self, "floor_info", None) or {}
        if fl.get("variant"):
            return "异象"
        if fl.get("elite"):
            return "精英"
        return "普通"

    def tier_applicable(self) -> bool:
        """是否显示阶数切换：普通 BOSS 不显示，精英/异象才显示。"""
        return self.boss_category() in ("精英", "异象")

    def boss_tier_changes(self, tier: int) -> list[dict]:
        """当前精英/异象 BOSS 在指定阶数的技能变化/新增条目（含本阶新增标记）。"""
        if not self.tier_applicable():
            return []
        b = self.boss()
        if not b:
            return []
        rec = (self.boss_tiers or {}).get(b["name"]) or {}
        raw = list((rec.get("tiers") or {}).get(str(int(tier))) or [])
        out = []
        for e in raw:
            kind = str(e.get("kind") or "")
            mn = int(e.get("min_tier") or 8)
            if kind == "patch":
                badge = "后续改动"
            elif mn == int(tier):
                badge = "本阶新增" if kind in ("exact", "above") else f"自{mn}阶起"
            else:
                badge = f"自{mn}阶起"
            out.append(dict(e, badge=badge))
        return out

    def tier_extras(self, tier: int) -> list[dict]:
        """指定阶相对上一阶新增的技能/机制条目。"""
        if not self.tier_applicable():
            return []
        cur = self.boss_tier_changes(tier)
        if tier <= 8:
            return cur
        prev = {e.get("name") for e in self.boss_tier_changes(tier - 1)}
        return [e for e in cur if e.get("name") not in prev]

    def tier_options(self) -> list[tuple[int, str, list[dict]]]:
        """普通 BOSS 隐藏阶数；精英/异象默认只给 8~10，若 11~13 有新增技能才列出对应阶。"""
        cur = self._tier()
        if not self.tier_applicable():
            return [(cur, str(cur), [])]
        # 该 BOSS 有明确阶数技能变化 → 列全 8~13（当前版本最高 13 阶）；
        # 完全无阶数变化 → 只给 8~10，不冗余列出每一阶
        if any(self.tier_extras(t) for t in range(8, 14)):
            tiers = set(range(8, 14)) | {cur}
        else:
            tiers = {8, 9, 10, cur}
        out = []
        for t in sorted(tiers):
            ex = self.tier_extras(t)
            out.append((t, f"{t}阶" + (f" +{len(ex)}" if ex else ""), ex))
        return out

    def tier_delta_text(self, tier: int) -> str:
        """阶数差异提示：强调当前阶新增/变化的技能；普通 BOSS 明确说明无阶数变化。"""
        if not self.tier_applicable():
            return "普通 BOSS · 无阶数技能变化，无需区分阶数"
        ex = self.tier_extras(tier)
        if not ex:
            return f"{self.boss_category()} BOSS · 当前最高 13 阶；{tier} 阶无新增技能（沿用低阶）"
        names = "、".join(str(e.get("name") or "") for e in ex[:5])
        return f"{tier} 阶新增/变化 {len(ex)} 项：{names}" + ("…" if len(ex) > 5 else "")

    def loadout(self):
        b = self.boss()
        if not b:
            return []
        rec = self.cur_route.get("recommend") if self.cur_route else None
        return suggest_loadout(b, self.profile, self.skills, tier=self._tier(),
                               rules=self._prep_cfg().get("min_chong_by_tier"),
                               recommend=rec or None)

    def boss_stance(self) -> str:
        """BOSS 级站位要求：从攻略要点提取『主T拉背对 / 其余人背后输出』等。"""
        b = self.boss()
        if not b:
            return ""
        m = (self.boss_meta or {}).get(b["name"]) or {}
        for tip in (m.get("tips") or []):
            s = str(tip or "")
            if "背后" in s or "身后" in s or "背对" in s:
                import re as _re
                seg = _re.search(r"[^。；\n]{0,40}(?:背后|身后|背对)[^。；\n]{0,40}", s)
                if seg:
                    return "除主T外站 BOSS 身后（" + seg.group(0).strip() + "）"
        return ""

    def boss_flow(self) -> dict:
        """当前 BOSS 的结构化阶段循环（开局/随机池/循环/破绽/转阶段）。"""
        b = self.boss()
        return dict((self.phase_flows or {}).get(b["name"]) or {}) if b else {}

    def boss_phases(self) -> list:
        """当前 BOSS 的阶段划分（阶段名/进入条件/技能）。"""
        b = self.boss()
        if not b:
            return []
        return list((self.phases or {}).get(b["name"]) or [])

    def credits(self) -> list:
        """参考攻略与工具来源列表。"""
        return list(self._credits or [])

    def route_mechanics(self):
        """当前打法对应的机制列表（按 route.mechanics 过滤 + extra_mechanics）。"""
        b = self.boss()
        base = (self.mechanics or {}).get(b["name"], []) if b else []
        return resolve_route_mechanics(self.cur_route or {}, base)

    def _init_team(self):
        tcfg = self.cfg.get("team", {}) or {}
        members: list[Member] = []
        if tcfg.get("include_self", True):
            members.append(Member(
                name=self.profile.name or "你",
                skills=dict(self.profile.skills),
                carry=list(self.profile.carry or []),
                jing=self.profile.jing, nai=self.profile.nai,
                source="manual",
            ))
        for m in tcfg.get("members", []) or []:
            skills = {k: int(v or 0) for k, v in (m.get("skills") or {}).items()}
            carry = m.get("carry")
            if isinstance(carry, dict):
                carry = {k: int(v or 0) for k, v in carry.items()}
            elif carry:
                carry = list(carry)
            else:
                carry = {}
            members.append(Member(
                name=m.get("name", "队友"), skills=skills, carry=carry,
                jing=m.get("jing"), nai=m.get("nai"), source="manual",
            ))
        self.team_members = members

    def _rebuild_team(self):
        b = self.boss()
        self.route_rec = recommend_route(
            self.routes.get(b["name"]) if b else None,
            self.profile.skills, self.skills, members=self.team_members,
            fallback_chong=required_chong(self._tier(), self._prep_cfg().get("min_chong_by_tier")),
        )
        self.cur_route = find_route(self.route_rec, self.route_choice.get(b["name"]) if b else None)
        rec = self.cur_route.get("recommend") if self.cur_route else None
        self.team_plan = plan_team(b, self.team_members, self.skills) if b else []
        self.team_loadout = suggest_team_loadout(
            b, self.team_members, self.skills, recommend=rec or None
        ) if b else {}
        self.team_chk = team_check(
            b, self.team_members, self.skills, tier=self._tier(),
            rules=self._prep_cfg().get("min_chong_by_tier"),
        ) if b else {}

    def set_route(self, route_id: str, refresh_prep: bool = True):
        """手动切换当前 BOSS 的打法（只影响本场提示/携带建议，不改任何游戏数据）。"""
        b = self.boss()
        if not b or not route_id:
            return
        ids = {r["id"] for r in (self.route_rec.get("routes") or [])}
        if route_id not in ids:
            return
        self.route_choice[b["name"]] = route_id
        self._rebuild_team()
        self._compute()
        self.render()
        if refresh_prep:
            self.refresh_prep()

    def team_state(self):
        return {
            "members": [
                {
                    "name": m.name, "skills": m.skills, "carry": m.carry_map(),
                    "jing": m.jing, "nai": m.nai, "source": m.source,
                }
                for m in self.team_members
            ],
            "plan_rows": self.team_plan,
            "loadout": self.team_loadout,
            "check": self.team_chk,
        }

    # ---------- 外部（备战窗口 / 热键）调用 ----------
    def refresh_prep(self):
        if self.prep is not None and self.prep.isVisible():
            self.prep.refresh()

    def open_prep(self):
        if self.prep is None:
            from .prep import PrepWindow

            self.prep = PrepWindow(self)
        self.prep.show()
        self.prep.raise_()
        self.prep.activateWindow()
        self.prep.refresh()

    def open_picker(self):
        """打开本周层数面板（F8）：直接在主窗口内嵌显示，不弹独立小窗口。"""
        if self.prep is None:
            from .prep import PrepWindow

            self.prep = PrepWindow(self)
        self.prep.show()
        self.prep.raise_()
        self.prep.activateWindow()
        self.prep.refresh()
        self.prep.show_floor_picker()

    def recompute(self):
        self._rebuild_team()
        self._compute()
        self.render()

    def set_boss_index(self, idx: int, refresh_prep: bool = True):
        if not self.bosses or not (0 <= idx < len(self.bosses)):
            return
        self.boss_idx = idx
        self._synth = None
        self._hard_reset()
        self._rebuild_team()
        if self.demo:
            self._start_demo()
        self._compute()
        self.render()
        if refresh_prep:
            self.refresh_prep()

    def set_tier(self, tier: int, refresh_prep: bool = True):
        """手动调整阶数（备战页/技能页评估用）。与层数推导值相同则恢复自动；换层时自动清除手调值。"""
        val = max(8, min(13, int(tier)))
        derived = W.tier_of_floor(self.floor) if self.floor else None
        derived = max(8, min(13, derived)) if derived else None
        self.tier_override = None if (derived and val == derived) else val
        self._save_state(tier_override=self.tier_override)
        self._compute()
        self.render()
        if refresh_prep:
            self.refresh_prep()

    # ---------- 多账号 ----------
    def _after_profile_change(self):
        self.profile = self.accounts.profile()
        tcfg = self.cfg.get("team", {}) or {}
        if tcfg.get("include_self", True) and self.team_members:
            m = self.team_members[0]
            m.name = self.profile.name or "你"
            m.skills = dict(self.profile.skills)
            m.carry = list(self.profile.carry or [])
            m.jing, m.nai = self.profile.jing, self.profile.nai
            m.source = "manual"
        self._rebuild_team()
        self._compute()
        self.render()
        if self.prep is not None and self.prep.isVisible():
            self.prep.refresh()

    def switch_account(self, name: str) -> bool:
        ok = self.accounts.set_active(name)
        if ok:
            self._after_profile_change()
        return ok

    def add_account(self, name: str, copy_current: bool = True) -> tuple[bool, str]:
        ok, msg = self.accounts.create(name, self.accounts.active if copy_current else None)
        if ok:
            self._after_profile_change()
        return ok, msg

    def rename_account(self, new_name: str) -> tuple[bool, str]:
        ok, msg = self.accounts.rename(self.accounts.active, new_name)
        if ok:
            self._after_profile_change()
        return ok, msg

    def delete_account(self, name: str | None = None) -> tuple[bool, str]:
        ok, msg = self.accounts.delete(name or self.accounts.active)
        if ok:
            self._after_profile_change()
        return ok, msg

    def set_skill_chong(self, skill: str, chong: int):
        """当前账号某技能重数（0=未学），保存到 data/accounts.yaml。"""
        self.accounts.set_skill(skill, chong)
        self._after_profile_change()

    def set_school(self, school: str):
        """设置当前账号的门派：纯显示字段，不影响技能/精耐，只刷新角色页。"""
        self.accounts.set_school(school)
        if self.prep is not None and self.prep.isVisible():
            ct = getattr(self.prep, "char_tab", None)
            if ct is not None:
                ct.refresh()

    def set_carry(self, skill: str, on: bool) -> tuple[bool, str]:
        ok, msg = self.accounts.set_carry(skill, on)
        if ok:
            self._after_profile_change()
        return ok, msg

    # ---------- 常用（收藏）技能 ----------
    def is_favorite(self, skill: str) -> bool:
        return self.favorites.has(skill)

    def toggle_favorite(self, skill: str) -> bool:
        on = self.favorites.toggle(skill)
        if self.prep is not None and self.prep.isVisible():
            try:
                self.prep.skills_tab.refresh()
            except Exception:
                pass
        return on

    # ---------- 从磁盘重新读取（技能页「刷新」/ 外部改了 yaml） ----------
    def reload_accounts(self):
        self.accounts = Accounts(ROOT, self.cfg)
        self.profile = self.accounts.profile()
        self.favorites = Favorites(ROOT)
        self._after_profile_change()

    # ---------- BOSS 页：选择一个 BOSS 查看 ----------
    def select_boss(self, name: str) -> bool:
        """BOSS 图鉴点击：内置 BOSS 直接切；新赛季/异象/精英 BOSS 没有破绽轴数据时用合成记录（仍能看机制动图）。"""
        idx = -1
        for i, b in enumerate(self.bosses):
            if b["name"] == name or name in (b.get("aliases") or []):
                idx = i
                break
        if idx >= 0:
            self.set_boss_index(idx)
            return True
        meta = {}
        try:
            from . import jingnai
            meta = (jingnai.load_meta().get("bosses") or {}).get(name) or {}
        except Exception:
            meta = {}
        if not meta and name not in (self.mechanics or {}):
            return False
        self.boss_idx = -1
        self._synth = {
            "name": name, "aliases": [name], "breaks": [], "recommend": [],
            "tips": list(meta.get("tips") or []), "partial": False, "synthetic": True,
        }
        self._hard_reset()
        self._rebuild_team()
        self._compute()
        self.render()
        self.refresh_prep()
        return True

    # ---------- 动态攻略 / 作者攻略包 ----------
    def guide_url(self) -> str:
        return str(self.state.get("guide_url") or (self.cfg.get("guides") or {}).get("url") or "")

    def set_guide_url(self, url: str):
        self._save_state(guide_url=(url or "").strip())

    def guide_status_text(self) -> str:
        m = self.routes_meta or {}
        parts = [f"内置 {m.get('base_routes', 0)} 套（{m.get('base_bosses', 0)} BOSS）"]
        ob = m.get("online_bosses") or []
        if ob:
            at = (m.get("online_cache_at") or "")[:10]
            parts.append(f"网络补充 {len(ob)} 个 BOSS" + (f"（{at} 抓取）" if at else ""))
        pack = m.get("pack") or {}
        if pack:
            parts.append("作者攻略包 " + str(pack.get("version") or "已同步")
                         + (f" · {pack['author']}" if pack.get("author") else ""))
        cb = m.get("custom_bosses") or []
        if cb:
            parts.append(f"本地自定义 {len(cb)} 个 BOSS")
        return "攻略源：" + " · ".join(parts)

    def reload_routes(self):
        self._base_routes = load_routes(ROOT / "data" / "routes.yaml")
        self._online = G.load_online_cache(ROOT)
        self.routes, self.routes_meta = G.merge_routes(ROOT, self._base_routes, self._online)
        self._rebuild_team()
        self._compute()
        self.render()
        if self.prep is not None and self.prep.isVisible():
            self.prep.refresh()

    def _startup_guides(self):
        try:
            targets = G.online_targets(ROOT, self._base_routes)
            cached = (self._online.get("bosses") or {})
            if targets and any(t not in cached for t in targets):
                self.start_online_refresh(force=False)
            elif targets and (self.cfg.get("guides") or {}).get("auto_check", True):
                # 有缓存但可能已过期（>7 天）：后台静默刷新
                self.start_online_refresh(force=False)
        except Exception as e:
            print("[guides] 启动检查失败:", e)
        try:
            url = self.guide_url()
            gcfg = self.cfg.get("guides") or {}
            if url and gcfg.get("auto_check", True):
                hours = float(gcfg.get("check_hours", 24) or 24)
                last = self.state.get("pack_checked_at") or 0
                if time.time() - float(last or 0) > hours * 3600:
                    self.start_pack_sync(url, silent=True)
        except Exception as e:
            print("[guides] 攻略包自动同步失败:", e)

    def start_online_refresh(self, force: bool = False, on_done=None, on_progress=None):
        """后台抓取 魔盒+B站 网络攻略（没有内置打法的 BOSS）。返回是否已启动。"""
        if self._guide_thread is not None and self._guide_thread.isRunning():
            return False
        targets = G.online_targets(ROOT, self._base_routes)
        if not targets:
            if on_done:
                on_done("所有 BOSS 都已有内置/攻略包打法，无需抓取")
            return False
        th = OnlineGuideThread(ROOT, targets, force=force, parent=self)
        self._guide_thread = th
        self._online_cb = (on_done, on_progress)
        th.progressed.connect(self._online_progress)
        th.done.connect(self._online_done)
        th.start()
        return True

    def _online_progress(self, msg: str):
        cb = getattr(self, "_online_cb", None)
        if cb and cb[1]:
            cb[1](msg)

    def _online_done(self, cache: dict, msg: str):
        self.apply_online_cache(cache)
        cb = getattr(self, "_online_cb", None)
        self._online_cb = None
        if cb and cb[0]:
            cb[0](msg or "网络攻略已更新")

    def start_pack_sync(self, url: str | None = None, on_done=None, silent: bool = False):
        """后台同步作者攻略包。返回是否已启动。"""
        url = (url if url is not None else self.guide_url()) or ""
        if not url.strip():
            err = "还没有设置攻略源地址（先点「设置攻略源」填作者发布的 guide_pack.json 链接）"
            if on_done:
                on_done(err)
            return False
        if self._pack_thread is not None and self._pack_thread.isRunning():
            return False
        th = PackSyncThread(url, ROOT, parent=self)
        self._pack_thread = th
        self._pack_cb = (on_done, silent)
        th.done.connect(self._pack_done)
        th.start()
        return True

    def _pack_done(self, pack: dict, err: str):
        cb = getattr(self, "_pack_cb", None)
        self._pack_cb = None
        silent = bool(cb and cb[1])
        if err:
            if not silent and cb and cb[0]:
                cb[0](err)
            else:
                print("[guides] 攻略包同步:", err)
            return
        self._save_state(pack_checked_at=time.time())
        self.reload_routes()
        m = (self.routes_meta or {}).get("pack") or {}
        msg = f"已同步作者攻略包 {m.get('version', '')}" + (f"（{m['author']}）" if m.get("author") else "")
        if cb and cb[0]:
            cb[0](msg)

    def apply_online_cache(self, cache: dict):
        self._online = cache or {"bosses": {}}
        self.routes, self.routes_meta = G.merge_routes(ROOT, self._base_routes, self._online)
        self._rebuild_team()
        self._compute()
        self.render()
        if self.prep is not None and self.prep.isVisible():
            self.prep.refresh()

    def sync_guide_pack(self, url: str | None = None, silent: bool = False, on_done=None):
        """同步作者攻略包（同步执行；silent=True 时静默失败）。返回错误文字（成功为空）。"""
        url = (url if url is not None else self.guide_url()) or ""
        if not url.strip():
            err = "还没有设置攻略源地址（点「设置攻略源」填作者发布的 guide_pack.json 链接）"
            if on_done:
                on_done(err)
            return err
        pack, err = G.download_pack(url, ROOT)
        if err:
            if on_done:
                on_done(err)
            return err
        self._save_state(pack_checked_at=time.time())
        self.reload_routes()
        m = (self.routes_meta or {}).get("pack") or {}
        msg = f"已同步作者攻略包 {m.get('version', '')}" + (f"（{m['author']}）" if m.get("author") else "")
        if on_done:
            on_done(msg)
        return ""

    def publish_guide_pack(self, note: str = "") -> tuple[str, str]:
        """作者：把当前内置 + 本地自定义打法导出成 dist/guide_pack.json。返回 (路径, 错误)。"""
        pack = G.build_pack(ROOT, author=self.profile.name, note=note)
        path, err = G.save_pack(ROOT, pack)
        if err:
            return "", err
        self.reload_routes()
        return path, ""

    def update_member_skills(self, row: int, text: str):
        if not (0 <= row < len(self.team_members)):
            return
        m = self.team_members[row]
        parsed = parse_skills_text(text, self.skills)
        m.skills = parsed
        m.source = "manual"
        # 携带里若有技能被删掉了，同步清理
        cm = m.carry_map()
        if cm:
            m.carry = {n: parsed.get(n, c) for n, c in cm.items() if n in parsed}
        self._rebuild_team()
        self._compute()
        self.render()

    def apply_team_lines(self, lines, source: str = "ocr", allow_new: bool = False,
                         mark_usage: bool = True) -> int:
        """把 OCR / 剪贴板解析出的队友信息合并进队伍（携带技能、重数、精耐、是否释放）。"""
        applied = 0
        dirty = False
        for ln in lines or []:
            name = (ln.get("name") or "").strip()
            if not name:
                continue
            m = None
            for mem in self.team_members:
                if mem.name and (mem.name == name or mem.name in name or name in mem.name):
                    m = mem
                    break
            if m is None:
                if not allow_new:
                    continue
                m = Member(name=name[:8], source=source)
                self.team_members.append(m)
            applied += 1
            if m.source != source:
                m.source = source
                dirty = True
            if ln.get("jing") is not None and ln["jing"] != m.jing:
                m.jing = ln["jing"]
                dirty = True
            if ln.get("nai") is not None and ln["nai"] != m.nai:
                m.nai = ln["nai"]
                dirty = True
            sk = ln.get("skills") or {}
            if sk:
                new_carry = {
                    n: int(c) for n, c in sk.items()
                    if int(c or 0) > 0 and n in self.skills
                }
                if new_carry and new_carry != m.carry_map():
                    m.carry = new_carry
                    dirty = True
                for n, c in new_carry.items():
                    if int(m.skills.get(n, 0) or 0) != c:
                        m.skills[n] = c
                        dirty = True
            if mark_usage and ln.get("usage") in ("used", "unused") and self.cur_idx is not None:
                key = f"{self.cur_idx}|{m.name}"
                if self.usage.get(key) != ln["usage"]:
                    self.usage[key] = ln["usage"]
                    dirty = True
        if dirty:
            self._rebuild_team()
            self._compute()
            self.render()
        return applied

    def capture_team(self):
        """同步截取一次枫影百战面板（备战窗口“识别屏幕队伍”按钮）。"""
        from .detector import capture_team_once

        det = self.cfg.get("detect", {}) or {}
        region = det.get("team_region")
        if not region:
            return [], "请先在 config.yaml 填 detect.team_region（用 python main.py --calibrate 框选枫影百战信息面板）"
        lines, err = capture_team_once(region, self.skills, [m.name for m in self.team_members])
        if err:
            return [], err
        if not lines:
            return [], "没识别出队伍信息：确认面板已打开、区域标定正确"
        if self.apply_team_lines(lines, source="ocr"):
            self._rebuild_team()
            self._compute()
            self.render()
        return lines, None

    # ---------- 状态计算 ----------
    def effective_break(self, b):
        cur, nxt, nxt_in, idx = self.timeline.state(b)
        if self.timeline.auto_capable(b) and (self.timeline.running or self.timeline.elapsed > 0):
            return cur, nxt, nxt_in, idx
        # 手动/OCR 模式
        if self.ocr_break and (time.time() - self.ocr_break_ts) < 6.0:
            ob = self.ocr_break
            idx2 = None
            for i, x in enumerate((b or {}).get("breaks", [])):
                if x["color"] == ob["color"] and int(x["level"]) == int(ob["level"]):
                    idx2 = i
                    break
            return dict(ob), nxt, nxt_in, (idx2 if idx2 is not None else idx)
        return cur, nxt, nxt_in, idx

    def _compute(self):
        b = self.boss()
        self.cur, self.nxt, self.nxt_in, self.cur_idx = self.effective_break(b)
        self.result = (
            recommend(self.cur, self.profile, self.skills, boss=b, cooldowns=self.cooldowns)
            if self.cur else None
        )

    def render(self):
        st = {
            "boss": self.boss(),
            "floor": self.floor_info,
            "brk": self.cur,
            "nxt": self.nxt,
            "nxt_in": self.nxt_in,
            "elapsed": self.timeline.elapsed_now(),
            "timeline_running": self.timeline.running,
            "result": self.result,
            "loadout": self.loadout(),
            "demo": self.demo,
            "cooldowns": self.cooldowns.active(),
            "team": self.team_state(),
            "usage": self.usage,
            "cur_idx": self.cur_idx,
        }
        self.overlay.render(st)

    def _tick(self):
        self._compute()
        sig = (self.cur_idx, self.cur.get("color") if self.cur else None,
               self.cur.get("level") if self.cur else None)
        if sig != self._last_sig:
            self._last_sig = sig
            if self.cur:
                self._on_break_start(self.cur_idx, self.cur)
            self._dirty = True
        if self.timeline.running or self.cooldowns.active() or self._dirty:
            self.render()
            self._dirty = False

    def _on_break_start(self, idx, cur):
        if self.demo:
            # 演示：按确定性规则模拟队友释放（约 80% 成功）
            if idx is not None:
                row = self.team_plan[idx] if idx < len(self.team_plan) else None
                for c in (row["cands"] if row else []):
                    seed = sum(ord(ch) for ch in f"{idx}:{c['member']}")
                    self.usage[f"{idx}|{c['member']}"] = "used" if seed % 10 < 8 else "unused"
        if (not self.sound_muted) and self.cfg.get("overlay", {}).get("beep", True):
            self.beep()

    # ---------- 演示 ----------
    def _start_demo(self):
        b = self.boss()
        if b and self.timeline.auto_capable(b):
            self.timeline.reset()
            self.timeline.start()
            self.demo_timer.stop()
        else:
            self.demo_timer.start(2600)

    def _demo_manual_tick(self):
        self._next_break()

    def _next_break(self):
        b = self.boss()
        if not b or not b["breaks"]:
            return
        self.timeline.reset()
        self.ocr_break = None
        n = len(b["breaks"])
        self.timeline.manual_idx = (self.timeline.manual_idx + 1) % n
        self._compute()
        self.render()

    # ---------- 热键 ----------
    HOTKEY_ACTIONS = [
        ("import_team", "剪贴板导入队伍", "f2"),
        ("open_prep", "打开备战窗口", "f3"),
        ("confirm_use", "确认释放首选技能（启动 CD）", "f4"),
        ("toggle_timer", "计时开始 / 暂停", "f5"),
        ("reset", "重置计时 / CD / 使用记录", "f6"),
        ("clickthrough", "鼠标穿透 开/关", "f7"),
        ("next_boss", "打开本周层数面板", "f8"),
        ("toggle", "显示 / 隐藏悬浮窗", "f9"),
        ("next_break", "手动推进下一个破绽", "f10"),
    ]

    def effective_hotkeys(self) -> dict:
        """当前生效的快捷键：默认值 ← config.yaml ← state.json 里设置面板保存的覆盖。"""
        cfg = self.cfg.get("hotkeys", {}) or {}
        out = {}
        for key, _label, default in self.HOTKEY_ACTIONS:
            cfg_key = "toggle_clickthrough" if key == "clickthrough" else (
                "toggle_overlay" if key == "toggle" else ("demo_break" if key == "next_break" else key))
            out[key] = str(cfg.get(cfg_key) or default).strip().lower()
        ov = self.state.get("hotkeys") or {}
        if isinstance(ov, dict):
            for key in out:
                if key in ov and str(ov[key] or "").strip():
                    out[key] = str(ov[key]).strip().lower()
        return out

    def _setup_hotkeys(self):
        """注册全部快捷键；返回错误信息（None=成功）。会先移除旧注册，避免重复/冲突。"""
        self._hotkey_handles = getattr(self, "_hotkey_handles", [])
        if os.environ.get("BAIZHAN_NO_HOTKEY") == "1":
            return "已通过环境变量 BAIZHAN_NO_HOTKEY=1 禁用全局热键"
        kb = getattr(self, "_keyboard", None)
        if kb is None:
            try:
                import keyboard as kb
                self._keyboard = kb
            except Exception as e:
                print("[hotkey] keyboard 不可用:", e)
                return f"keyboard 模块不可用：{e}"
        for h in self._hotkey_handles:
            try:
                kb.remove_hotkey(h)
            except Exception:
                pass
        self._hotkey_handles = []
        mapping = self.effective_hotkeys()
        used = {}
        errs = []
        for name, key in mapping.items():
            if not key or key in ("none", "-"):
                continue
            if key in used:
                errs.append(f"「{key}」同时绑定了 {used[key]} 和 {name}，只生效前一个")
                continue
            used[key] = name
            try:
                h = kb.add_hotkey(key, lambda n=name: self.bridge.sig.emit(n))
                self._hotkey_handles.append(h)
            except Exception as e:
                errs.append(f"{key}（{name}）注册失败：{e}")
        if errs:
            msg = "；".join(errs)
            print("[hotkey] " + msg)
            return msg
        return None

    def beep(self, freq: int = 880, ms: int = 120):
        """提示音（仅 Windows；失败静默）。"""
        try:
            import winsound
            winsound.Beep(int(freq), int(ms))
        except Exception:
            pass

    def set_theme(self, name: str, mode: str = None):
        """外观面板：切换皮肤（可同时指定配色模式）并写回 config.yaml。"""
        if name not in ui_style.THEMES:
            return
        if ui_style.THEMES[name].get("light"):
            # 显式选中浅色皮肤（素雪昼）时，配色模式同步为浅色
            ui_style.THEME_MODE = "light"
        else:
            # 显式选中深色皮肤时，配色模式回到深色（不再停留在浅色/跟随系统浅色）
            ui_style.THEME_MODE = mode or "dark"
        eff = name if ui_style.THEMES[name].get("light") else ui_style.resolve_theme(ui_style.THEME_MODE, name)
        ui_style.apply_theme(QApplication.instance(), eff)
        ui_style.save_ui_config(theme=name, theme_mode=ui_style.THEME_MODE,
                                last_dark_theme=ui_style.LAST_DARK_THEME)
        self._refresh_rich_text()

    def set_theme_mode(self, mode: str):
        """外观面板：深色 / 浅色 / 跟随系统。"""
        if mode not in ("dark", "light", "system"):
            return
        ui_style.THEME_MODE = mode
        eff = ui_style.resolve_theme(mode, ui_style.current_theme())
        ui_style.apply_theme(QApplication.instance(), eff)
        ui_style.save_ui_config(theme_mode=mode, theme=eff,
                                last_dark_theme=ui_style.LAST_DARK_THEME)
        self._refresh_rich_text()

    def set_custom_color(self, hex_color: str):
        """外观面板：按自选主色生成整套配色。"""
        key = ui_style.register_custom_color(hex_color)
        eff = ui_style.resolve_theme(ui_style.THEME_MODE, key)
        ui_style.apply_theme(QApplication.instance(), eff)
        ui_style.save_ui_config(theme=key, custom_color=ui_style.CUSTOM_COLOR,
                                theme_mode=ui_style.THEME_MODE,
                                last_dark_theme=ui_style.LAST_DARK_THEME)
        self._refresh_rich_text()

    def set_background(self, path: str = None, blur: int = None, dim: int = None):
        """外观面板：设置/清除背景图片，即时生效并保存。"""
        ui_style.apply_background(QApplication.instance(), path, blur, dim)
        ui_style.save_ui_config(background=ui_style.BG_IMAGE, bg_blur=ui_style.BG_BLUR,
                                bg_dim=ui_style.BG_DIM)

    # ---------- 检查更新 ----------
    def _refresh_rich_text(self):
        """主题切换后重绘富文本（阶段/机制/致谢/破绽轴内联颜色不经过 QSS 钩子）。"""
        try:
            p = getattr(self, "prep", None)
            if p is not None and p.isVisible():
                p.refresh()
        except Exception as e:
            print("[theme] refresh rich text:", e)

    def _cleanup(self):
        """退出时释放全局热键钩子，避免 keyboard 后台线程在解释器退出阶段崩溃。"""
        try:
            kb = getattr(self, "_keyboard", None)
            if kb is not None:
                kb.unhook_all()
        except Exception:
            pass
        try:
            g = getattr(getattr(self, "prep", None), "gallery_tab", None)
            if g is not None:
                g.shutdown()
                for t in list(getattr(g, "_threads", []) or []):
                    try:
                        t.join(0.2)
                    except Exception:
                        pass
        except Exception:
            pass

    def status(self, text: str):
        """向备战窗口状态栏输出提示（若未打开则只打印）。"""
        print("[status]", text)
        try:
            if self.prep is not None and hasattr(self.prep, "status"):
                self.prep.status(text)
        except Exception:
            pass

    def update_status(self) -> str:
        if self.update_error and not self.update_info:
            return "检查失败"
        if self.update_info and updater.is_newer(str(self.update_info.get("version") or "")):
            return f"发现新版本 {self.update_info.get('version')}"
        last = self.state.get("last_update_check") or 0
        if time.time() - float(last) < 86400:
            return "已是最新版本"
        return "启动自动检测"

    def check_update(self, interactive: bool = False):
        """检查 GitHub 最新版本；启动自动调用，设置面板也可手动点击。"""
        self._update_manual = bool(interactive)
        self._checker.check_async()

    def auto_check_update(self):
        """每次启动自动检测（每天最多弹一次；发现新版本弹窗确认）。"""
        if not self.auto_update:
            return
        last = float(self.state.get("last_update_check") or 0)
        if time.time() - last < 86400:
            return
        QTimer.singleShot(1500, lambda: self.check_update(interactive=False))

    def _on_update_checked(self, info: dict, err: str):
        self.update_info = dict(info or {})
        self.update_error = str(err or "")
        self._save_state(last_update_check=time.time())
        ver = str(self.update_info.get("version") or "")
        self.update_checked.emit(self.update_info, self.update_error, self._update_manual)
        if err:
            if self._update_manual:
                self.status(f"检查更新失败：{err[:60]}")
            return
        if not updater.is_newer(ver):
            if self._update_manual:
                self.status(f"当前 v{updater.APP_VERSION} 已是最新版本")
            return
        # 弹窗确认更新
        from PySide6.QtWidgets import QMessageBox
        notes = str(self.update_info.get("notes") or "").strip()[:400]
        msg = (f"发现新版本 v{ver}（当前 v{updater.APP_VERSION}）\n\n"
               + (notes + "\n\n" if notes else "")
               + "确认后立即从 GitHub 拉取更新并重启；角色与配置数据不会被覆盖。")
        box = QMessageBox(QMessageBox.Icon.Information, "发现新版本 · 百战助手", msg,
                          QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        box.button(QMessageBox.StandardButton.Ok).setText("确认更新")
        box.button(QMessageBox.StandardButton.Cancel).setText("稍后再说")
        if box.exec() == QMessageBox.StandardButton.Ok:
            self._do_update()
        else:
            self.status(f"已跳过 v{ver} 更新，下次打开会再提醒")

    def _do_update(self):
        """确认更新：后台拉取并在完成后重启。"""
        if self._updating:
            return
        self._updating = True
        from PySide6.QtWidgets import QMessageBox
        from . import updater as U
        import threading
        res = {}

        def work():
            ok, msg = U.apply_update(ROOT)
            res["ok"], res["msg"] = ok, msg

        def done():
            self._updating = False
            if res.get("ok"):
                QMessageBox.information(None, "更新完成", str(res.get("msg") or "已更新") + "\n\n将重启百战助手。")
                U.restart(ROOT)
                QApplication.instance().quit()
            else:
                QMessageBox.warning(None, "更新失败",
                                    str(res.get("msg") or "未知错误")
                                    + f"\n\n可前往 {U.REPO_URL}/releases 手动下载。")

        t = threading.Thread(target=work, daemon=True)
        t.start()

        def watch():
            if t.is_alive():
                QTimer.singleShot(100, watch)
            else:
                done()

        QTimer.singleShot(100, watch)

    def set_sound_muted(self, muted: bool):
        """设置面板：关闭/开启音效（默认关闭），写入 state.json。"""
        self.sound_muted = bool(muted)
        self._save_state(sound_muted=self.sound_muted)

    def set_hotkeys(self, mapping: dict) -> str | None:
        """设置面板保存：写入 state.json → 立即重新注册。返回错误信息或 None。"""
        clean = {k: str(v or "").strip().lower() for k, v in (mapping or {}).items()}
        self._save_state(hotkeys=clean)
        return self._setup_hotkeys()

    def on_hotkey(self, name: str):
        if name == "toggle":
            self.overlay.setVisible(not self.overlay.isVisible())
        elif name == "clickthrough":
            on = self.overlay.toggle_click_through()
            print("[overlay] 鼠标穿透:", "开" if on else "关")
        elif name == "open_prep":
            self.open_prep()
            return
        elif name == "import_team":
            self.open_prep()
            self.prep._on_clipboard()
            return
        elif name == "next_boss":
            self.open_picker()
            return
        elif name == "next_break":
            self._next_break()
        elif name == "confirm_use":
            self._confirm_use()
        elif name == "toggle_timer":
            if self.timeline.running:
                self.timeline.pause()
            else:
                self.timeline.start()
        elif name == "reset":
            self._hard_reset()
        self._compute()
        self.render()

    def _hard_reset(self):
        self.timeline.reset()
        self.cooldowns.clear()
        self.usage.clear()
        self.ocr_break = None
        self._last_sig = None
        if self.demo_timer.isActive():
            self.demo_timer.stop()

    def _confirm_use(self):
        """F4：确认释放当前首选技能 → 启动 CD，并记录自己本破绽已释放。"""
        if not self.result or not self.result.get("primary"):
            return
        top = self.result["primary"][0]
        s = self.skills.get(top["name"])
        if not s:
            return
        self.cooldowns.start(top["name"], s.cd)
        if self.cur_idx is not None:
            self.usage[f"{self.cur_idx}|{self.profile.name or '你'}"] = "used"

    # ---------- OCR 检测 ----------
    def start_detector(self, det: dict):
        from .detector import DetectWorker

        self.detector = DetectWorker(
            det["dbm_region"], int(det.get("interval_ms", 700)), self.bosses,
            team_region=det.get("team_region"), skills=self.skills,
            member_names=[m.name for m in self.team_members],
        )
        self.detector.detected.connect(self.on_detected)
        self.detector.start()

    def on_detected(self, d: dict):
        if d.get("error"):
            print("[detect]", d["error"])
            return

        changed = False

        if d.get("boss"):
            for i, b in enumerate(self.bosses):
                if b["name"] == d["boss"] and i != self.boss_idx:
                    self.boss_idx = i
                    self.ocr_break = None
                    self._rebuild_team()
                    changed = True
                    break

        brk = d.get("break")
        if brk:
            b = self.boss()
            for x in (b.get("breaks") if b else []) or []:
                if x["color"] == brk["color"] and int(x["level"]) == int(brk["level"]):
                    if x.get("zhenyuan"):
                        brk["zhenyuan"] = True
                    if x.get("name") and not brk.get("name"):
                        brk["name"] = x["name"]
                    break
            self.ocr_break = brk
            self.ocr_break_ts = time.time()
            changed = True

        team_lines = d.get("team")
        if team_lines:
            changed = self.apply_team_lines(team_lines, source="ocr") > 0 or changed

        if changed:
            self._compute()
            self.render()
            self.refresh_prep()


def main(argv=None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="剑三百战半自动小抄悬浮窗")
    p.add_argument("--demo", action="store_true", help="演示模式：自动播放当前BOSS的破绽轴并模拟队友释放")
    p.add_argument("--boss", default=None, help="启动时指定BOSS名称")
    p.add_argument("--calibrate", action="store_true", help="框选 DBM 区域并输出配置片段")
    p.add_argument("--calibrate-team", action="store_true", help="框选枫影「百战信息」面板区域并输出 team_region")
    p.add_argument("--prep", action="store_true", help="启动时打开备战窗口（开怪前检查 + 机制图解）")
    args = p.parse_args(argv)

    if args.calibrate or args.calibrate_team:
        from .calibrate import run_calibration

        return run_calibration("team" if args.calibrate_team else "dbm")

    app = QApplication(sys.argv)
    # 全局深色兜底样式：系统弹窗（QMessageBox / QInputDialog）不再白底浅字
    ui_style.set_qss(app, """
QMessageBox, QInputDialog { background:#121826; }
QMessageBox QLabel, QInputDialog QLabel { color:#e8edf5; font-size:13px; }
QInputDialog QComboBox, QInputDialog QLineEdit { background:#161d2b; color:#e8edf5;
    border:1px solid #263248; border-radius:6px; padding:4px 8px; }
QMessageBox QPushButton, QInputDialog QPushButton { background:#1f2735; border:1px solid #33405a;
    border-radius:6px; padding:5px 14px; color:#e6e9ef; min-width:72px; }
QMessageBox QPushButton:hover, QInputDialog QPushButton:hover { background:#2a3548; }
""")
    try:
        uicfg = ((yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {})
                 .get("ui") or {})
    except Exception:
        uicfg = {}
    theme = str(uicfg.get("theme") or "dark_blue")
    ui_style.THEME_MODE = str(uicfg.get("theme_mode") or "dark")
    ui_style.LAST_DARK_THEME = str(uicfg.get("last_dark_theme") or "dark_blue")
    ui_style.CUSTOM_COLOR = str(uicfg.get("custom_color") or "#6ea8ff")
    ui_style.BG_IMAGE = str(uicfg.get("background") or "")
    ui_style.BG_BLUR = int(uicfg.get("bg_blur") or 0)
    ui_style.BG_DIM = int(uicfg.get("bg_dim") if uicfg.get("bg_dim") is not None else 35)
    if theme == "custom":
        ui_style.register_custom_color(ui_style.CUSTOM_COLOR)
    ui_style.apply_theme(app, ui_style.resolve_theme(ui_style.THEME_MODE, theme))
    a = App(demo=args.demo, boss_name=args.boss)
    if args.prep:
        a.open_prep()
    a.auto_check_update()
    app._keep = a  # 防止对象被回收
    return app.exec()
