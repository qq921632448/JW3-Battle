# -*- coding: utf-8 -*-
"""统一 UI 样式、多套配色主题与素材加载（弹窗 / 滚动条 / 卡片 / 配图）。"""
from __future__ import annotations

import colorsys
import os
import re
from pathlib import Path

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "data" / "ui"
SCHOOL_DIR = ROOT / "data" / "school_icons"

BG = "#0d1118"
BG2 = "#121826"
CARD = "#161d2b"
CARD2 = "#1b2434"
BORDER = "#263248"
BORDER_HI = "#3b4f73"
TEXT = "#e8edf5"
MUTED = "#8b98ad"
ACCENT = "#6ea8ff"
ACCENT2 = "#4c7dff"
GOLD = "#ffd166"
GREEN = "#7ee787"
ORANGE = "#ff9f6b"
RED = "#ff7b72"
PURPLE = "#c08cff"

SCHOOLS = ["纯阳", "万花", "七秀", "少林", "天策", "藏剑", "五毒", "唐门", "明教", "丐帮",
           "苍云", "长歌", "霸刀", "蓬莱", "凌雪阁", "衍天宗", "北天药宗", "刀宗", "万灵山庄",
           "段氏", "无相楼", "其他"]

# 门派主色（用于名字/描边，和游戏门派图标配色一致）
SCHOOL_COLORS = {
    "纯阳": "#6ec6ff", "万花": "#c08cff", "七秀": "#ff8fb8", "少林": "#ffd166", "天策": "#ff7b72",
    "藏剑": "#ffe066", "五毒": "#b58cff", "唐门": "#5fa8ff", "明教": "#ff9f6b", "丐帮": "#8fd18f",
    "苍云": "#9fb3c8", "长歌": "#7fe3d4", "霸刀": "#a78bfa", "蓬莱": "#7fd1ff", "凌雪阁": "#ff8f8f",
    "衍天宗": "#b89cff", "北天药宗": "#7ee787", "刀宗": "#cfe1ff", "万灵山庄": "#ffd166",
    "段氏": "#f0f4ff", "无相楼": "#c08cff", "其他": "#9aa4b2",
}


def school_icon_path(name: str) -> str:
    p = SCHOOL_DIR / f"{(name or '').strip()}.png"
    return p.as_posix() if p.exists() else ""


def school_pixmap(name: str) -> QPixmap:
    p = SCHOOL_DIR / f"{(name or '').strip()}.png"
    if p.exists():
        pm = QPixmap(str(p))
        if not pm.isNull():
            return pm
    return QPixmap()

# 通用深色控件样式（拼在各自窗口 QSS 后面）
COMMON_QSS = """
QScrollBar:vertical { background:transparent; width:8px; margin:2px; }
QScrollBar::handle:vertical { background:#2c3a52; border-radius:4px; min-height:28px; }
QScrollBar::handle:vertical:hover { background:#3d5175; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:8px; margin:2px; }
QScrollBar::handle:horizontal { background:#2c3a52; border-radius:4px; min-width:28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
QToolTip { background:#1b2434; color:#e8edf5; border:1px solid #3b4f73; padding:4px 6px; font-size:12px; }
QComboBox { background:#161d2b; border:1px solid #263248; border-radius:8px; padding:5px 10px; color:#e8edf5; }
QComboBox:hover { border-color:#4c7dff; }
QComboBox QAbstractItemView { background:#161d2b; color:#e8edf5; border:1px solid #2b3a55;
                              selection-background-color:#24324a; outline:0; padding:4px; }
QLineEdit { background:#141a26; border:1px solid #263248; border-radius:8px; padding:5px 10px; color:#e8edf5; }
QLineEdit:focus { border-color:#4c7dff; }
QMenu { background:#161d2b; color:#e8edf5; border:1px solid #2b3a55; padding:4px; }
QMenu::item { padding:5px 18px; border-radius:4px; }
QMenu::item:selected { background:#24324a; }
"""


def cover_pixmap(name: str = "cover_a.jpg") -> QPixmap:
    p = UI_DIR / name
    if p.exists():
        pm = QPixmap(str(p))
        if not pm.isNull():
            return pm
    return QPixmap()


def cover_path(name: str = "cover_a.jpg") -> str:
    p = UI_DIR / name
    return p.as_posix() if p.exists() else ""


