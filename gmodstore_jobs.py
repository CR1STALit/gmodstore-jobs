# -*- coding: utf-8 -*-
"""
Парсер вкладки Jobs на GmodStore.

Берёт новые заказы, оставляет только связанные с программированием
(Lua/GLua, аддоны, HUD/VGUI, гейммоды, веб, боты и т.п.),
переводит название и описание на русский и шлёт в Telegram.

Запуск:
    python gmodstore_jobs.py              # работает постоянно, проверяет каждые N минут
    python gmodstore_jobs.py --once       # одна проверка и выход
    python gmodstore_jobs.py --dry-run    # печатать в консоль, в Telegram не слать
    python gmodstore_jobs.py --test       # прогнать фильтр по 1-й странице и показать, что прошло/нет
"""
import argparse
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = "https://www.gmodstore.com"
BROWSE_URL = BASE + "/jobmarket/jobs/browse"
HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
SEEN_PATH = HERE / "seen_jobs.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

DEFAULT_CONFIG = {
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "check_interval_minutes": 5,
    "pages_to_scan": 2,
    # при первом запуске прислать подходящие заказы не старше стольких дней (0 = не присылать старые)
    "first_run_days": 7,
    "translate_to": "ru",
    "min_score": 2,
    "min_budget": 0,
    "description_max_chars": 900,
}

# ---------------- Фильтр "это программирование?" ----------------
# Слово -> вес. Ищется в названии (вес x2) и описании (вес x1, максимум 1 раз за слово).
CODE_KEYWORDS = {
    r"\blua\b": 3, r"\bglua\b": 3, r"\bcod(e|er|ers|ing)\b": 3, r"\bscript(s|er|ers|ing)?\b": 3,
    r"\bprogramm(er|ers|ing)\b": 3, r"\bdeveloper(s)?\b": 2, r"\bdev\b": 1,
    r"\baddon(s)?\b": 2, r"\bplugin(s)?\b": 2, r"\bmodule(s)?\b": 1,
    r"\bhud\b": 2, r"\bvgui\b": 3, r"\bderma\b": 3, r"\b(ui|gui)\b": 1, r"\bmenu\b": 1,
    r"\bgamemode\b": 2, r"\bschema\b": 2, r"\bhelix\b": 2, r"\bnutscript\b": 2,
    r"\bswep(s)?\b": 2, r"\bsent(s)?\b": 1, r"\bentit(y|ies)\b": 1, r"\bnet ?messages?\b": 3,
    r"\bsql(ite)?\b": 3, r"\bmysql(oo)?\b": 3, r"\bdatabase\b": 2, r"\bapi\b": 2,
    r"\bweb ?site\b": 1, r"\bweb\b": 1, r"\bphp\b": 3, r"\blaravel\b": 3, r"\bjavascript\b": 3,
    r"\bjs\b": 2, r"\btypescript\b": 3, r"\breact\b": 2, r"\bnode(\.?js)?\b": 2, r"\bpython\b": 3,
    r"\bhtml\b": 2, r"\bcss\b": 2, r"\bdiscord bot\b": 3, r"\bbot\b": 1,
    r"\bbug(s)?\b": 2, r"\bfix(es|ing)?\b": 1, r"\boptimi[sz]": 2, r"\bexploit(s)?\b": 1,
    r"\bconfig(ure|uration)?\b": 1, r"\bsystem\b": 1, r"\bdarkrp\b": 1, r"\bulx\b": 1,
    r"\bsam\b": 1, r"\binventory\b": 1, r"\bf4 ?menu\b": 2, r"\bscoreboard\b": 2,
    r"\bloading ?screen\b": 1, r"\bdonat(e|ion) (system|store)\b": 2, r"\bnpc(s)?\b": 1,
    r"\bnetworking\b": 2, r"\bbackend\b": 3, r"\bfrontend\b": 2, r"\bfull[- ]?stack\b": 3,
    r"\b(ui ?/? ?ux|uix|uiux)\b": 2, r"\bweapon ?base\b": 3, r"\bskill ?tree\b": 2,
    r"\bauction house\b": 2, r"\bclockwork\b": 2, r"\bscripter(s)?\b": 3,
}

# если в НАЗВАНИИ есть такие слова, категорию автора не учитываем (её часто ставят наугад)
STRONG_TITLE_RX = re.compile(r"\b(lua|glua|developer|dev|coder|programmer|scripter|script|helix|nutscript|"
                             r"clockwork|schema|plugin|hud|vgui|derma|ui ?/? ?ux|uiux|weapon ?base)\b")

