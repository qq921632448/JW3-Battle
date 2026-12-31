# -*- coding: utf-8 -*-
"""版本检查与自更新：读取 GitHub release / version.json，确认后拉取更新并重启。

仅访问公开的 GitHub 仓库；不上传任何个人信息。网络失败时静默降级，不阻塞启动。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Signal

APP_VERSION = "0.15.0"
REPO = "qq921632448/JW3-Battle"
REPO_URL = f"https://github.com/{REPO}"
VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/main/version.json"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
ZIP_URL = f"https://codeload.github.com/{REPO}/zip/refs/heads/main"

# 更新时绝不能覆盖的用户文件（相对项目根目录）
PROTECTED = {
    "data/accounts.yaml", "config.yaml", "state.json", "data/my_routes.yaml",
    "data/favorites.yaml", "data/ui/_bg_applied.png",
}
PROTECTED_PREFIX = ("data/ui/bg_",)


def _get(url: str, timeout: float = 6.0) -> bytes:
    req = Request(url, headers={"User-Agent": "JW3Battle-Updater/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_version(v: str) -> tuple:
    s = str(v or "").strip().lstrip("vV")
    out = []
    for part in s.split("."):
        try:
            out.append(int(part))
        except Exception:
            out.append(0)
    return tuple(out) or (0,)


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    return parse_version(remote) > parse_version(local)


def check_latest(timeout: float = 6.0) -> dict:
    """返回 {version, url, notes}；失败抛异常。优先 GitHub Release，退回 version.json。"""
    err = None
    try:
        data = json.loads(_get(RELEASE_API, timeout).decode("utf-8", "replace"))
        tag = str(data.get("tag_name") or "").strip()
        if tag:
            return {
                "version": tag,
                "url": str(data.get("html_url") or REPO_URL + "/releases"),
                "notes": str(data.get("body") or "").strip(),
            }
    except Exception as e:
        err = e
    try:
        data = json.loads(_get(VERSION_URL, timeout).decode("utf-8", "replace"))
        return {
            "version": str(data.get("version") or "").strip(),
            "url": REPO_URL + "/releases",
            "notes": str(data.get("notes") or "").strip(),
        }
    except Exception as e:
        raise err or e


class UpdateChecker(QObject):
    """后台检查更新，Signal 回主线程（兼容 Python 3.7 旧版 PySide6）。"""

    done = Signal(dict, str)

    def check_async(self, timeout: float = 6.0):
        def work():
            try:
                info = check_latest(timeout)
                self.done.emit(info, "")
            except Exception as e:
                self.done.emit({}, str(e))

        threading.Thread(target=work, daemon=True).start()


def _protected(rel: str) -> bool:
    r = rel.replace("\\", "/").lstrip("/")
    return r in PROTECTED or r.startswith(PROTECTED_PREFIX)


def apply_update(root: Path, log=None) -> tuple[bool, str]:
    """执行更新：git 仓库走 git pull；否则下载 main 压缩包覆盖（保护用户数据）。"""
    root = Path(root)

    def say(s):
        if log:
            log(s)

    # 方式一：Git 检出（含 F:\JW3Battle 推送后的仓库）
    if (root / ".git").exists():
        try:
            say("正在从 GitHub 拉取最新代码…")
            out = subprocess.check_output(
                ["git", "pull", "--ff-only", "origin", "main"],
                cwd=str(root), stderr=subprocess.STDOUT, timeout=90,
            ).decode("utf-8", "replace")
            return True, out.strip() or "已是最新版本"
        except Exception as e:
            return False, f"git pull 失败：{e}"

    # 方式二：下载源码包覆盖
    try:
        say("正在下载最新版本…")
        raw = _get(ZIP_URL, timeout=60)
        with tempfile.TemporaryDirectory() as td:
            zp = Path(td) / "src.zip"
            zp.write_bytes(raw)
            with zipfile.ZipFile(str(zp)) as zf:
                zf.extractall(td)
            subs = [p for p in Path(td).iterdir() if p.is_dir() and p.name.startswith("JW3-Battle-")]
            src = subs[0] if subs else None
            if src is None:
                return False, "压缩包结构异常"
            say("正在写入新文件（保留角色/配置数据）…")
            for f in src.rglob("*"):
                if not f.is_file():
                    continue
                rel = f.relative_to(src).as_posix()
                if _protected(rel):
                    continue
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(f), str(dst))
        return True, "已更新到最新版本"
    except Exception as e:
        return False, f"下载更新失败：{e}"


def restart(root: Path):
    """重启主程序（保留原启动参数）。"""
    root = Path(root)
    bat = root / "启动.bat"
    try:
        if bat.exists() and sys.platform == "win32":
            subprocess.Popen(["cmd", "/c", str(bat)], cwd=str(root),
                             creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        else:
            subprocess.Popen([sys.executable, str(root / "main.py"), "--prep"], cwd=str(root))
    except Exception as e:
        print("[updater] restart:", e)
