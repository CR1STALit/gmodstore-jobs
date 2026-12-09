# -*- coding: utf-8 -*-
"""
Площадки с заказами. Каждая функция fetch_*() возвращает список заказов в едином формате:

    {"id", "source", "title", "url", "budget", "applications", "applications_label",
     "category", "created" (datetime UTC), "description", "lang", "match"}

Отфильтрованы только заказы на программирование (см. filters.py).
"""
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

import requests

import filters

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
}
session = requests.Session()
session.headers.update(HEADERS)

SOURCE_NAMES = {
    "gmodstore": "🔧 GmodStore",
    "fivem": "🚓 FiveM (Cfx.re)",
    "redm": "🤠 RedM (Cfx.re)",
    "roblox": "🧱 Roblox DevForum",
    "kwork": "🇷🇺 Kwork",
    "fl": "🇷🇺 FL.ru",
}


def get(url, **kw):
    for attempt in range(3):
        try:
            r = session.get(url, timeout=30, **kw)
            r.raise_for_status()
            return r
        except Exception as e:
            if attempt == 2:
                raise
            print(f"  ошибка загрузки {url}: {e}, повтор...")
            time.sleep(4 * (attempt + 1))


def strip_html(s: str) -> str:
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s or "", flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


# ======================================================================
# GmodStore
# ======================================================================
GMOD_BROWSE = "https://www.gmodstore.com/jobmarket/jobs/browse"
PAGE_JSON_RX = re.compile(r'<script[^>]*type="application/json"[^>]*>(\{"component".*?)</script>', re.S)


def _gmod_props(url, params=None):
    m = PAGE_JSON_RX.search(get(url, params=params).text)
    if not m:
        raise RuntimeError("GmodStore: на странице не найден JSON с данными")
    return json.loads(m.group(1))["props"]


def _delta_to_text(desc) -> str:
    """Описание GmodStore хранится в формате Quill Delta."""
    if not desc:
        return ""
    if isinstance(desc, str):
        try:
            desc = json.loads(desc)
        except ValueError:
            return desc
    out = []
    for op in desc.get("ops", []):
        ins = op.get("insert")
        if isinstance(ins, str):
            if ins == "\n" and (op.get("attributes") or {}).get("list"):
                text = "".join(out)
                k = text.rfind("\n")
                out = [text[:k + 1] + "• " + text[k + 1:]]
            out.append(ins)
        elif isinstance(ins, dict) and "image" in ins:
            out.append("[картинка]")
    return re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()


def gmod_list(pages):
    jobs = []
    for page in range(1, pages + 1):
        props = _gmod_props(GMOD_BROWSE, {"sortby": "new", "page": page})
        jobs.extend(props.get("jobs") or [])
        if page >= (props.get("lastPage") or 1):
            break
    return jobs


def fetch_gmodstore(cfg, is_new):
    out = []
    for j in gmod_list(cfg["pages_to_scan"]):
        jid = "gmodstore:" + j["id"]
        if not is_new(jid, _iso(j.get("createdAt"))):
            continue
        if filters.CLOSED_RX.search(j["title"]):
            continue
        pre, _, _ = filters.score_gmod(j["title"], "", j.get("category", ""))
        desc, due = "", None
        if pre > -6:
            job = _gmod_props(j["url"]).get("job") or {}
            desc, due = _delta_to_text(job.get("description")), job.get("dueAt")
        score, plus, _ = filters.score_gmod(j["title"], desc, j.get("category", ""))
        out.append({
            "id": jid, "source": "gmodstore", "title": j["title"], "url": j["url"],
            "budget": j.get("budget") or "", "applications": j.get("applications"),
            "applications_label": "Откликов", "category": j.get("category", ""),
            "created": _iso(j.get("createdAt")), "due": _iso(due), "description": desc, "lang": "en",
            "ok": score >= cfg["min_score"], "match": ", ".join(dict.fromkeys(plus)),
            "why": f"[{score:+}]",
        })
    return out


# ======================================================================
# Discourse-форумы: Cfx.re (FiveM / RedM) и Roblox DevForum
# ======================================================================
DISCOURSE = {
    "fivem": ("https://forum.cfx.re", "/c/server-development/server-bazaar/38/l/latest.json"),
    "redm": ("https://forum.cfx.re", "/c/redm-server-development/redm-server-bazaar/69/l/latest.json"),
    "roblox": ("https://devforum.roblox.com", "/c/collaboration/recruitment/82/l/latest.json"),
}