# ============================================================
# 多套界面配色风格（语义色映射，保留金/绿/红等语义不串色）
# ============================================================
THEMES = {
    "dark_blue": {
        "label": "暗夜蓝", "swatch": "#4c7dff", "identity": True, "light": False,
        "neutral_h": 0.60, "neutral_s": 0.00,
        "hues": {"blue": 0.60, "cyan": 0.53, "gold": 0.11, "green": 0.36,
                 "orange": 0.07, "red": 0.01, "purple": 0.74},
    },
    "jade": {
        "label": "墨玉青", "swatch": "#2fb89a", "light": False,
        "neutral_h": 0.47, "neutral_s": 0.18,
        "hues": {"blue": 0.47, "cyan": 0.49, "gold": 0.13, "green": 0.40,
                 "orange": 0.08, "red": 0.02, "purple": 0.71},
    },
    "sakura": {
        "label": "绯樱夜", "swatch": "#e86fa8", "light": False,
        "neutral_h": 0.92, "neutral_s": 0.14,
        "hues": {"blue": 0.90, "cyan": 0.84, "gold": 0.11, "green": 0.42,
                 "orange": 0.05, "red": 0.97, "purple": 0.78},
    },
    "amber": {
        "label": "鎏金棕", "swatch": "#d99a45", "light": False,
        "neutral_h": 0.09, "neutral_s": 0.17,
        "hues": {"blue": 0.10, "cyan": 0.50, "gold": 0.12, "green": 0.30,
                 "orange": 0.07, "red": 0.02, "purple": 0.76},
    },
    "snow": {
        "label": "素雪昼", "swatch": "#e8eef8", "light": True,
        "neutral_h": 0.58, "neutral_s": 0.10,
        "hues": {"blue": 0.58, "cyan": 0.52, "gold": 0.10, "green": 0.36,
                 "orange": 0.06, "red": 0.01, "purple": 0.72},
    },
    "crimson": {
        "label": "绯红夜", "swatch": "#e5484d", "light": False,
        "neutral_h": 0.99, "neutral_s": 0.14,
        "hues": {"blue": 0.96, "cyan": 0.50, "gold": 0.12, "green": 0.40,
                 "orange": 0.06, "red": 0.99, "purple": 0.80},
    },
    "violet": {
        "label": "紫霓夜", "swatch": "#9b6dff", "light": False,
        "neutral_h": 0.75, "neutral_s": 0.18,
        "hues": {"blue": 0.73, "cyan": 0.52, "gold": 0.11, "green": 0.38,
                 "orange": 0.07, "red": 0.99, "purple": 0.76},
    },
    "ocean": {
        "label": "深海蓝", "swatch": "#0ea5e9", "light": False,
        "neutral_h": 0.56, "neutral_s": 0.20,
        "hues": {"blue": 0.55, "cyan": 0.51, "gold": 0.11, "green": 0.40,
                 "orange": 0.07, "red": 0.01, "purple": 0.74},
    },
    "mint": {
        "label": "薄荷青", "swatch": "#34d399", "light": False,
        "neutral_h": 0.44, "neutral_s": 0.16,
        "hues": {"blue": 0.48, "cyan": 0.46, "gold": 0.12, "green": 0.42,
                 "orange": 0.07, "red": 0.01, "purple": 0.72},
    },
    "charcoal": {
        "label": "玄铁灰", "swatch": "#6b7280", "light": False,
        "neutral_h": 0.60, "neutral_s": 0.03,
        "hues": {"blue": 0.60, "cyan": 0.52, "gold": 0.11, "green": 0.36,
                 "orange": 0.07, "red": 0.01, "purple": 0.74},
    },
}

# 外观设置内存态（由 App 从 config.yaml 初始化）
THEME_MODE = "dark"       # dark / light / system
CUSTOM_COLOR = "#6ea8ff"
BG_IMAGE = ""
BG_BLUR = 0
BG_DIM = 35
_BG_CACHE = UI_DIR / "_bg_applied.png"

_THEME = "dark_blue"
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b")


def current_theme() -> str:
    return _THEME


def theme_list() -> list[tuple[str, str, str]]:
    return [(k, v["label"], v["swatch"]) for k, v in THEMES.items()]


