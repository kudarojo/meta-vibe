# META VIBE — Ежедневное автообновление (GitHub Pages + GitHub Actions)

Полностью бесплатная ежедневная автоматизация для сайта **META VIBE** (**Overwatch** и **Apex Legends**) — **без платных API-ключей**.

## Что обновляется автоматически каждый день
Скрипт `scripts/update_meta.py` запускается по расписанию каждый день в **12:00 UTC (15:00 по МСК)** и собирает свежие данные с 11 источников:
- **Overwatch**: Counterwatch Live (герои и карты), OWTICS.GG, Mobalytics, официальная статистика Blizzard EU PC, OWPerks (выбор сообщества) и патчноуты Blizzard RU.
- **Apex Legends**: ApexRanked, Apex Legends Status, ApexPerks (выбор сообщества) и новости/патчноуты EA RU.

Все обновления сохраняются в `data/meta_data.json`, а `index.html` автоматически подгружает свежий `data/meta_data.json` при каждом открытии сайта. Если один из внешних сайтов временно недоступен, парсер сохраняет прошлые данные без поломок.

## Как включить ежедневную автоматизацию на GitHub (3 шага)

1. **Загрузи все файлы из архива в репозиторий** (включая скрытую папку `.github/workflows/update-meta.yml`, папку `scripts/`, папку `data/`, `requirements.txt` и `index.html`).
2. **Проверь права GitHub Actions на запись:**
   - Открой репозиторий → **Settings** → **Actions** → **General**.
   - Внизу в разделе **Workflow permissions** выбери **Read and write permissions** → **Save**.
3. **Запусти первую проверку вручную:**
   - Перейди во вкладку **Actions** → **Daily META VIBE Auto-Update** → нажми **Run workflow**.
   - Через 2–3 минуты бот автоматически обновит `data/meta_data.json` и сделает коммит в `main`, после чего GitHub Pages сразу опубликует свежие данные.

Дальше всё будет работать полностью автономно каждый день в 15:00 по МСК.