def fetch_discourse(source, cfg, is_new):
    base, path = DISCOURSE[source]
    topics = get(base + path).json()["topic_list"]["topics"]
    out = []
    for t in topics:
        if t.get("pinned"):
            continue
        tid = f"{source}:{t['id']}"
        created = _iso(t.get("created_at"))
        if not is_new(tid, created):
            continue
        tags = [x["slug"] if isinstance(x, dict) else str(x) for x in (t.get("tags") or [])]
        # быстрая отсечка по названию, без загрузки темы
        if filters.FOR_HIRE_RX.search(t["title"]) or filters.CLOSED_FORUM_RX.search(t["title"]):
            out.append({"id": tid, "ok": False, "title": t["title"], "why": "for hire / закрыт"})
            continue
        topic = get(f"{base}/t/{t['id']}.json").json()
        desc = strip_html(topic["post_stream"]["posts"][0]["cooked"])
        ok, why = filters.score_forum(t["title"], desc, tags)
        out.append({
            "id": tid, "source": source, "title": t["title"],
            "url": f"{base}/t/{t.get('slug', 'topic')}/{t['id']}",
            "budget": filters.money_from_text(t["title"] + " " + desc) or "не указан",
            "applications": max(0, (t.get("posts_count") or 1) - 1),
            "applications_label": "Ответов в теме",
            "category": ", ".join(tags[:5]), "created": created, "description": desc, "lang": "en",
            "ok": ok, "match": why if ok else "", "why": why,
        })
        time.sleep(0.5)
    return out


# ======================================================================
# Kwork — раздел "Разработка и IT"
# ======================================================================
MSK = timezone(timedelta(hours=3))


def fetch_kwork(cfg, is_new):
    out = []
    for page in range(1, cfg.get("kwork_pages", 3) + 1):
        h = get("https://kwork.ru/projects", params={"c": 11, "page": page}).text
        i = h.find("window.stateData")
        if i < 0:
            raise RuntimeError("Kwork: не найден stateData (поменялась вёрстка?)")
        state, _ = json.JSONDecoder().raw_decode(h[h.find("{", i):])
        data = state["wantsListData"]["pagination"]
        for w in data["data"]:
            wid = f"kwork:{w['id']}"
            try:
                created = datetime.strptime(w["date_create"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=MSK)
            except (KeyError, ValueError):
                created = None
            if not is_new(wid, created):
                continue
            desc = (w.get("description") or "").strip()
            ok, why = filters.score_ru(w["name"], desc, cfg["ru_boards_filter"])
            price = _rub(w.get("priceLimit"))
            maxp = _rub(w.get("possiblePriceLimit"))
            budget = f"до {price}" + (f" (допустимо до {maxp})" if maxp and maxp != price else "") if price else "не указан"
            out.append({
                "id": wid, "source": "kwork", "title": w["name"],
                "url": f"https://kwork.ru/projects/{w['id']}/view",
                "budget": budget, "applications": int(w.get("kwork_count") or 0),
                "applications_label": "Предложений", "category": "Разработка и IT",
                "created": created, "description": desc, "lang": "ru",
                "time_left": w.get("timeLeft"),
                "ok": ok, "match": why if ok else "", "why": why,
            })
        if page >= data.get("last_page", 1):
            break
        time.sleep(1)
    return out


def _rub(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return ""
    return f"{n:,.0f} ₽".replace(",", " ") if n else ""


# ======================================================================
# FL.ru — RSS раздела "Программирование"
# ======================================================================
def fetch_fl(cfg, is_new):
    root = ET.fromstring(get("https://www.fl.ru/rss/all.xml", params={"category": 5}).content)
    out = []
    for it in root.findall(".//item"):
        link = it.findtext("link") or ""
        m = re.search(r"/projects/(\d+)/", link)
        if not m:
            continue
        fid = "fl:" + m.group(1)
        try:
            created = parsedate_to_datetime(it.findtext("pubDate"))
        except (TypeError, ValueError):
            created = None
        if not is_new(fid, created):
            continue
        title = html.unescape(it.findtext("title") or "")
        bm = re.search(r"\s*\(Бюджет:\s*([^)]*)\)\s*$", title)
        budget = re.sub(r"\s+", " ", bm.group(1)).strip() if bm else "по договорённости"
        title = title[:bm.start()].strip() if bm else title.strip()
        desc = strip_html(it.findtext("description") or "")
        category = html.unescape(it.findtext("category") or "")
        ok, why = filters.score_ru(title, desc, cfg["ru_boards_filter"])
        if not re.search(r"программ|разработ|игр|скрипт|бот", category, re.I):
            ok, why = False, "не программирование: " + category[:40]
        out.append({
            "id": fid, "source": "fl", "title": title, "url": link, "budget": budget,
            "applications": None, "applications_label": "Откликов",
            "category": category,
            "created": created, "description": desc, "lang": "ru",
            "ok": ok, "match": why if ok else "", "why": why,
        })
    return out


def _iso(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


FETCHERS = {
    "gmodstore": fetch_gmodstore,
    "fivem": lambda cfg, is_new: fetch_discourse("fivem", cfg, is_new),
    "redm": lambda cfg, is_new: fetch_discourse("redm", cfg, is_new),
    "roblox": lambda cfg, is_new: fetch_discourse("roblox", cfg, is_new),
    "kwork": fetch_kwork,
    "fl": fetch_fl,
}