NON_CODE_KEYWORDS = {
    r"\bmap(per|pers|ping|s)?\b": 3, r"\bhammer\b": 2, r"\bvmf\b": 3, r"\bbsp\b": 2,
    r"\bmodel(l)?(er|ers|ing)?\b": 3, r"\bplayer ?models?\b": 3, r"\bblender\b": 3, r"\btextur(e|es|ing)\b": 2,
    r"\brig(ging)?\b": 2, r"\banimat(or|ion|ions)\b": 2, r"\bsfm\b": 3, r"\btrailer\b": 3,
    r"\bvideo\b": 2, r"\bartwork\b": 2, r"\blogo(s)?\b": 3, r"\bbanner(s)?\b": 2, r"\bgraphic(s)?\b": 2,
    r"\bdesign(er)?\b": 1, r"\bpose\b": 2, r"\bposter\b": 2, r"\bthumbnail(s)?\b": 2,
    r"\badverti[sz]": 3, r"\bmarketing\b": 3, r"\bpromo(tion)?\b": 2,
    r"\bstaff\b": 2, r"\bmoderator(s)?\b": 2, r"\bmanager\b": 2, r"\bleadership\b": 2,
    r"\bsound(s)?\b": 1, r"\bmusic\b": 2, r"\bvoice\b": 2, r"\bmodels? port\b": 2,
}

CLOSED_RX = re.compile(r"\b(closed|job (is )?finish(ed)?|filled|taken|found( someone)?)\b", re.I)

CODE_CATEGORIES = {"hud": 2, "vgui": 2, "web": 2, "gamemode": 1, "ttt": 1, "prophunt": 1,
                   "loading screen": 1, "donation": 1, "darkrp": 0, "administration": 0}
NON_CODE_CATEGORIES = {"mapping": 3, "modelling": 3, "artwork": 3, "holiday": 0}


def score_job(title: str, description: str, category: str):
    """Возвращает (score, совпавшие слова за, совпавшие слова против)."""
    title_l = title.lower()
    desc_l = description.lower()
    plus, minus = [], []
    score = 0
    for rx, w in CODE_KEYWORDS.items():
        if re.search(rx, title_l):
            score += w * 2
            plus.append(re.search(rx, title_l).group(0))
        elif re.search(rx, desc_l):
            score += w
            plus.append(re.search(rx, desc_l).group(0))
    for rx, w in NON_CODE_KEYWORDS.items():
        if re.search(rx, title_l):
            score -= w * 2
            minus.append(re.search(rx, title_l).group(0))
        elif re.search(rx, desc_l):
            score -= w
            minus.append(re.search(rx, desc_l).group(0))
    cat = (category or "").lower()
    score += CODE_CATEGORIES.get(cat, 0) * 2
    if not STRONG_TITLE_RX.search(title_l):
        score -= NON_CODE_CATEGORIES.get(cat, 0) * 2
    return score, plus, minus


# ---------------- Загрузка с сайта ----------------
session = requests.Session()
session.headers.update(HEADERS)

PAGE_JSON_RX = re.compile(r'<script[^>]*type="application/json"[^>]*>(\{"component".*?)</script>', re.S)


def fetch_props(url, params=None):
    for attempt in range(3):
        try:
            r = session.get(url, params=params, timeout=30)
            r.raise_for_status()
            m = PAGE_JSON_RX.search(r.text)
            if not m:
                raise RuntimeError("на странице не найден JSON с данными (сайт поменял вёрстку или Cloudflare)")
            return json.loads(m.group(1))["props"]
        except Exception as e:
            if attempt == 2:
                raise
            print(f"  ошибка загрузки {url}: {e}, повтор...")
            time.sleep(5 * (attempt + 1))


def list_jobs(pages: int):
    jobs = []
    for page in range(1, pages + 1):
        props = fetch_props(BROWSE_URL, {"sortby": "new", "page": page})
        jobs.extend(props.get("jobs") or [])
        if page >= (props.get("lastPage") or 1):
            break
    return jobs


def delta_to_text(desc) -> str:
    """Описание хранится в формате Quill Delta ({"ops":[{"insert": "..."}]})."""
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
            attrs = op.get("attributes") or {}
            if ins == "\n" and attrs.get("list"):
                # пункт списка: добавить маркер в начало последней строки
                text = "".join(out)
                last_nl = text.rfind("\n")
                out = [text[:last_nl + 1] + "• " + text[last_nl + 1:]]
            out.append(ins)
        elif isinstance(ins, dict) and "image" in ins:
            out.append("[картинка]")
    text = "".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def job_details(url):
    props = fetch_props(url)
    job = props.get("job") or {}
    return {
        "description": delta_to_text(job.get("description")),
        "due": job.get("dueAt"),
        "views": job.get("views"),
    }


