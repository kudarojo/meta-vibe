# Overwatch & Apex Legends Meta Hub (Автообновление на GitHub Pages)

Готовый сайт с переключением между **Overwatch** и **Apex Legends**, который сам обновляется каждую неделю через **GitHub Actions + Gemini API (с поиском в интернете)** и доступен по обычной ссылке для тебя и друзей.

## Как запустить за 5 минут (бесплатно)

1. **Создай публичный репозиторий на GitHub** (например, `meta-hub`) и загрузи в него все файлы из этого архива (включая скрытую папку `.github/workflows/update-meta.yml`).
2. **Получи бесплатный API-ключ** в Google AI Studio (кнопка *Create API key*).
3. **Добавь ключ в GitHub Secrets:**
   - Открой свой репозиторий → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**.
   - Name: `GEMINI_API_KEY`
   - Secret: вставь свой ключ и сохрани.
4. **Включи GitHub Pages:**
   - Открой **Settings** → **Pages** → **Build and deployment** → Source: **Deploy from a branch** → Branch: `main` (`/ (root)`) → **Save**.
   - Через 1–2 минуты сайт откроется по ссылке `https://<твой-ник>.github.io/meta-hub/` — можешь сразу скидывать ее другу!
5. **Как работает автообновление и очистка старых файлов:**
   - Каждую среду в 12:00 UTC (после вторничных патчей) GitHub Actions сам запускает `scripts/update_meta.py`.
   - Скрипт проверяет свежие данные, валидирует JSON, **перезаписывает `data/meta_data.json` и удаляет все временные/старые файлы**, поэтому мусор в репозитории не копится.
   - Если вышел срочный хотфикс, можно зайти во вкладку **Actions** → **Update Overwatch & Apex Meta** → **Run workflow**, чтобы обновить сайт вручную в один клик.

## Локальный запуск на ПК (по желанию)
```bash
pip install -r requirements.txt
export GEMINI_API_KEY="твой_ключ"   # В Windows PowerShell: $env:GEMINI_API_KEY="твой_ключ"
python scripts/update_meta.py
```
