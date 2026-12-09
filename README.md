# Бот заказов на программирование → Telegram

Каждые ~5 минут проверяет площадки, оставляет только заказы на программирование,
переводит английские на русский и присылает в Telegram: площадку, название (+ перевод),
бюджет, число откликов, категорию, дату, описание и ссылку.

| Площадка | Что берём | Фильтр |
|---|---|---|
| **GmodStore** — Jobs | все заказы | только код (Lua/GLua, HUD, Helix, аддоны, веб…), без карт/моделей/арта |
| **FiveM** — форум Cfx.re, Server Bazaar | темы | только «ищем разработчика» с оплатой; без «[FOR HIRE]» и рекламы серверов |
| **RedM** — форум Cfx.re, Server Bazaar | темы | так же |
| **Roblox DevForum** — Recruitment | темы | только скриптеры/программисты с оплатой; без волонтёров, тестеров, артистов |
| **Kwork** — Разработка и IT | все проекты | всё программирование (`ru_boards_filter`) |
| **FL.ru** — Программирование (RSS) | все проекты | всё программирование (`ru_boards_filter`) |

Не подключены: **BuiltByBit** и **Codefling** — закрыты защитой Cloudflare от ботов;
**Habr Freelance** — закрылся.

## Файлы

- `gmodstore_jobs.py` — запуск, отправка в Telegram, перевод
- `sources.py` — загрузка заказов с площадок
- `filters.py` — фильтры «это программирование?» (ключевые слова можно править)
- `config.json` — настройки
- `.github/workflows/check-jobs.yml` — запуск на GitHub Actions

## GitHub Actions (работа без компьютера)

1. Репозиторий **публичный** (для публичных Actions бесплатны без лимита).
2. Settings → Secrets and variables → Actions: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
3. Actions → «GmodStore jobs -> Telegram» → Run workflow (галочка — тестовое сообщение).

Красный значок у запуска = не сработала ни одна площадка. Если сломалась одна — это видно в логе
(`[kwork] ОШИБКА: ...`), остальные продолжают работать.

## Параметры config.json

| Поле | Что делает |
|---|---|
| `sources` | включить/выключить площадки (`true` / `false`) |
| `ru_boards_filter` | Kwork/FL: `"all"` — всё программирование, `"games"` — только игровое |
| `first_run_days` | при подключении площадки прислать заказы не старше N дней |
| `max_age_days` | никогда не присылать заказы старше N дней |
| `max_per_run` | не больше N сообщений с одной площадки за проверку |
| `min_score` | строгость фильтра GmodStore |
| `pages_to_scan`, `kwork_pages` | сколько страниц смотреть на GmodStore / Kwork |
| `translate_to` | язык перевода |

## Локальный запуск

```
python gmodstore_jobs.py                  # постоянно, раз в check_interval_minutes
python gmodstore_jobs.py --once --dry-run # одна проверка, вывод в консоль
python gmodstore_jobs.py --test           # что фильтр пропустил/отсеял и почему
python gmodstore_jobs.py --test --only kwork fl
python gmodstore_jobs.py --ping           # тестовое сообщение
```

Чтобы заново получить заказы площадки, удалите её из `seen_jobs.json`.