def _hue_group(h: float) -> str:
    if 0.50 <= h < 0.70:
        return "blue"
    if 0.43 <= h < 0.50:
        return "cyan"
    if 0.09 <= h < 0.22:
        return "gold"
    if 0.22 <= h < 0.43:
        return "green"
    if 0.02 <= h < 0.09:
        return "orange"
    if 0.70 <= h < 0.93:
        return "purple"
    return "red"


def _remap(hex_color: str, th: dict) -> str:
    hx = hex_color[1:]
    r, g, b = int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    # 暗色背景在 HLS 下饱和度天然偏高，用绝对色度差判断中性色更准确
    if (max(r, g, b) - min(r, g, b)) < 0.13:
        # 中性色（背景/卡片/边框/文字）：按原亮度映射到主题亮度梯度
        if th["light"]:
            nl = max(0.05, min(0.98, 1.0 - l))
            ns = th["neutral_s"] * (1.0 - abs(nl - 0.5) * 1.2)
        else:
            nl = max(0.035, min(0.97, l * 0.96 + 0.012))
            ns = th["neutral_s"] * (0.55 + (1.0 - l) * 0.45)
        nh, nl, ns = th["neutral_h"], nl, max(0.0, min(0.55, ns))
    else:
        # 彩色：按语义色相分组映射，避免金色/绿色/红色串色
        nh = th["hues"][_hue_group(h)]
        ns = min(0.92, s * (0.95 if th["light"] else 1.0))
        if th["light"]:
            nl = max(0.26, min(0.62, l * 0.76))
        else:
            nl = max(0.24, min(0.92, l))
    rr, gg, bb = colorsys.hls_to_rgb(nh, nl, ns)
    return f"#{int(round(rr * 255)):02x}{int(round(gg * 255)):02x}{int(round(bb * 255)):02x}"


def css(qs: str) -> str:
    """按当前主题改写 QSS 颜色；默认主题原样返回。"""
    if not qs or _THEME == "dark_blue" or _THEME not in THEMES:
        return qs
    th = THEMES[_THEME]
    return _HEX_RE.sub(lambda m: _remap(m.group(0), th), qs)


_ORIG_SET_QSS = QWidget.setStyleSheet


def _themed_set_qss(self, sheet: str):
    self._ui_orig_qss = sheet
    return _ORIG_SET_QSS(self, css(sheet))


# 全局钩子：所有页面的静态 QSS 与动态内联样式都自动套用当前主题
# 诊断开关 BAIZHAN_NO_QSS_PATCH=1 可关闭钩子（用于排查旧版 PySide6 兼容问题）
if os.environ.get("BAIZHAN_NO_QSS_PATCH") != "1":
    QWidget.setStyleSheet = _themed_set_qss  # type: ignore[method-assign]


def apply_theme(qapp, name: str):
    """切换主题并即时刷新当前所有已存在的窗口/控件。"""
    global _THEME
    if name not in THEMES:
        name = "dark_blue"
    _THEME = name
    for w in qapp.allWidgets():
        try:
            orig = getattr(w, "_ui_orig_qss", None)
            if orig:
                _ORIG_SET_QSS(w, css(orig))
        except RuntimeError:
            continue
    try:
        orig_app = getattr(qapp, "_ui_orig_app_qss", None)
        if orig_app is None:
            orig_app = qapp.styleSheet() or ""
            qapp._ui_orig_app_qss = orig_app
        if orig_app:
            qapp.setStyleSheet(css(orig_app))
    except Exception:
        pass
    apply_background(qapp)