def parse_budget(s):
    try:
        return float(re.sub(r"[^\d.]", "", s or "") or 0)
    except ValueError:
        return 0.0


# ---------------- Перевод ----------------
def translate(text: str, target: str) -> str:
    """Бесплатный эндпоинт Google Translate (без ключа). При ошибке возвращает ''."""
    if not text.strip():
        return ""
    try:
        r = requests.post(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": target, "dt": "t"},
            data={"q": text[:4500]},
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        if data and len(data) > 2 and data[2] == target:
            return text  # уже на нужном языке
        return "".join(chunk[0] for chunk in data[0] if chunk and chunk[0])
    except Exception as e:
        print(f"  перевод не удался: {e}")
        return ""


# ---------------- Отправка ----------------
def short(text, n):
    text = text.strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def format_message(job, details, tr_title, tr_desc, cfg, plus):
    e = html.escape
    created = job.get("createdAt", "")
    try:
        created = datetime.fromisoformat(created).astimezone().strftime("%d.%m.%Y %H:%M")
    except ValueError:
        pass
    n = cfg["description_max_chars"]
    lines = [
        f"🧑‍💻 <b>{e(job['title'])}</b>",
    ]
    if tr_title and tr_title.strip().lower() != job["title"].strip().lower():
        lines.append(f"🇷🇺 <i>{e(tr_title)}</i>")
    lines += [
        "",
        f"💰 Бюджет: <b>{e(job.get('budget') or '—')}</b>",
        f"📨 Откликов: <b>{job.get('applications', 0)}</b>",
        f"📂 Категория: {e(job.get('category') or '—')}",
        f"🕒 Опубликован: {e(created)}",
    ]
    if details.get("due"):
        try:
            lines.append("⏳ Срок: " + datetime.fromisoformat(details["due"]).strftime("%d.%m.%Y"))
        except ValueError:
            pass
    desc = tr_desc or details.get("description") or ""
    if desc:
        lines += ["", "<b>Описание" + (" (перевод)" if tr_desc else "") + ":</b>", e(short(desc, n))]
    if plus:
        lines += ["", "🔎 <i>" + e(", ".join(dict.fromkeys(plus))[:150]) + "</i>"]
    lines += ["", f"🔗 <a href=\"{e(job['url'])}\">Открыть заказ</a>"]
    return "\n".join(lines)


def send_telegram(cfg, text):
    token, chat = cfg["telegram_bot_token"], cfg["telegram_chat_id"]
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
        timeout=20,
    )
    if r.status_code == 429:
        wait = r.json().get("parameters", {}).get("retry_after", 5)
        time.sleep(wait + 1)
        return send_telegram(cfg, text)
    if not r.ok:
        raise RuntimeError(f"Telegram ответил {r.status_code}: {r.text[:300]}")


def deliver(cfg, text, dry_run):
    if dry_run or not cfg["telegram_bot_token"] or not cfg["telegram_chat_id"]:
        plain = re.sub(r"<[^>]+>", "", text)
        print("\n" + "=" * 70 + "\n" + html.unescape(plain) + "\n" + "=" * 70)
    else:
        send_telegram(cfg, text)
        time.sleep(1.1)


# ---------------- Основной цикл ----------------
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    else:
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Создан {CONFIG_PATH.name} — впишите туда токен бота и chat_id.")
    # переменные окружения важнее файла (так передаются секреты в GitHub Actions)
    for key, env in (("telegram_bot_token", "TELEGRAM_BOT_TOKEN"), ("telegram_chat_id", "TELEGRAM_CHAT_ID")):
        if os.environ.get(env):
            cfg[key] = os.environ[env].strip()
    return cfg


def load_seen():
    if SEEN_PATH.exists():
        return set(json.loads(SEEN_PATH.read_text(encoding="utf-8")))
    return None  # первый запуск


def save_seen(seen):
    SEEN_PATH.write_text(json.dumps(sorted(seen)), encoding="utf-8")


