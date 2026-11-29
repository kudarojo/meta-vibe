"""
Автоматическое обновление data/meta_data.json для Overwatch & Apex Legends Meta Hub.
Использует Gemini API с Google Search Grounding.
Перезаписывает data/meta_data.json и автоматически удаляет старые временные/резервные файлы.
"""
import glob
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "meta_data.json"


def cleanup_old_files() -> None:
    """Автоматически удаляет любые старые бэкапы и временные JSON-файлы в папке data/."""
    patterns = [
        str(ROOT / "data" / "*.tmp"),
        str(ROOT / "data" / "*.bak"),
        str(ROOT / "data" / "old_*.json"),
        str(ROOT / "data" / "meta_data_*.json"),
    ]
    for pattern in patterns:
        for old_path in glob.glob(pattern):
            try:
                os.remove(old_path)
                print(f"[cleanup] Удален старый файл: {old_path}")
            except OSError as exc:
                print(f"[cleanup] Не удалось удалить {old_path}: {exc}")


def validate_game_payload(game_key: str, payload: dict) -> None:
    if not isinstance(payload, dict):
        raise ValueError(f"{game_key}: ожидался объект")
    heroes = payload.get("heroes")
    maps = payload.get("maps")
    if not isinstance(heroes, list) or len(heroes) < 20:
        raise ValueError(f"{game_key}: некорректный массив heroes ({len(heroes) if isinstance(heroes, list) else 'none'})")
    if not isinstance(maps, list) or len(maps) < 3:
        raise ValueError(f"{game_key}: некорректный массив maps")
    for h in heroes:
        for req in ("id", "name", "role", "pr", "wr", "tiers"):
            if req not in h:
                raise ValueError(f"{game_key}: у {h.get('name')} отсутствует поле {req}")


def fetch_game_update(client: genai.Client, game_key: str, current_data: dict) -> dict:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if game_key == "ow":
        prompt = f"""
Сегодня {today}. Используя Google Search, обнови актуальные данные по мете Overwatch (текущий сезон):
1. Проверь свежую статистику Counterwatch (counterwatch.gg/stats/overwatch/tier-list и /maps): Win Rate, Pick Rate, K/10, D/10, A/10, тиры S-F и популярность карт.
2. Проверь актуальные тир-листы популярных сайтов: Mobalytics (mobalytics.gg/overwatch/tier-lists/standard), Counterwatch Live (counterwatch.gg/stats/overwatch/tier-list), OWTICS.GG (owtics.gg/en-US/hero) и официальную статистику Blizzard (overwatch.blizzard.com/ru-ru/rates/?input=PC&map=all-maps&region=Europe&role=All&rq=0&tier=All).
3. Проверь актуальные Minor и Major перки героев по owperks.com/en с русскими (nameRu) и английскими (name) названиями.

Возьми текущую структуру JSON ниже и верни ТОЛЬКО валидный JSON-объект (без markdown-разметки ```json) с обновленными значениями `seasonLabel`, `sourcesMeta`, `heroes`, `maps`, `perks`. Сохрани все ключи схемы без изменений.

Текущий JSON (OW):
{json.dumps(current_data, ensure_ascii=False)}
"""
    else:
        prompt = f"""
Сегодня {today}. Используя Google Search, обнови актуальные данные по мете Apex Legends (текущий сезон):
1. Проверь свежие пикрейты на Apex Legends Status (apexlegendsstatus.com/game-stats/legends-pick-rates) и статистику Predator Top-100 (pick rate, win rate).
2. Проверь свежие тир-листы и статистику на ApexRanked (apexranked.com/?platform=PC и apexranked.com/meta) и Apex Legends Status (apexlegendsstatus.com).
3. Проверь текущую Ranked-ротацию и список всех 6 карт режима Battle Royale (https://apexlegendsstatus.com/algs/map-analytics) и лучшие перки синего/фиолетового щита по https://apexperks.com/en для всех 28 легенд с русскими (nameRu) и английскими (name) названиями.

Возьми текущую структуру JSON ниже и верни ТОЛЬКО валидный JSON-объект (без markdown-разметки ```json) с обновленными значениями `seasonLabel`, `sourcesMeta`, `heroes`, `maps`, `perks`. Сохрани все ключи схемы без изменений.

Текущий JSON (Apex):
{json.dumps(current_data, ensure_ascii=False)}
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.2,
        ),
    )
    text = (response.text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text[:-3].strip()
    parsed = json.loads(text)
    validate_game_payload(game_key, parsed)
    return parsed


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("Ошибка: не задана переменная окружения GEMINI_API_KEY", file=sys.stderr)
        return 1

    current = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    client = genai.Client(api_key=api_key)

    updated = {
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ow": current["ow"],
        "apex": current["apex"],
    }

    for key in ("ow", "apex"):
        try:
            print(f"[update] Обновляю данные для {key.upper()}...")
            updated[key] = fetch_game_update(client, key, current[key])
            print(f"[update] {key.upper()} успешно обновлен!")
        except Exception as exc:
            print(f"[warn] Не удалось обновить {key.upper()}, оставлена предыдущая рабочая версия: {exc}")

    # Атомарная перезапись основного файла и удаление старых временных файлов
    tmp_file = DATA_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_file, DATA_FILE)
    cleanup_old_files()
    print(f"[done] Файл {DATA_FILE} обновлен, старые файлы очищены.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