def system_is_light() -> bool:
    """读取 Windows 系统『应用模式』（浅色/深色）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "AppsUseLightTheme")[0])
    except Exception:
        return False


def resolve_theme(mode: str = None, base: str = None) -> str:
    """按配色模式解析实际皮肤：浅色模式用素雪昼；跟随系统按系统应用模式。"""
    global THEME_MODE
    if mode:
        THEME_MODE = mode
    m = THEME_MODE or "dark"
    base = base or (_THEME if _THEME in THEMES and not THEMES[_THEME].get("light") else "dark_blue")
    if m == "light":
        return "snow"
    if m == "system":
        return "snow" if system_is_light() else base
    return base


def register_custom_color(hex_color: str) -> str:
    """按用户自选主色生成整套语义配色皮肤。"""
    global CUSTOM_COLOR
    hx = (hex_color or "").strip().lstrip("#")
    if len(hx) != 6:
        return _THEME
    try:
        r, g, b = int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0
        h, _l, s = colorsys.rgb_to_hls(r, g, b)
    except Exception:
        return _THEME
    CUSTOM_COLOR = "#" + hx.lower()
    THEMES["custom"] = {
        "label": "自定义", "swatch": CUSTOM_COLOR, "light": False,
        "neutral_h": h, "neutral_s": 0.12,
        "hues": {"blue": h, "cyan": (h + 0.06) % 1, "gold": 0.11, "green": 0.36,
                 "orange": 0.07, "red": 0.01, "purple": (h + 0.18) % 1},
    }
    return "custom"


def apply_background(qapp, path: str = None, blur: int = None, dim: int = None):
    """把自定义背景图（模糊+压暗后）柔和叠加到主窗口与设置页，不影响文字可读性。"""
    global BG_IMAGE, BG_BLUR, BG_DIM
    if path is not None:
        BG_IMAGE = path
    if blur is not None:
        BG_BLUR = max(0, min(30, int(blur)))
    if dim is not None:
        BG_DIM = max(0, min(85, int(dim)))
    if qapp is None:
        return
    try:
        orig = getattr(qapp, "_ui_orig_app_qss", None)
        if orig is None:
            orig = qapp.styleSheet() or ""
            qapp._ui_orig_app_qss = orig
        base = css(orig)
        bg_rule = ""
        if BG_IMAGE and Path(BG_IMAGE).exists():
            from PySide6.QtCore import Qt, QSize
            from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
            pm = QPixmap(BG_IMAGE)
            if not pm.isNull():
                if BG_BLUR > 0:
                    from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsScene, QGraphicsPixmapItem
                    scene = QGraphicsScene()
                    item = QGraphicsPixmapItem(pm)
                    eff = QGraphicsBlurEffect()
                    eff.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
                    eff.setBlurRadius(BG_BLUR * 2)
                    item.setGraphicsEffect(eff)
                    scene.addItem(item)
                    img = QImage(pm.size(), QImage.Format.Format_ARGB32)
                    img.fill(QColor(0, 0, 0, 0))
                    p = QPainter(img)
                    scene.render(p)
                    p.end()
                    pm = QPixmap.fromImage(img)
                if BG_DIM > 0:
                    over = QImage(pm.size(), QImage.Format.Format_ARGB32)
                    over.fill(QColor(0, 0, 0, int(255 * BG_DIM / 100)))
                    p = QPainter(pm)
                    p.drawImage(0, 0, over)
                    p.end()
                UI_DIR.mkdir(parents=True, exist_ok=True)
                pm.save(str(_BG_CACHE), "PNG")
                url = _BG_CACHE.as_posix()
                bg_rule = (
                    f'\nQWidget#prepRoot, QTabWidget::pane, QWidget#galRoot, '
                    f'QWidget#cRoot, QDialog#appearancePanel {{'
                    f' background-image: url("{url}"); background-position: center;'
                    f' background-repeat: no-repeat; }}'
                )
        qapp.setStyleSheet(base + bg_rule)
    except Exception as e:
        print("[ui_style] background:", e)


def save_ui_config(**updates):
    """就地更新 config.yaml 的 ui 段（保留注释与其他配置）。"""
    import re
    p = ROOT / "config.yaml"
    try:
        txt = p.read_text(encoding="utf-8") if p.exists() else ""
        lines = txt.splitlines()
        start = -1
        for i, ln in enumerate(lines):
            if re.match(r"^ui\s*:\s*$", ln):
                start = i
                break
        if start < 0:
            lines += ["", "ui:"] + [f"  {k}: {v}" for k, v in updates.items()]
        else:
            end = len(lines)
            for i in range(start + 1, len(lines)):
                if lines[i] and not lines[i].startswith((" ", "#", "\t")):
                    end = i
                    break
            seg = lines[start + 1:end]
            for k, v in updates.items():
                val = "''" if v in ("", None) else str(v)
                pat = re.compile(r"^(\s*" + re.escape(k) + r"\s*:\s*).*$")
                for j, ln in enumerate(seg):
                    if pat.match(ln):
                        seg[j] = pat.sub(lambda m: m.group(1) + val, ln)
                        break
                else:
                    seg.append(f"  {k}: {val}")
            lines = lines[:start + 1] + seg + lines[end:]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception as e:
        print("[ui_style] save config:", e)
