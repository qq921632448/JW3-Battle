"""动态攻略：魔盒 + B站实时抓取；作者攻略包发布 / 同步；本地自定义覆盖。

数据流（后应用的优先级更高）：
  1. data/routes.yaml      内置整理好的打法（随程序发布）
  2. 网络自动攻略          魔盒搜索 + B站搜索 实时抓取，只为「还没有打法」的 BOSS 生成链接型打法
                           （缓存 data/auto_guides.json，默认 7 天后自动更新）
  3. data/guide_pack.json  作者发布的攻略包（作者改好内容 → 生成 guide_pack.json → 上传到任意直链
                           → 其他使用者在 config.yaml 的 guides.url 填这个地址，点「同步作者攻略」即可更新）
  4. data/my_routes.yaml   本地自定义（自己改的打法，永远优先，不会被同步覆盖）

所有网络请求都是只读的公开接口，不发送任何游戏内操作。
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import yaml

from .routes import normalize_routes

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 baizhan-helper/0.7")

JX3BOX_SEARCH = "https://cms.jx3box.com/api/cms/posts"
BILI_SEARCH = "https://api.bilibili.com/x/web-interface/search/all/v2"
JX3BOX_POST_URL = "https://www.jx3box.com/{type}/{id}"
JX3BOX_TYPE = {"fb": "fb", "notice": "notice", "tool": "tool", "article": "article",
               "wiki": "wiki", "achievement": "cj", "pvp": "pvp", "bps": "bps"}

_TAG_RE = re.compile(r"<[^>]+>")
_POOL = {"at": 0.0, "posts": []}


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------

def _data_dir(root) -> Path:
    return Path(root) / "data"


def _http_json(url: str, timeout: float = 10.0, referer: str = "https://www.jx3box.com/") -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer,
                                               "Accept": "application/json, text/plain, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def _clean_title(s: str) -> str:
    return html.unescape(_TAG_RE.sub("", s or "")).strip()


def _boss_keys(name: str, aliases=()) -> list[str]:
    """BOSS 名 → 匹配关键词（全名、去异变后缀、去“恶战”等）。"""
    names = [name] + [a for a in (aliases or []) if a]
    base = (name or "").split("·")[0]
    keys = names + [base, base.replace("恶战", "")]
    out, seen = [], set()
    for k in keys:
        k = (k or "").strip()
        if len(k) >= 2 and k not in seen:
            seen.add(k)
            out.append(k)
    return out


# ---------------------------------------------------------------------------
# 魔盒 / B站 搜索
# ---------------------------------------------------------------------------

def jx3box_posts(keyword: str = "百战异闻录", pages: int = 14, timeout: float = 10.0) -> list[dict]:
    """魔盒文章搜索。注意：魔盒的 search 是整词匹配（不能带空格），所以用「百战异闻录」拉全量再按 BOSS 名过滤。"""
    return jx3box_search_direct(keyword, timeout, pages)


def jx3box_search_direct(keyword: str, timeout: float = 10.0, pages: int = 1) -> list[dict]:
    out = []
    for page in range(1, max(1, pages) + 1):
        try:
            d = _http_json(f"{JX3BOX_SEARCH}?search={urllib.parse.quote(keyword)}&page={page}", timeout)
        except Exception as e:
            if page == 1:
                raise
            print(f"[guides] 魔盒搜索第 {page} 页失败: {e}")
            break
        lst = ((d.get("data") or {}).get("list")) or []
        if not lst:
            break
        for p in lst:
            pid = p.get("ID")
            ptype = str(p.get("post_type") or "fb").lower()
            if not pid:
                continue
            out.append({
                "id": int(pid),
                "type": "jx3box",
                "title": _clean_title(p.get("post_title") or ""),
                "excerpt": _clean_title(p.get("post_excerpt") or ""),
                "post_type": ptype,
                "url": JX3BOX_POST_URL.format(type=JX3BOX_TYPE.get(ptype, "fb"), id=pid),
                "created": str(p.get("created_at") or ""),
            })
        if len(lst) < 10:
            break
        time.sleep(0.12)
    return out


def get_pool(force: bool = False) -> list[dict]:
    """（进程内缓存 30 分钟）魔盒「百战异闻录」文章池。"""
    now = time.time()
    if not force and _POOL["posts"] and now - _POOL["at"] < 1800:
        return _POOL["posts"]
    posts = jx3box_posts()
    _POOL["posts"] = posts
    _POOL["at"] = now
    return posts


JX3BOX_POST = "https://cms.jx3box.com/api/cms/post/{id}"


def html_to_text(h: str) -> str:
    """把魔盒文章 HTML 转成纯文本段落（段落间用换行分隔）。"""
    if not h:
        return ""
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", h)
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</(p|div|li|h[1-6]|tr)>", "\n", t)
    t = re.sub(r"(?i)<li[^>]*>", "· ", t)
    t = _TAG_RE.sub("", t)
    t = html.unescape(t).replace("\u00a0", " ").replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.split("\n")]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def jx3box_post_text(post_id: int, timeout: float = 10.0) -> str:
    """取魔盒文章正文（纯文本）。失败返回空串。"""
    try:
        d = _http_json(JX3BOX_POST.format(id=post_id), timeout)
        c = ((d.get("data") or {}).get("post_content")) or ""
        return html_to_text(c)
    except Exception as e:
        print("[guides] 读取魔盒文章正文失败:", post_id, e)
        return ""


def extract_excerpt(text: str, keys, max_chars: int = 900) -> str:
    """从文章正文里挑出和该 BOSS 相关的段落（命中关键词的段落 + 前后各一段），最多 max_chars 字。"""
    if not text:
        return ""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    hit_idx = [i for i, ln in enumerate(lines) if any(k in ln for k in keys)]
    if hit_idx:
        picked, last = [], None
        for i in hit_idx:
            for j in (i - 1, i):
                if 0 <= j < len(lines) and (last is None or j > last) and j not in picked:
                    # 只往前带一段，且避免带进太长的无关段落
                    if j == i - 1 and len(lines[j]) > 120:
                        continue
                    picked.append(j)
            last = i
        out = [lines[j] for j in sorted(set(picked))]
    else:
        out = lines[:12]
    res = "\n".join(out)
    if len(res) > max_chars:
        res = res[:max_chars].rstrip() + "…"
    return res


def bilibili_search(keyword: str, timeout: float = 10.0, limit: int = 20) -> list[dict]:
    url = (f"{BILI_SEARCH}?keyword={urllib.parse.quote(keyword)}"
           "&search_type=video&page=1")
    d = _http_json(url, timeout, referer="https://www.bilibili.com/")
    vids = []
    for block in (d.get("data") or {}).get("result") or []:
        if isinstance(block, dict) and block.get("result_type") == "video":
            vids = block.get("data") or []
            break
    out = []
    for v in vids[:limit]:
        bvid = v.get("bvid")
        if not bvid:
            continue
        out.append({
            "type": "bilibili",
            "title": _clean_title(v.get("title") or ""),
            "url": f"https://www.bilibili.com/video/{bvid}",
            "bvid": bvid,
            "author": v.get("author") or "",
            "play": int(v.get("play") or 0),
            "duration": v.get("duration") or "",
            "desc": _clean_title(v.get("description") or "")[:200],
        })
    return out


def fetch_boss_online(name: str, aliases=(), timeout: float = 10.0) -> dict:
    """抓一个 BOSS 的魔盒文章 + B站视频（只保留标题里确实含该 BOSS 名的）。"""
    keys = _boss_keys(name, aliases)
    base = keys[0]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    jx_hits = []
    try:
        pool = get_pool()
    except Exception as e:
        print("[guides] 魔盒文章池获取失败:", e)
        pool = []
    for p in pool:
        hay = p["title"] + " " + p.get("excerpt", "")
        if any(k in hay for k in keys):
            jx_hits.append(p)
    # 文章池里没有（或太少）→ 直接按 BOSS 名在魔盒搜一次（魔盒是整词匹配，BOSS 名都能搜到）
    if len(jx_hits) < 3:
        for kw in [base.replace("恶战", ""), base, name]:
            try:
                extra = jx3box_search_direct(kw, timeout, pages=2)
            except Exception as e:
                print("[guides] 魔盒定向搜索失败:", kw, e)
                continue
            for p in extra:
                hay = p["title"] + " " + p.get("excerpt", "")
                if not any(k in hay for k in keys):
                    continue
                if not re.search(r"百战|异闻|阶|三人|单刷|十人", hay):
                    continue
                jx_hits.append(p)
            if jx_hits:
                break
    # 去重 + 标题里带「百战」的优先
    seen_url, uniq = set(), []
    for p in jx_hits:
        if p["url"] in seen_url:
            continue
        seen_url.add(p["url"])
        uniq.append(p)
    uniq.sort(key=lambda p: ("百战" not in p["title"], -p["id"]))
    jx_hits = uniq[:6]

    # 取最相关的一篇魔盒文章正文做摘录（真正的文字攻略，不只是链接）
    excerpt, excerpt_title, excerpt_url = "", "", ""
    if jx_hits:
        best = jx_hits[0]
        for p in jx_hits:
            if "百战" in p["title"]:
                best = p
                break
        txt = jx3box_post_text(best["id"], timeout)
        ex = extract_excerpt(txt, keys)
        if ex:
            excerpt, excerpt_title, excerpt_url = ex, best["title"], best["url"]
    # 魔盒没摘到正文时，退而求其次：用 B站视频简介（UP 自己写的攻略要点）凑摘录
    if not excerpt and bili_hits:
        bits = []
        for v in bili_hits[:3]:
            d = (v.get("desc") or "").strip()
            if d:
                bits.append(f'{v["title"]}：{d}')
        if bits:
            excerpt = "\n".join(bits)[:900]
            excerpt_title = "B站视频简介摘录"
            excerpt_url = bili_hits[0]["url"]

    bili_hits = []
    try:
        qbase = base.replace("恶战", "")
        for q in (f"剑网3 百战 {qbase} 攻略", f"{qbase} 百战", f"剑网3 {qbase} 百战 教学"):
            vids = bilibili_search(q, timeout, limit=20)
            for v in vids:
                t = v["title"]
                if not any(k in t for k in keys):
                    continue
                if "百战" not in t:
                    continue
                bili_hits.append(v)
            if bili_hits:
                break
        seen_b, ub = set(), []
        for v in bili_hits:
            if v["url"] in seen_b:
                continue
            seen_b.add(v["url"])
            ub.append(v)
        ub.sort(key=lambda v: -v.get("play", 0))
        bili_hits = ub[:5]
    except Exception as e:
        print("[guides] B站搜索失败:", name, e)

    srcs = []
    for p in jx_hits:
        srcs.append({"type": "jx3box", "title": p["title"], "url": p["url"]})
    for v in bili_hits:
        srcs.append({"type": "bilibili", "title": v["title"], "url": v["url"],
                     "desc": (v.get("desc") or "")[:140]})
    srcs.append({
        "type": "jx3box_search",
        "title": f"魔盒搜索：百战 {base}",
        "url": "https://www.jx3box.com/search?keyword=" + urllib.parse.quote(f"百战 {base}"),
    })
    srcs.append({
        "type": "bilibili_search",
        "title": f"B站搜索：剑网3 百战 {base} 攻略",
        "url": "https://search.bilibili.com/all?keyword=" + urllib.parse.quote(f"剑网3 百战 {base} 攻略"),
    })
    return {
        "name": name,
        "fetched_at": now,
        "jx3box": jx_hits,
        "bilibili": bili_hits,
        "excerpt": excerpt,
        "excerpt_title": excerpt_title,
        "excerpt_url": excerpt_url,
        "sources": srcs,
    }


# ---------------------------------------------------------------------------
# 缓存读写
# ---------------------------------------------------------------------------

def online_cache_path(root) -> Path:
    return _data_dir(root) / "auto_guides.json"


def load_online_cache(root) -> dict:
    p = online_cache_path(root)
    if not p.exists():
        return {"fetched_at": "", "bosses": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8")) or {}
        d.setdefault("bosses", {})
        return d
    except Exception:
        return {"fetched_at": "", "bosses": {}}


def update_online_cache(root, boss_names: list[str], aliases_map: dict | None = None,
                        force: bool = False, log=None) -> tuple[dict, str]:
    """抓取并缓存「缺少打法」的 BOSS 网络攻略。返回 (cache, msg)。"""
    cache = load_online_cache(root)
    bosses = cache.setdefault("bosses", {})
    aliases_map = aliases_map or {}
    now = datetime.now()
    errs = []
    targets = []
    for n in boss_names:
        ent = bosses.get(n)
        fresh = False
        if ent and ent.get("sources"):
            try:
                ts = datetime.strptime(ent.get("fetched_at", ""), "%Y-%m-%d %H:%M:%S")
                fresh = (now - ts).days < 7
            except Exception:
                fresh = False
        if force or not fresh:
            targets.append(n)
    if not targets:
        return cache, ""
    for i, n in enumerate(targets, 1):
        if log:
            log(f"获取网络攻略 {i}/{len(targets)}：{n} …")
        try:
            bosses[n] = fetch_boss_online(n, aliases_map.get(n) or ())
        except Exception as e:
            errs.append(f"{n}({e})")
            # 保留旧缓存；没有旧缓存就写入搜索链接兜底
            if n not in bosses:
                base = n.split("·")[0]
                bosses[n] = {
                    "name": n, "fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "jx3box": [], "bilibili": [],
                    "sources": [
                        {"type": "jx3box_search", "title": f"魔盒搜索：百战 {base}",
                         "url": "https://www.jx3box.com/search?keyword=" + urllib.parse.quote(f"百战 {base}")},
                        {"type": "bilibili_search", "title": f"B站搜索：剑网3 百战 {base} 攻略",
                         "url": "https://search.bilibili.com/all?keyword=" + urllib.parse.quote(f"剑网3 百战 {base} 攻略")},
                    ],
                }
        time.sleep(0.25)
    cache["fetched_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    try:
        p = online_cache_path(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        errs.append(f"写缓存失败: {e}")
    msg = ("部分失败：" + "、".join(errs)) if errs else ""
    return cache, msg


# ---------------------------------------------------------------------------
# 网络攻略 → 自动打法
# ---------------------------------------------------------------------------

def auto_route(info: dict) -> dict:
    """把网络抓取结果转成一套「链接型」打法（无硬性门槛）。"""
    name = info.get("name") or ""
    jx = info.get("jx3box") or []
    bl = info.get("bilibili") or []
    steps = []
    for p in jx[:4]:
        steps.append(f"魔盒图文：{p['title']}（{p['url']}）")
    for v in bl[:3]:
        extra = f"，UP：{v.get('author', '')}" if v.get("author") else ""
        d = (v.get("desc") or "").strip()
        d_txt = f"　简介：{d[:70]}" if d else ""
        steps.append(f"B站视频：{v['title']}{extra}{d_txt}（{v['url']}）")
    if not steps:
        steps.append(f"暂无自动抓到的 {name} 攻略，可点下面的「魔盒搜索 / B站搜索」手动查看，"
                     "或把整理好的打法写进 data/my_routes.yaml")
    n_jx, n_bl = len(jx), len(bl)
    excerpt = info.get("excerpt") or ""
    summary = (f"根据魔盒 + B站实时搜索自动汇总（{info.get('fetched_at', '')}）："
               f"魔盒 {n_jx} 篇 / B站 {n_bl} 个视频。"
               + ("下面有魔盒攻略正文摘录，完整内容点攻略来源链接。" if excerpt
                  else "没抓到现成文字攻略，先点下面链接看；如已整理好可写入 data/my_routes.yaml 分享。"))
    srcs = info.get("sources") or []
    return {
        "id": "online",
        "name": "网络攻略（魔盒 + B站 自动获取）",
        "tag": "动态获取",
        "default": True,
        "summary": summary,
        "excerpt": excerpt,
        "excerpt_title": info.get("excerpt_title") or "",
        "excerpt_url": info.get("excerpt_url") or "",
        "need": {},
        "team": "按攻略链接里的配置携带；本工具未整理出固定门槛，可先按 BOSS 破绽颜色凑队",
        "recommend": [],
        "steps": steps,
        "mechanics": [],
        "extra_mechanics": [],
        "source": srcs[0] if srcs else {},
        "auto": True,
    }


# ---------------------------------------------------------------------------
# 合并：内置 ← 网络自动 ← 作者攻略包 ← 本地自定义
# ---------------------------------------------------------------------------

def _dedupe_sources(*lists) -> list[dict]:
    out, seen = [], set()
    for lst in lists:
        for s in lst or []:
            url = str((s or {}).get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            out.append(dict(s))
    return out


def _load_raw_yaml(path) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception as e:
        print(f"[guides] 读取 {p.name} 失败: {e}")
        return {}


def merge_routes(root, base_routes: dict, online_cache: dict | None = None) -> tuple[dict, dict]:
    """按优先级合并所有来源，返回 (routes, meta)。"""
    root = Path(root)
    data = _data_dir(root)
    online_cache = online_cache if online_cache is not None else load_online_cache(root)

    # 1) 内置
    merged = {k: {"sources": list(v.get("sources") or []),
                  "routes": list(v.get("routes") or [])} for k, v in (base_routes or {}).items()}
    base_bosses = set(merged)
    base_count = sum(len(v["routes"]) for v in merged.values())

    # 2) 网络自动：只补「还没有打法」的 BOSS，并给已有 BOSS 补链接
    online_added = []
    auto_raw = {}
    for boss, info in (online_cache.get("bosses") or {}).items():
        srcs = list(info.get("sources") or [])
        if boss not in merged or not merged[boss]["routes"]:
            auto_raw[boss] = {"sources": srcs, "routes": [auto_route(info)]}
        else:
            merged[boss]["sources"] = _dedupe_sources(merged[boss]["sources"], srcs)

    # 3) 作者攻略包
    pack_meta = {}
    pack_path = data / "guide_pack.json"
    if pack_path.exists():
        try:
            pack = json.loads(pack_path.read_text(encoding="utf-8")) or {}
        except Exception:
            pack = {}
        pack_meta = {k: pack.get(k) for k in ("version", "author", "note", "created_at", "source_url") if pack.get(k)}
        proutes = normalize_routes({"bosses": pack.get("routes") or {}})
        for boss, info in proutes.items():
            old_src = merged.get(boss, {}).get("sources") or []
            merged[boss] = {
                "sources": _dedupe_sources(info["sources"], old_src),
                "routes": info["routes"],
            }

    # 4) 本地自定义（最高优先级）
    custom_path = data / "my_routes.yaml"
    custom_bosses = []
    if custom_path.exists():
        c_raw = _load_raw_yaml(custom_path)
        croutes = normalize_routes(c_raw)
        for boss, info in croutes.items():
            old_src = merged.get(boss, {}).get("sources") or []
            merged[boss] = {
                "sources": _dedupe_sources(info["sources"], old_src),
                "routes": info["routes"],
            }
            custom_bosses.append(boss)

    # 把网络自动攻略补进去（仍缺打法的 BOSS）
    for boss, raw_info in auto_raw.items():
        if boss not in merged or not merged[boss]["routes"]:
            merged[boss] = normalize_routes({"bosses": {boss: raw_info}})[boss]
            online_added.append(boss)

    meta = {
        "base_bosses": len(base_bosses),
        "base_routes": base_count,
        "total_bosses": len(merged),
        "total_routes": sum(len(v["routes"]) for v in merged.values()),
        "online_bosses": online_added,
        "online_cache_at": online_cache.get("fetched_at") or "",
        "pack": pack_meta,
        "custom_bosses": custom_bosses,
        "auto_bosses": [b for b, v in merged.items()
                        if v["routes"] and all(r.get("auto") for r in v["routes"])],
    }
    return merged, meta


def online_targets(root, base_routes: dict) -> list[str]:
    """哪些 BOSS 还没有内置/攻略包/自定义打法 → 需要用网络攻略补。"""
    weekly_path = _data_dir(root) / "weekly.json"
    names = []
    try:
        w = json.loads(weekly_path.read_text(encoding="utf-8"))
        names = list((w.get("bosses") or {}).keys())
    except Exception:
        names = []
    covered = set(base_routes or {})
    pack_path = _data_dir(root) / "guide_pack.json"
    if pack_path.exists():
        try:
            pack = json.loads(pack_path.read_text(encoding="utf-8")) or {}
            covered |= set((pack.get("routes") or {}).keys())
        except Exception:
            pass
    custom = normalize_routes(_load_raw_yaml(_data_dir(root) / "my_routes.yaml"))
    covered |= set(custom)
    return [n for n in names if n not in covered]


# ---------------------------------------------------------------------------
# 作者攻略包：生成 / 下载
# ---------------------------------------------------------------------------

def build_pack(root, author: str = "", note: str = "") -> dict:
    """把当前路线（routes.yaml + my_routes.yaml 本地修改）打成一个可分享的攻略包。"""
    root = Path(root)
    data = _data_dir(root)
    raw = _load_raw_yaml(data / "routes.yaml")
    bosses_raw = dict(raw.get("bosses") or {})
    custom = _load_raw_yaml(data / "my_routes.yaml").get("bosses") or {}
    for boss, cfg in custom.items():
        cfg = cfg or {}
        if cfg.get("routes"):
            bosses_raw[boss] = cfg
        elif boss in bosses_raw and cfg.get("sources"):
            bosses_raw[boss] = dict(bosses_raw[boss], sources=_dedupe_sources(
                cfg.get("sources"), (bosses_raw[boss] or {}).get("sources")))
    now = datetime.now()
    pack = {
        "schema": 1,
        "version": now.strftime("%Y.%m.%d-%H%M"),
        "created_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "author": author or "",
        "note": note or "",
        "counts": {
            "bosses": len(bosses_raw),
            "routes": sum(len((c or {}).get("routes") or []) for c in bosses_raw.values()),
        },
        "routes": bosses_raw,
    }
    return pack


def save_pack(root, pack: dict) -> tuple[str, str]:
    """把攻略包写到 dist/guide_pack.json 并同步为 data/guide_pack.json。返回 (path, err)。"""
    root = Path(root)
    try:
        dist = root / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        txt = json.dumps(pack, ensure_ascii=False, indent=1)
        out = dist / "guide_pack.json"
        out.write_text(txt, encoding="utf-8")
        ( _data_dir(root) / "guide_pack.json").write_text(txt, encoding="utf-8")
        return str(out), ""
    except Exception as e:
        return "", str(e)


def download_pack(url: str, root, timeout: float = 15.0) -> tuple[dict | None, str]:
    """从 URL（或本地路径）下载攻略包并保存为 data/guide_pack.json。"""
    url = (url or "").strip()
    if not url:
        return None, "攻略包地址为空"
    try:
        if url.lower().startswith(("http://", "https://")):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8-sig", errors="replace")
        else:
            raw = Path(url).read_text(encoding="utf-8")
        pack = json.loads(raw)
        if not isinstance(pack, dict) or not isinstance(pack.get("routes"), dict):
            return None, "攻略包格式不对（缺少 routes 字段）"
        # 记录来源 URL 方便界面显示
        pack["source_url"] = url
        to_write = json.dumps(pack, ensure_ascii=False, indent=1)
        p = _data_dir(root) / "guide_pack.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(to_write, encoding="utf-8")
        return pack, ""
    except Exception as e:
        return None, f"同步失败：{e}"


# ---------------------------------------------------------------------------
# 来源显示
# ---------------------------------------------------------------------------

def source_type_label(t: str) -> str:
    return {
        "jx3box": "魔盒", "bilibili": "B站", "bilibili_search": "B站搜索",
        "jx3box_search": "魔盒搜索", "other": "攻略",
    }.get(t, t or "攻略")
