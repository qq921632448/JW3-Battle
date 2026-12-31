# -*- coding: utf-8 -*-
"""生成 使用说明.png（纯 Qt 离屏绘制，两遍布局：先量高度再绘制）。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter, QPen,
)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "使用说明.png")

W = 1240
M = 56

BG = QColor("#F5F7FB")
CARD = QColor("#FFFFFF")
LINE = QColor("#E2E7F1")
TITLE = QColor("#16213A")
BODY = QColor("#3D4759")
MUTED = QColor("#6B7688")
BLUE = QColor("#2563EB")
BLUE_SOFT = QColor("#DCE8FF")
GREEN = QColor("#15803D")
GREEN_SOFT = QColor("#D8F3E2")
ORANGE = QColor("#C2410C")
ORANGE_SOFT = QColor("#FFE2CF")
KEY_BG = QColor("#EEF2F8")
KEY_LINE = QColor("#CFD8E6")
ZEBRA = QColor("#F7F9FC")
CHIP_BG = QColor("#F1F5FB")

app = QGuiApplication(sys.argv)

FAMILY = "Noto Sans SC"
F_TITLE = QFont(FAMILY, 32, QFont.Weight.Bold)
F_SUB = QFont(FAMILY, 14)
F_H = QFont(FAMILY, 18, QFont.Weight.Bold)
F_BODY = QFont(FAMILY, 14)
F_BODY_B = QFont(FAMILY, 14, QFont.Weight.Bold)
F_SMALL = QFont(FAMILY, 12)
F_KEY = QFont(FAMILY, 13, QFont.Weight.Bold)
F_NUM = QFont(FAMILY, 14, QFont.Weight.Bold)


class Dummy:
    """干跑用：所有调用为空操作。"""

    def __getattr__(self, name):
        return lambda *a, **k: None


import re

WORD_CH = re.compile(r"[A-Za-z0-9_.\-]")


def wrap_lines(text, fm, width):
    """按宽度折行：优先在空格/标点/中文边界断，不把英文单词拦腰截断。"""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if fm.horizontalAdvance(cur + ch) <= width or not cur:
                cur += ch
                continue
            cut = len(cur)
            if WORD_CH.match(ch) and cur and WORD_CH.match(cur[-1]):
                m = re.search(r"[A-Za-z0-9_.\-]+$", cur)
                if m and m.start() > 0:
                    cut = m.start()
            lines.append(cur[:cut])
            cur = cur[cut:] + ch
        lines.append(cur)
    return lines


def draw_wrapped(p, text, x, y0, width, font, color, line_gap=6):
    p.setFont(font)
    p.setPen(color)
    fm = QFontMetrics(font)
    lines = wrap_lines(text, fm, width)
    lh = fm.height() + line_gap
    for i, ln in enumerate(lines):
        p.drawText(x, int(y0 + fm.ascent() + i * lh), ln)
    return y0 + len(lines) * lh


def card_head(p, name, title, accent, badge, y):
    p.setFont(F_H)
    p.setPen(TITLE)
    p.drawText(M + 28, int(y + 40), title)
    if badge:
        tw = QFontMetrics(F_H).horizontalAdvance(title)
        bw = QFontMetrics(F_SMALL).horizontalAdvance(badge) + 24
        bx = M + 28 + tw + 16
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent.lighter(190))
        p.drawRoundedRect(QRectF(bx, y + 18, bw, 26), 13, 13)
        p.setFont(F_SMALL)
        p.setPen(accent)
        p.drawText(int(bx + 12), int(y + 36), badge)
    return y + 62


# ───────── 各区块内容（返回内容底部 y） ─────────
STEPS = [
    ("1", "安装依赖.bat", "第一次必做。自动装 PySide6 / OCR / 截图 / 热键等依赖，等它跑完再关窗口。", BLUE, BLUE_SOFT),
    ("2", "演示.bat", "不开游戏也能看效果：备战窗口 + 自动播放破绽轴 + 模拟队友释放。", BLUE, BLUE_SOFT),
    ("3", "标定枫影面板.bat", "想让工具自动读队友技能时做一次：框选枫影「百战信息」面板，把输出的 team_region 填进 config.yaml，detect.enabled 改成 true。", BLUE, BLUE_SOFT),
    ("4", "启动.bat", "日常用这个。打开置顶悬浮窗 + 备战窗口，进游戏前双击。", GREEN, GREEN_SOFT),
]


def sec_steps(p, y):
    cy = card_head(p, "steps", "第一次用，按这个顺序", BLUE, "4 步", y)
    for num, name, desc, col, soft in STEPS:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(soft)
        p.drawEllipse(QRectF(M + 28, cy + 2, 30, 30))
        p.setFont(F_NUM)
        p.setPen(col)
        p.drawText(QRectF(M + 28, cy + 2, 30, 30), Qt.AlignmentFlag.AlignCenter, num)

        nw = QFontMetrics(F_BODY_B).horizontalAdvance(name) + 26
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CHIP_BG)
        p.drawRoundedRect(QRectF(M + 74, cy, nw, 34), 9, 9)
        p.setFont(F_BODY_B)
        p.setPen(TITLE)
        p.drawText(int(M + 87), int(cy + 23), name)

        tx = M + 74 + nw + 16
        end_y = draw_wrapped(p, desc, tx, cy + 5, W - M - 28 - tx, F_BODY, BODY, line_gap=6)
        cy = max(end_y, cy + 40) + 14
    return cy - 6


ROWS = [
    ("启动.bat", "正式使用。打开悬浮窗 + 备战窗口，进游戏前双击"),
    ("演示.bat", "先看效果 / 测环境，不用开游戏，自动跑一遍破绽轴"),
    ("标定枫影面板.bat", "标定一次即可。框选枫影百战信息面板，让 OCR 能读队友"),
    ("安装依赖.bat", "第一次用，或报错 No module named xxx 时双击"),
    ("生成攻略包.bat", "作者用：把改好的打法导出 dist/guide_pack.json，分享给其他人同步"),
]



NEW_ITEMS = [
    ("内嵌面板 + 加载进度（不再弹小窗口）", "切换 BOSS / 本周层数改为在主窗口内嵌面板（半透明遮罩 + 圆角卡片）完成，选中后显示配图加载界面（旋转指示 + 底部进度条 + 百分比），不再弹一堆独立小窗口；F8 热键也走内嵌面板。", GREEN, GREEN_SOFT),
    ("门派：游戏门派图标网格选择（零弹窗）", "角色页点「选择门派」在页面内展开 21 个门派图标点选；点完在窗口底部显示进度条（100% 才完成切换）并自动收起；角色切换 / 新建角色 / 自定义目标 也都不再弹小窗口。", ORANGE, ORANGE_SOFT),
    ("备战页拆成 3 个子 TAB", "① 开怪检查（破绽/推荐携带/队伍成员表全宽显示）② 打法说明（文本描述整块大文档）③ 机制与展示（阶段 + 技能卡片 + 动图 + 机制文字 + 破绽轴）。", BLUE, BLUE_SOFT),
    ("BOSS 阶段：哪些技能 + 转阶段条件", "新增 data/phases.yaml（tools/build_phases.py 生成）：36 个 BOSS 中 23 个有明确阶段划分，展示「第一阶段技能 → 气血低于 N% → 第二阶段新增技能 …」，点阶段里的技能名可定位到对应机制卡片。", BLUE, BLUE_SOFT),
    ("攻略来源 · 感谢贡献者", "「② 打法说明」底部单独一块致谢：列出当前 BOSS 攻略来源链接，并感谢魔盒作者（鸽村村长、yunmoer、碧苍玄、柳星纯、少侠3D9163）、开源工具作者 cyan77 与 B站 UP 主（含 ID/链接）。", GREEN, GREEN_SOFT),
    ("设置：关闭音效（默认关闭）", "「⚙ 设置」新增音效开关「关闭音效（默认关闭）」+ 试听按钮；新破绽提示音默认不响，需要时在设置里打开并记住（state.json → sound_muted）。", ORANGE, ORANGE_SOFT),
]


def sec_new(p, y):
    cy = card_head(p, "new", "v0.12 新功能：内嵌面板 / 门派图标 / 子TAB / 阶段 / 致谢 / 音效", GREEN, "重点", y)
    for title, desc, col, soft in NEW_ITEMS:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(soft)
        p.drawEllipse(QRectF(M + 30, cy + 9, 8, 8))
        tw = QFontMetrics(F_BODY_B).horizontalAdvance(title) + 16
        p.setFont(F_BODY_B)
        p.setPen(TITLE)
        p.drawText(int(M + 46), int(cy + 20), title)
        tx = M + 46 + tw + 6
        cy2 = draw_wrapped(p, desc, tx, cy + 4, W - 28 - tx, F_BODY, BODY, line_gap=6)
        cy = max(cy2, cy + 28) + 12
    return cy - 4


def sec_table(p, y):
    cy = card_head(p, "table", "4 个文件分别干什么", BLUE, "对照表", y)
    p.setFont(F_SMALL)
    p.setPen(MUTED)
    p.drawText(M + 30, int(cy + 12), "文件")
    p.drawText(M + 330, int(cy + 12), "什么时候用")
    cy += 24
    for i, (name, desc) in enumerate(ROWS):
        rh = 48
        if i % 2 == 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ZEBRA)
            p.drawRoundedRect(QRectF(M + 20, cy, W - 2 * M - 40, rh), 8, 8)
        p.setFont(F_BODY_B)
        p.setPen(BLUE)
        p.drawText(M + 30, int(cy + 30), name)
        p.setFont(F_BODY)
        p.setPen(BODY)
        p.drawText(M + 330, int(cy + 30), desc)
        cy += rh
    return cy


KEYS = [
    ("F2", "从剪贴板导入队伍"), ("F3", "打开 / 置前 备战窗口"),
    ("F4", "确认释放首选技能（起 CD、记已用）"), ("F5", "计时 开始 / 暂停"),
    ("F6", "重置计时 / CD / 使用记录"), ("F7", "鼠标穿透 开 / 关"),
    ("F8", "弹出层数 / BOSS 地图"), ("F9", "显示 / 隐藏 悬浮窗"),
    ("F10", "手动推进下一个破绽"),
]


def sec_keys(p, y):
    cy = card_head(p, "keys", "游戏里按这些热键", BLUE, "可在 config.yaml 改", y)
    col_w = (W - 2 * M - 56 - 24) // 2
    for i, (k, d) in enumerate(KEYS):
        cx = M + 28 + (i % 2) * (col_w + 24)
        ry = cy + (i // 2) * 44
        kw = 56
        p.setPen(QPen(KEY_LINE, 1))
        p.setBrush(KEY_BG)
        p.drawRoundedRect(QRectF(cx, ry, kw, 30), 8, 8)
        p.setFont(F_KEY)
        p.setPen(TITLE)
        p.drawText(QRectF(cx, ry, kw, 30), Qt.AlignmentFlag.AlignCenter, k)
        p.setFont(F_BODY)
        p.setPen(BODY)
        p.drawText(cx + kw + 14, int(ry + 21), d)
    return cy + ((len(KEYS) + 1) // 2) * 44 - 12


FAQS = [
    ("双击一闪而过 / 提示「不是内部或外部命令」",
     "4 个 .bat 已改成 GBK 编码 + CRLF 换行，重新下载覆盖即可；还不行就在 baizhan-helper 文件夹地址栏输入 cmd 回车，再执行 python main.py --prep 看具体报错。"),
    ("提示 No module named 'PySide6' 之类",
     "双击 安装依赖.bat，等它装完再启动。"),
    ("提示找不到 Python",
     "装 Python 3.10+，安装时勾选 Add python.exe to PATH。"),
    ("队友技能识别不到 / 识别错",
     "先双击 标定枫影面板.bat 框选面板，把 team_region 填进 config.yaml 并把 detect.enabled 改成 true；也可以按 F2 从剪贴板导入，或在备战窗口双击成员「拥有技能」手动填。"),
    ("悬浮窗挡住游戏 / 想调透明 / 拖不动",
     "左键拖动移动；右键菜单调透明度、总是置顶、锁住位置、鼠标穿透；Ctrl+滚轮微调透明度；双击快速切半透明；F7 鼠标穿透，F9 隐藏。"),
    ("切到新 BOSS（如 130 层武逸青）没有打法",
     "点备战窗口右上「更新网络攻略」：自动从魔盒 + B站抓该 BOSS 的攻略（带魔盒正文摘录和视频链接）；想永久补齐就把打法写进 data/my_routes.yaml，或让作者把攻略包发给你同步。"),
    ("想换号 / 多个角色怎么记技能重数",
     "打开「技能列表」TAB → 顶栏「账号」下拉切换，或点「＋ 新建账号」（可复制当前账号再改）；每个账号的数据存在 data/accounts.yaml，在右侧详情里改重数、点「☆ 设为携带」会自动保存。"),
    ("我改了打法，怎么让其他人也更新到",
     "点「生成攻略包」或双击 生成攻略包.bat，得到 dist/guide_pack.json；把它上传到任意直链（GitHub/Gitee raw、对象存储、静态托管），其他人点「设置攻略源」填链接 →「同步作者攻略」即可。他们本地 data/my_routes.yaml 的修改不会被覆盖。"),
    ("切换门派/角色时底部进度条是什么", "不弹窗：点门派图标或切换角色后，窗口底部出现「正在切换门派：纯阳 29%」细进度条，走到 100% 才写入并刷新，随后自动消失。"),
    ("怎么关掉提示音 / 怎么设置角色门派", "提示音默认关闭：设置 → 音效 → 勾选「关闭音效」即可（想听就取消勾选，可点试听）。门派：角色 TAB 点「选择门派」展开全部门派图标，点图标即选，不再弹输入框。"),
    ("BOSS 的阶段在哪里看", "备战页「③ 机制与展示」顶部「BOSS 阶段」：列出每个阶段的技能、进入下一阶段的条件（如气血低于 50%），点技能名可直接定位到该机制的动图。"),
    ("快捷键不生效 / 和其他软件冲突",
     "点备战页右上「⚙ 设置」→ 在快捷键列表点对应按键框，直接按新按键（Esc 取消，Delete 清除=禁用）；重复按键会标红提示，点「保存并应用」立即生效；悬浮窗透明度也在同一个面板里拖。"),
    ("按角色看技能和建议在哪里",
     "「角色 · 技能/精耐建议」TAB：顶部切换角色，下面依次是精神/耐力/通本、技能收集进度、高重数量、已学技能和精耐提升建议（选 110/120/130 层目标看两套达标方案）。"),
    ("技能太多找不到常用技能 / 怎么看自己精耐",
     "技能页筛选行「范围」选「★ 常用」只看收藏（默认预置黑煞、飞刀、天诛、引燃等 25 个主流技能）；在详情下方点「☆ 收藏 / ★ 已收藏」自行增减；顶部统计条直接显示估算精神/耐力、目标差距和通本需求。"),
    ("游戏开着，怎么把当前技能重数导进来",
     "游戏里打开百战技能面板 → Win+Shift+S 截图 → 回到技能页点「📷 识别技能截图」→ 选「是」读剪贴板 → 核对识别结果 → 点「应用」。也可以在窗口外改 data/accounts.yaml 后点「↻ 刷新」。"),
    ("BOSS 图鉴在哪里 / 异象、精英 BOSS 怎么找",
     "备战窗口第三个 TAB「BOSS 图鉴 · 普通 / 异象 / 精英」按三类分组，点任意 BOSS 卡片即切到它的机制动图、破绽与打法。"),
    ("游戏更新了 / 层数怎么变了",
     "每周一 7 点开服后地图会重排，启动时会自动重新拉取；也可以在弹窗右上角点「刷新本周地图」。"),
]


def sec_faq(p, y):
    cy = card_head(p, "faq", "常见问题", ORANGE, "先看这里", y)
    for q, a in FAQS:
        p.setFont(F_BODY_B)
        p.setPen(ORANGE)
        p.drawText(M + 28, int(cy + 18), "Q  " + q)
        cy += 30
        cy = draw_wrapped(p, a, M + 56, cy - 2, W - 2 * M - 84, F_BODY, BODY, line_gap=5)
        cy += 14
    return cy - 2


def sec_more(p, y):
    cy = card_head(p, "more", "还想了解细节", BLUE, "同目录文件", y)
    p.setFont(F_BODY)
    p.setPen(BODY)
    p.drawText(M + 28, int(cy + 6), "· README.md        完整说明：多账号、动态攻略、攻略包发布/同步、多打法门槛、边界说明")
    p.drawText(M + 28, int(cy + 40), "· data/accounts.yaml  多账号技能重数与携带（界面自动保存，也可手改）")
    p.drawText(M + 28, int(cy + 74), "· data/my_routes.yaml 本地自定义打法（优先级最高）；config.yaml 可改热键 / 阶层建议重数 / guides.url")
    return cy + 82


# 第一遍：量高度
probe = QImage(10, 10, QImage.Format.Format_ARGB32)
pp = QPainter(probe)
dummy = Dummy()
cy = 54 + 104
heights = {}
for name, fn, gap in [("steps", sec_steps, 24), ("new", sec_new, 22), ("table", sec_table, 18), ("keys", sec_keys, 20), ("faq", sec_faq, 22), ("more", sec_more, 16)]:
    y1 = fn(dummy, cy)
    heights[name] = y1 - cy
    cy = y1 + gap
total_h = cy + 62
pp.end()

img = QImage(W, total_h, QImage.Format.Format_ARGB32)
img.fill(BG)
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

y = 54
p.setFont(F_TITLE)
p.setPen(TITLE)
p.drawText(M, y + 38, "百战助手 · 使用方法")
p.setFont(F_SUB)
p.setPen(MUTED)
p.drawText(M, y + 70, "剑网3 百战异闻录 · 自用信息提示助手   |   只读屏 · 只显示 · 不发送按键")
bw = QFontMetrics(F_SMALL).horizontalAdvance("双击 .bat 即可，不用敲命令") + 34
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(GREEN_SOFT)
p.drawRoundedRect(QRectF(W - M - bw, y + 12, bw, 32), 16, 16)
p.setFont(F_SMALL)
p.setPen(GREEN)
p.drawText(QRectF(W - M - bw, y + 12, bw, 32), Qt.AlignmentFlag.AlignCenter, "双击 .bat 即可，不用敲命令")
y += 104

seq = [("steps", sec_steps, 24), ("new", sec_new, 22), ("table", sec_table, 18), ("keys", sec_keys, 20), ("faq", sec_faq, 22), ("more", sec_more, 16)]
cy = y
for name, fn, gap in seq:
    h = heights[name]
    p.setPen(QPen(LINE, 1))
    p.setBrush(CARD)
    p.drawRoundedRect(QRectF(M, cy, W - 2 * M, h + 20), 18, 18)
    fn(p, cy)
    cy += h + gap

p.setFont(F_SMALL)
p.setPen(MUTED)
p.drawText(M, int(cy + 24), "本工具只读屏、只显示，不模拟按键、不注入游戏；枫影面板只读识别，不修改游戏或插件数据。")
p.end()

final = img.copy(0, 0, W, int(cy + 58))
final.save(OUT, "PNG")
print("saved", OUT, final.width(), final.height())