def check(cfg, dry_run=False):
    seen = load_seen()
    first_run = seen is None
    seen = seen or set()
    jobs = list_jobs(cfg["pages_to_scan"])
    now = datetime.now(timezone.utc)
    new = [j for j in jobs if j["id"] not in seen]
    sent = 0
    for job in reversed(new):  # от старых к новым
        seen.add(job["id"])
        if first_run:
            try:
                age_days = (now - datetime.fromisoformat(job["createdAt"])).days
            except (KeyError, ValueError):
                age_days = 999
            if age_days > cfg["first_run_days"]:
                continue
        if parse_budget(job.get("budget")) < cfg["min_budget"]:
            continue
        if CLOSED_RX.search(job["title"]):
            continue
        # быстрая отсечка по названию+категории, чтобы не грузить лишние страницы
        pre, _, _ = score_job(job["title"], "", job.get("category", ""))
        if pre <= -6:
            continue
        try:
            details = job_details(job["url"])
        except Exception as e:
            print(f"  не удалось открыть {job['url']}: {e}")
            seen.discard(job["id"])  # попробуем в следующий раз
            continue
        score, plus, minus = score_job(job["title"], details["description"], job.get("category", ""))
        if score < cfg["min_score"]:
            print(f"  пропуск [{score:+}] {job['title']}")
            continue
        tr_title = translate(job["title"], cfg["translate_to"])
        tr_desc = translate(short(details["description"], 3000), cfg["translate_to"])
        msg = format_message(job, details, tr_title, tr_desc, cfg, plus)
        try:
            deliver(cfg, msg, dry_run)
            sent += 1
            print(f"  ОТПРАВЛЕН [{score:+}] {job['title']}")
        except Exception as e:
            print(f"  ошибка отправки: {e}")
            seen.discard(job["id"])
        save_seen(seen)
    save_seen(seen)
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] проверено {len(jobs)}, новых {len(new)}, отправлено {sent}")


def ping(cfg, dry_run=False):
    """Тестовое сообщение + пример самого свежего подходящего заказа (даже если уже был)."""
    deliver(cfg, "✅ <b>Бот подключён.</b>\nНиже пример того, как будут выглядеть заказы.", dry_run)
    for job in list_jobs(cfg["pages_to_scan"]):
        if CLOSED_RX.search(job["title"]):
            continue
        details = job_details(job["url"])
        score, plus, _ = score_job(job["title"], details["description"], job.get("category", ""))
        if score >= cfg["min_score"]:
            tr_title = translate(job["title"], cfg["translate_to"])
            tr_desc = translate(short(details["description"], 3000), cfg["translate_to"])
            deliver(cfg, format_message(job, details, tr_title, tr_desc, cfg, plus), dry_run)
            print(f"пример отправлен: {job['title']}")
            return
    deliver(cfg, "Подходящих заказов на первых страницах сейчас нет.", dry_run)


def test_filter(cfg):
    jobs = list_jobs(1)
    for job in jobs:
        d = job_details(job["url"])
        score, plus, minus = score_job(job["title"], d["description"], job.get("category", ""))
        mark = "ДА " if score >= cfg["min_score"] else "нет"
        print(f"{mark} [{score:+4}] {job['category']:<12} {job['budget']:>10}  {job['applications']:>3} откл.  {job['title'][:60]}")
        print(f"            + {', '.join(dict.fromkeys(plus))[:90]}")
        print(f"            - {', '.join(dict.fromkeys(minus))[:90]}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="одна проверка и выход")
    ap.add_argument("--dry-run", action="store_true", help="печатать в консоль вместо Telegram")
    ap.add_argument("--test", action="store_true", help="показать, как фильтр оценивает 1-ю страницу")
    ap.add_argument("--ping", action="store_true", help="отправить тестовое сообщение и пример заказа")
    args = ap.parse_args()
    cfg = load_config()

    if args.test:
        test_filter(cfg)
        return
    if not args.dry_run and not (cfg["telegram_bot_token"] and cfg["telegram_chat_id"]):
        if os.environ.get("GITHUB_ACTIONS"):
            print("ОШИБКА: секреты TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID не заданы или пустые "
                  "(Settings → Secrets and variables → Actions).")
            sys.exit(1)
        print("Telegram не настроен в config.json — заказы будут выводиться в консоль.")
    if args.ping:
        try:
            ping(cfg, args.dry_run)
        except Exception as e:
            print(f"ОШИБКА: {e}")
            sys.exit(1)
        return

    while True:
        try:
            check(cfg, args.dry_run)
        except Exception as e:
            print(f"Ошибка проверки: {e}")
            if args.once:
                sys.exit(1)  # чтобы в GitHub Actions запуск был помечен красным
        if args.once:
            break
        time.sleep(max(1, cfg["check_interval_minutes"]) * 60)


if __name__ == "__main__":
    main()
