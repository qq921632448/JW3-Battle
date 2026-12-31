# -*- coding: utf-8 -*-
"""全量 BOSS 机制自测：数据、场景构建、Qt 动图绘制、四方向圈与身后站位。"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from baizhan_helper import mechanics
from baizhan_helper.app import App
from baizhan_helper.diagram import MechanicCanvas

app = QApplication(sys.argv)
a = App()
total_mechs = 0
stance_cnt = 0
bad = []

for boss, items in sorted((a.mechanics or {}).items()):
    for mc in items:
        total_mechs += 1
        if mc.get("stance"):
            stance_cnt += 1
        for t in (0.3, 1.4, 2.8, 4.2):
            try:
                sc = mechanics.build_scene(mc, t, ["你", "队友A", "队友B"])
                assert isinstance(sc, dict), "scene not dict"
                if mc.get("stance"):
                    assert any(sh.get("kind") == "behind" for sh in sc["shapes"])
            except Exception as e:
                bad.append((boss, mc.get("name"), t, repr(e)))

# Qt 绘制抽样（每个 BOSS 首条机制 + 所有特殊类型）
canvas = MechanicCanvas()
canvas.resize(420, 232)
special = {"cart", "leap", "chase", "wolf", "solo_jump", "quad_circle"}
drawn = 0
for boss, items in sorted((a.mechanics or {}).items()):
    for mc in items:
        if mc.get("type") in special or mc.get("stance"):
            canvas.set_mechanic(mc)
            for t in (0.4, 1.6, 3.1, 4.5):
                canvas.t = t
                canvas.update()
                app.processEvents()
                drawn += 1

# 公孙二娘四方向圈核验
gs = next(m for m in a.mechanics["公孙二娘"] if m["name"] == "千影霓裳诀")
assert gs["type"] == "quad_circle"
sc = mechanics.build_scene(gs, 2.0)
circles = [sh for sh in sc["shapes"] if sh["kind"] == "circle"]
print("千影霓裳诀 圈数:", len(circles), "方向中心:", [tuple(round(v, 1) for v in sh["center"]) for sh in circles])
assert len(circles) == 4
assert len({(round(sh["center"][0]), round(sh["center"][1])) for sh in circles}) == 4

print("BOSS 数:", len(a.mechanics), "机制总数:", total_mechs, "身后站位条目:", stance_cnt, "抽样绘制帧:", drawn)
if bad:
    print("失败条目:", bad[:10])
    sys.exit(1)
print("PASS: 全部机制场景构建与特殊动图绘制正常")
app.quit()
