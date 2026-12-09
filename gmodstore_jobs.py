# -*- coding: utf-8 -*-
"""
Бот заказов на программирование → Telegram.

Площадки: GmodStore Jobs, FiveM и RedM (форум Cfx.re), Roblox DevForum, Kwork, FL.ru.
Оставляет только заказы на программирование, переводит английские на русский,
показывает бюджет и число откликов.

Запуск:
    python gmodstore_jobs.py              # работает постоянно, проверяет каждые N минут
    python gmodstore_jobs.py --once       # одна проверка и выход (так запускает GitHub Actions)
    python gmodstore_jobs.py --dry-run    # печатать в консоль, в Telegram не слать
    python gmodstore_jobs.py --test       # показать, что фильтр пропустил/отсеял (ничего не отправляет)
    python gmodstore_jobs.py --ping       # тестовое сообщение в Telegram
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

import sources

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
SEEN_PATH = HERE / "seen_jobs.json"

DEFAULT_CONFIG = {
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "check_interval_minutes": 5,
    # какие площадки проверять
    "sources": {"gmodstore": True, "fivem": True, "redm": True, "roblox": True, "kwork": True, "fl": True},
    # Kwork/FL: "all" — всё программирование (веб, боты, 1С, игры...), "games" — только игровое
    "ru_boards_filter": "all",
    "pages_to_scan": 2,          # GmodStore: страниц списка
    "kwork_pages": 3,            # Kwork: страниц списка
    "first_run_days": 7,         # при подключении новой площадки прислать заказы не старше N дней
    "max_age_days": 14,          # никогда не присылать заказы старше N дней
    "max_per_run": 10,           # не больше N сообщений с одной площадки за проверку
    "translate_to": "ru",
    "min_score": 2,              # строгость фильтра GmodStore
    "description_max_chars": 900,
}


# ---------------- Настройки и состояние ----------------
def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        user = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(user.get("sources"), dict):
            cfg["sources"].update(user.pop("sources"))
        cfg.update(user)
    else:
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
    # переменные окружения важнее файла (так передаются секреты в GitHub Actions)
    for key, env in (("telegram_bot_token", "TELEGRAM_BOT_TOKEN"), ("telegram_chat_id", "TELEGRAM_CHAT_ID")):
        if os.environ.get(env):
            cfg[key] = os.environ[env].strip()
    return cfg


def load_seen():
    """{"gmodstore": [...ids], "kwork": [...], ...}. Старый формат (просто список) = GmodStore."""
    if not SEEN_PATH.exists():
        return {}
    data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {"gmodstore": {i if ":" in i else "gmodstore:" + i for i in data}}
    return {k: set(v) for k, v in data.items()}


def save_seen(seen):
    # храним не больше 3000 id на площадку, чтобы файл не рос бесконечно
    out = {k: sorted(v)[-3000:] for k, v in seen.items()}
    SEEN_PATH.write_text(json.dumps(out, indent=0), encoding="utf-8")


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
            headers={"User-Agent": sources.HEADERS["User-Agent"]},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        if data and len(data) > 2 and data[2] == target:
            return ""
        return "".join(chunk[0] for chunk in data[0] if chunk and chunk[0])
    except Exception as e:
        print(f"  перевод не удался: {e}")
        return ""


# ---------------- Сообщение ----------------
def short(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def fmt_date(d, with_time=True):
    if not d:
        return ""
    return d.astimezone().strftime("%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y")


def format_message(job, cfg, tr_title="", tr_desc=""):
    e = html.escape
    lines = [
        f"<b>{e(sources.SOURCE_NAMES.get(job['source'], job['source']))}</b>",
        f"🧑‍💻 <b>{e(job['title'])}</b>",
    ]
    if tr_title and tr_title.strip().lower() != job["title"].strip().lower():
        lines.append(f"🇷🇺 <i>{e(tr_title)}</i>")
    lines += ["", f"💰 Бюджет: <b>{e(job.get('budget') or '—')}</b>"]
    if job.get("applications") is not None:
        lines.append(f"📨 {job.get('applications_label', 'Откликов')}: <b>{job['applications']}</b>")
    if job.get("category"):
        lines.append(f"📂 Категория: {e(job['category'])}")
    if job.get("created"):
        lines.append(f"🕒 Опубликован: {fmt_date(job['created'])}")
    if job.get("due"):
        lines.append(f"⏳ Срок: {fmt_date(job['due'], False)}")
    if job.get("time_left"):
        lines.append(f"⏳ Приём предложений: ещё {e(job['time_left'])}")
    desc = tr_desc or job.get("description") or ""
    if desc:
        lines += ["", "<b>Описание" + (" (перевод)" if tr_desc else "") + ":</b>",
                  e(short(desc, cfg["description_max_chars"]))]
    if job.get("match"):
        lines += ["", "🔎 <i>" + e(job["match"][:150]) + "</i>"]
    lines += ["", f"🔗 <a href=\"{e(job['url'])}\">Открыть заказ</a>"]
    return "\n".join(lines)


def send_telegram(cfg, text):
    r = requests.post(
        f"https://api.telegram.org/bot{cfg['telegram_bot_token']}/sendMessage",
        json={"chat_id": cfg["telegram_chat_id"], "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True},
        timeout=20,
    )
    if r.status_code == 429:
        time.sleep(r.json().get("parameters", {}).get("retry_after", 5) + 1)
        return send_telegram(cfg, text)
    if not r.ok:
        raise RuntimeError(f"Telegram ответил {r.status_code}: {r.text[:300]}")


def deliver(cfg, text, dry_run):
    if dry_run or not cfg["telegram_bot_token"] or not cfg["telegram_chat_id"]:
        print("\n" + "=" * 70 + "\n" + html.unescape(re.sub(r"<[^>]+>", "", text)) + "\n" + "=" * 70)
    else:
        send_telegram(cfg, text)
        time.sleep(1.1)


def send_job(cfg, job, dry_run):
    tr_title = tr_desc = ""
    if job.get("lang") != cfg["translate_to"]:
        tr_title = translate(job["title"], cfg["translate_to"])
        tr_desc = translate(short(job.get("description", ""), 3000), cfg["translate_to"])
    deliver(cfg, format_message(job, cfg, tr_title, tr_desc), dry_run)


# ---------------- Проверка ----------------
def make_is_new(seen_src, first_run, cfg):
    limit = cfg["first_run_days"] if first_run else cfg["max_age_days"]
    now = datetime.now(timezone.utc)

    def is_new(job_id, created):
        if job_id in seen_src:
            return False
        if created and (now - created).total_seconds() > limit * 86400:
            seen_src.add(job_id)  # старый — запоминаем, чтобы больше не проверять
            return False
        return True
    return is_new


def check(cfg, dry_run=False, only=None, test=False):
    """Возвращает число площадок, которые не удалось проверить."""
    seen = load_seen()
    failed = 0
    for source, enabled in cfg["sources"].items():
        if not enabled or source not in sources.FETCHERS or (only and source not in only):
            continue
        first_run = source not in seen
        seen_src = seen.setdefault(source, set())
        if test:
            seen_src = set()
            first_run = False
        try:
            jobs = sources.FETCHERS[source](cfg, make_is_new(seen_src, first_run, cfg))
        except Exception as e:
            failed += 1
            print(f"[{source}] ОШИБКА: {e}")
            continue
        good = [j for j in jobs if j.get("ok")]
        for j in jobs:
            if test or not j.get("ok"):
                mark = "ДА " if j.get("ok") else "нет"
                print(f"  [{source}] {mark} {j.get('why', '')[:40]:<40} | {j['title'][:70]}")
            if not test:
                seen_src.add(j["id"])
        if test:
            continue
        good.sort(key=lambda j: j.get("created") or datetime.min.replace(tzinfo=timezone.utc))
        sent = 0
        for job in good[-cfg["max_per_run"]:]:
            try:
                send_job(cfg, job, dry_run)
                sent += 1
                print(f"  [{source}] ОТПРАВЛЕН: {job['title'][:70]}")
            except Exception as e:
                print(f"  [{source}] ошибка отправки: {e}")
                seen_src.discard(job["id"])
        save_seen(seen)
        print(f"[{datetime.now():%H:%M:%S}] {source}: новых {len(jobs)}, подходящих {len(good)}, отправлено {sent}")
    return failed


def ping(cfg, dry_run=False):
    enabled = [sources.SOURCE_NAMES[s] for s, on in cfg["sources"].items() if on and s in sources.SOURCE_NAMES]
    deliver(cfg, "✅ <b>Бот подключён.</b>\nПлощадки: " + ", ".join(enabled) +
            "\nНиже пример того, как будут выглядеть заказы.", dry_run)
    good = [j for j in sources.fetch_gmodstore(cfg, lambda i, c: True) if j["ok"]]
    if good:
        send_job(cfg, good[0], dry_run)
        print(f"пример отправлен: {good[0]['title']}")
        return
    deliver(cfg, "Подходящих заказов на GmodStore сейчас нет.", dry_run)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="одна проверка и выход")
    ap.add_argument("--dry-run", action="store_true", help="печатать в консоль вместо Telegram")
    ap.add_argument("--test", action="store_true", help="показать решения фильтра, ничего не отправляя")
    ap.add_argument("--ping", action="store_true", help="отправить тестовое сообщение и пример заказа")
    ap.add_argument("--only", nargs="*", help="проверить только эти площадки: " + " ".join(sources.FETCHERS))
    args = ap.parse_args()
    cfg = load_config()

    if args.test:
        cfg["first_run_days"] = cfg["max_age_days"]
        check(cfg, only=args.only, test=True)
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
        failed = check(cfg, args.dry_run, only=args.only)
        if args.once:
            enabled = sum(1 for s, on in cfg["sources"].items() if on and (not args.only or s in args.only))
            # красный значок в GitHub Actions, только если не сработала ни одна площадка
            sys.exit(1 if enabled and failed >= enabled else 0)
        time.sleep(max(1, cfg["check_interval_minutes"]) * 60)


if __name__ == "__main__":
    main()
