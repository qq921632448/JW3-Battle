# -*- coding: utf-8 -*-
"""作者发布攻略包：把当前打法库（data/routes.yaml + data/my_routes.yaml 的本地修改）
打包成 dist/guide_pack.json，供其他使用者通过「设置攻略源 → 同步作者攻略」更新到作者修改的内容。

用法：
  python tools/publish_guides.py                        # 用当前账号名当作者，生成 dist/guide_pack.json
  python tools/publish_guides.py --note "补充哈桑/牡丹打法"
  python tools/publish_guides.py --set-url "https://raw.githubusercontent.com/xxx/xxx/main/guide_pack.json"
        （同时把该地址写入 state.json 的 guide_url，本机也直接用它作为攻略源）

发布步骤：
  1) 运行本脚本生成 dist/guide_pack.json
  2) 把 guide_pack.json 上传到任意能直链访问的地方（GitHub/Gitee raw、对象存储、静态托管、局域网共享路径…）
  3) 把直链发给其他使用者：他们在界面点「设置攻略源」填链接 → 「同步作者攻略」
     （或在 config.yaml 的 guides.url 填好，启动自动检查）
  4) 以后你只要重新生成 + 覆盖上传，别人点一下同步就能拿到你最新的打法
注意：界面里「生成攻略包」按钮等价于本脚本；本地 data/my_routes.yaml 永远优先于攻略包，不会被覆盖。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from baizhan_helper import guides as G  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成百战攻略包 guide_pack.json")
    ap.add_argument("--author", default="", help="作者名（默认读 data/accounts.yaml 当前账号）")
    ap.add_argument("--note", default="", help="版本说明")
    ap.add_argument("--out", default="", help="输出路径（默认 dist/guide_pack.json）")
    ap.add_argument("--set-url", default="", help="把发布后的直链写入 state.json 的 guide_url")
    ap.add_argument("--show", action="store_true", help="只显示当前攻略源状态")
    args = ap.parse_args(argv)

    author = args.author
    if not author:
        try:
            from baizhan_helper.accounts import Accounts
            from baizhan_helper.profile import load_config
            cfg = load_config(os.path.join(ROOT, "config.yaml"))
            author = Accounts(ROOT, cfg).active
        except Exception:
            author = ""

    if args.show:
        from baizhan_helper.profile import load_config
        from baizhan_helper.routes import load_routes
        base = load_routes(os.path.join(ROOT, "data", "routes.yaml"))
        merged, meta = G.merge_routes(ROOT, base)
        print("内置:", meta["base_bosses"], "BOSS /", meta["base_routes"], "套")
        print("网络补充:", len(meta["online_bosses"]), "个 BOSS", meta["online_bosses"])
        print("攻略包:", meta.get("pack") or "（尚未同步）")
        print("本地自定义:", meta.get("custom_bosses") or "（无）")
        print("合计:", meta["total_bosses"], "BOSS /", meta["total_routes"], "套")
        return 0

    pack = G.build_pack(ROOT, author=author, note=args.note)
    out, err = G.save_pack(ROOT, pack)
    if err:
        print("生成失败:", err)
        return 1
    if args.out:
        import shutil
        shutil.copyfile(out, args.out)
        out = args.out
    print(f"已生成攻略包：{out}")
    print(f"  版本 {pack['version']} · 作者 {pack['author'] or '（未填）'} · "
          f"{pack['counts']['bosses']} 个 BOSS / {pack['counts']['routes']} 套打法"
          + (f" · 说明：{pack['note']}" if pack.get("note") else ""))
    print("  已同步写入 data/guide_pack.json（本机立即生效）")

    if args.set_url:
        state_path = os.path.join(ROOT, "state.json")
        try:
            state = {}
            if os.path.exists(state_path):
                with open(state_path, "r", encoding="utf-8") as f:
                    state = json.load(f) or {}
            state["guide_url"] = args.set_url.strip()
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=1)
            print("已把攻略源地址写入 state.json：", args.set_url.strip())
        except Exception as e:
            print("写入 state.json 失败:", e)

    print()
    print("下一步：把 guide_pack.json 上传到任意直链（GitHub/Gitee raw、对象存储、静态托管等），")
    print("其他人界面点「设置攻略源」填链接 → 「同步作者攻略」即可更新到你改的打法。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
