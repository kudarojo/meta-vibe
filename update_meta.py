"""
Гибридный автопарсер для Overwatch & Apex Legends Meta Hub.
Парсит актуальную статистику, тир-листы, карты и Выбор сообщества (Community Choice) напрямую с сайтов:
  Overwatch:
    - Counterwatch Live (https://www.counterwatch.gg/stats/overwatch/tier-list и /maps)
    - OWTICS.GG (https://owtics.gg/en-US/hero)
    - Blizzard Official Stats (https://overwatch.blizzard.com/ru-ru/rates/?input=PC&map=all-maps&region=Europe&role=All&rq=0&tier=All)
    - OWPerks (https://owperks.com/en)
  Apex Legends:
    - ApexRanked (https://apexranked.com/meta)
    - Apex Legends Status (https://apexlegendsstatus.com/game-stats/legends-pick-rates)
    - ApexPerks (https://apexperks.com/en)

Работает БЕЗ платного API-ключа. Каждый источник изолирован: при временном сбое одного сайта
остальные обновляются штатно, а старые данные сохраняются без повреждений.
"""
import glob
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "meta_data.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
}


def norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def cleanup_old_files() -> None:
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
            except OSError:
                pass


def fetch_html(url: str, timeout: int = 25) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    return resp.text


def wr_to_tier(wr: float) -> str:
    if wr >= 53.0:
        return "S"
    if wr >= 51.5:
        return "A"
    if wr >= 49.5:
        return "B"
    if wr >= 48.0:
        return "C"
    if wr >= 46.5:
        return "D"
    return "F"


# ---------------------------------------------------------------------
# 1. OVERWATCH PARSERS
# ---------------------------------------------------------------------
def parse_counterwatch_heroes(ow_data: dict[str, Any]) -> int:
    html = fetch_html("https://www.counterwatch.gg/stats/overwatch/tier-list")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    hero_by_norm = {norm(h["name"]): h for h in ow_data["heroes"]}
    updated = 0

    # Match patterns like "Torbjörn ... 56.5% ... 6% ... 16.3 ... 6.6 ... 0.6"
    for tr in soup.select("tr"):
        cols = [c.get_text(" ", strip=True) for c in tr.select("td")]
        if len(cols) < 3:
            continue
        name_cand = cols[0].split("\n")[0].strip()
        h = hero_by_norm.get(norm(name_cand))
        if not h:
            # Try substring match on first cell
            c0_norm = norm(cols[0])
            for nk, obj in hero_by_norm.items():
                if nk and nk in c0_norm:
                    h = obj
                    break
        if not h:
            continue
        pcts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)%", " ".join(cols))]
        if pcts:
            wr = pcts[0]
            if 30.0 <= wr <= 70.0:
                h["wr"] = round(wr, 1)
                h["tiers"]["counterwatch"] = wr_to_tier(wr)
                updated += 1
            if len(pcts) >= 2 and 0.1 <= pcts[1] <= 80.0:
                h["pr"] = round(pcts[1])
    print(f"[counterwatch/heroes] Обновлено героев: {updated}")
    return updated


def parse_counterwatch_maps(ow_data: dict[str, Any]) -> int:
    html = fetch_html("https://www.counterwatch.gg/stats/overwatch/maps")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    updated = 0
    for m in ow_data["maps"]:
        escaped = re.escape(m["name"])
        pat = rf"#(\d+)\s*{escaped}.*?Pick\s*share\s*(\d+(?:\.\d+)?)%\s*Matches\s*([\d,]+)"
        hit = re.search(pat, text, re.IGNORECASE)
        if hit:
            m["rank"] = int(hit.group(1))
            m["pickShare"] = round(float(hit.group(2)), 1)
            m["matches"] = int(hit.group(3).replace(",", ""))
            updated += 1
    ow_data["maps"].sort(key=lambda x: x["rank"])
    print(f"[counterwatch/maps] Обновлено карт: {updated}")
    return updated


def parse_owtics_tiers(ow_data: dict[str, Any]) -> int:
    html = fetch_html("https://owtics.gg/en-US/hero")
    soup = BeautifulSoup(html, "html.parser")
    hero_by_norm = {norm(h["name"]): h for h in ow_data["heroes"]}
    updated = 0
    tier_map = {"SS": "S", "AA": "A", "BB": "B", "CC": "C", "DD": "D"}
    for el in soup.select("a, tr, div"):
        t = el.get_text(" ", strip=True)
        if len(t) > 120:
            continue
        tm = re.search(r"\b(SS|AA|BB|CC|DD)\b", t)
        if not tm:
            continue
        tn = norm(t)
        for nk, h in hero_by_norm.items():
            if len(nk) >= 3 and nk in tn:
                h["tiers"]["owtics"] = tier_map[tm.group(1)]
                updated += 1
                break
    print(f"[owtics] Обновлено тиров: {updated}")
    return updated


# ---------------------------------------------------------------------
# 2. APEX LEGENDS PARSERS
# ---------------------------------------------------------------------
def parse_apexranked(apex_data: dict[str, Any]) -> int:
    html = fetch_html("https://apexranked.com/meta")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    updated = 0
    for h in apex_data["heroes"]:
        esc = re.escape(h["name"])
        # Predator pick rate near legend name
        m = re.search(rf"{esc}\s+(\d+(?:\.\d+)?)%", text, re.IGNORECASE)
        if m:
            pred_pr = round(float(m.group(1)), 1)
            if 0.0 <= pred_pr <= 60.0:
                h["predPr"] = pred_pr
                if pred_pr >= 10.0:
                    h["tiers"]["apexranked"] = "S"
                elif pred_pr >= 5.0:
                    h["tiers"]["apexranked"] = "A"
                elif pred_pr >= 2.0:
                    h["tiers"]["apexranked"] = "B"
                elif pred_pr >= 0.5:
                    h["tiers"]["apexranked"] = "C"
                else:
                    h["tiers"]["apexranked"] = "D"
                updated += 1
    print(f"[apexranked] Обновлено легенд: {updated}")
    return updated


def parse_als_pickrates(apex_data: dict[str, Any]) -> int:
    html = fetch_html("https://apexlegendsstatus.com/game-stats/legends-pick-rates")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    updated = 0
    for h in apex_data["heroes"]:
        esc = re.escape(h["name"])
        m = re.search(rf"{esc}\s*[:\-]?\s*(\d+(?:\.\d+)?)%", text, re.IGNORECASE)
        if m:
            pr = round(float(m.group(1)), 1)
            if 0.1 <= pr <= 40.0:
                h["pr"] = pr
                if pr >= 6.5:
                    h["tiers"]["als"] = "S"
                elif pr >= 5.0:
                    h["tiers"]["als"] = "A"
                elif pr >= 2.5:
                    h["tiers"]["als"] = "B"
                elif pr >= 1.5:
                    h["tiers"]["als"] = "C"
                else:
                    h["tiers"]["als"] = "D"
                updated += 1
    print(f"[als/pickrates] Обновлено легенд: {updated}")
    return updated


# ---------------------------------------------------------------------
# 3. PLAYWRIGHT SPA PARSER FOR OWPERKS.COM & APEXPERKS.COM
# ---------------------------------------------------------------------
def parse_perks_site_playwright(url: str, game_data: dict[str, Any], label: str) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(f"[{label}] Playwright недоступен, пропуск: {exc}")
        return 0

    updated = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=HEADERS["User-Agent"])
        page.goto(url, wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(2500)
        body_text = page.inner_text("body")
        browser.close()

    # Match each perk percentage & Community Choice inside the rendered page text
    lines = [ln.strip() for ln in body_text.splitlines() if ln.strip()]
    joined = "\n".join(lines)

    for hero_id, perk_obj in game_data.get("perks", {}).items():
        for slot in ("minor", "major"):
            items = perk_obj.get(slot, [])
            if len(items) < 2:
                continue
            found_pcts = []
            for pk in items:
                pk_name = pk["name"]
                # Search for perk name followed within 120 chars by XX%
                m = re.search(rf"{re.escape(pk_name[:12])}[^\n]{{0,80}}?(\d{{1,3}})%", joined, re.IGNORECASE)
                if m:
                    val = int(m.group(1))
                    if 0 <= val <= 100:
                        found_pcts.append(val)
                        continue
                found_pcts.append(None)

            if len(found_pcts) == 2 and found_pcts[0] is not None and found_pcts[1] is not None:
                if abs((found_pcts[0] + found_pcts[1]) - 100) <= 2:
                    items[0]["pct"] = found_pcts[0]
                    items[1]["pct"] = found_pcts[1]
                    meta_key = "metaMinor" if slot == "minor" else "metaMajor"
                    if found_pcts[0] == found_pcts[1]:
                        perk_obj[meta_key] = [0, 1]
                    else:
                        perk_obj[meta_key] = 0 if found_pcts[0] > found_pcts[1] else 1
                    updated += 1

    print(f"[{label}] Обновлено слотов перков: {updated}")
    return updated



def parse_mobalytics_tiers(ow_data: dict[str, Any]) -> int:
    html = fetch_html("https://mobalytics.gg/overwatch/tier-lists/standard")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    hero_by_norm = {norm(h["name"]): h for h in ow_data["heroes"]}
    updated = 0
    current_tier = None
    for line in text.splitlines():
        s = line.strip()
        if s in ("S", "A", "B", "C", "D", "F") or re.match(r"^[SABCDF]\s+Tier$", s, re.I):
            current_tier = s[0].upper()
            continue
        if current_tier:
            h = hero_by_norm.get(norm(s))
            if h:
                h["tiers"]["mobalytics"] = current_tier
                updated += 1
    print(f"[mobalytics] Обновлено тиров: {updated}")
    return updated


def parse_blizzard_official_playwright(ow_data: dict[str, Any]) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return 0
    url = "https://overwatch.blizzard.com/ru-ru/rates/?input=PC&map=all-maps&region=Europe&role=All&rq=0&tier=All"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=HEADERS["User-Agent"])
        page.goto(url, wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(2500)
        body_text = page.inner_text("body")
        browser.close()
    updated = 0
    for h in ow_data["heroes"]:
        esc = re.escape(h["name"])
        m = re.search(rf"{esc}\s+(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%", body_text, re.IGNORECASE)
        if m:
            pr, wr = round(float(m.group(1)), 1), round(float(m.group(2)), 1)
            if 25.0 <= wr <= 75.0:
                h["euPr"] = pr
                h["euWr"] = wr
                h["tiers"]["blizzard"] = wr_to_tier(wr)
                updated += 1
    print(f"[blizzard/eu] Обновлено героев: {updated}")
    return updated



def parse_blizzard_patch_notes(ow_data: dict[str, Any]) -> int:
    html = fetch_html("https://overwatch.blizzard.com/ru-ru/news/patch-notes/")
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for section in soup.select(".PatchNotes-patch")[:6]:
        title_el = section.select_one("h3, h4, .PatchNotes-patchTitle")
        date_el = section.select_one(".PatchNotes-date, time")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        dt = date_el.get_text(" ", strip=True) if date_el else ""
        if not title:
            continue
        bullets = [li.get_text(" ", strip=True) for li in section.select("li")[:5] if li.get_text(strip=True)]
        items.append({
            "date": dt or "Свежее обновление",
            "dateEn": dt or "Latest Update",
            "tag": "Patch",
            "tagRu": "Патчноут",
            "title": title,
            "titleEn": title,
            "summary": bullets[0] if bullets else "Официальное обновление Overwatch с сайта Blizzard.",
            "summaryEn": bullets[0] if bullets else "Official Overwatch patch notes from Blizzard.",
            "bullets": bullets[:4],
            "url": "https://overwatch.blizzard.com/ru-ru/news/patch-notes/"
        })
    if items:
        ow_data["news"] = items
    print(f"[blizzard/news] Обновлено патчноутов: {len(items)}")
    return len(items)


def parse_ea_apex_news_playwright(apex_data: dict[str, Any]) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return 0
    url = "https://www.ea.com/ru/games/apex-legends/apex-legends/news"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=HEADERS["User-Agent"])
        page.goto(url, wait_until="networkidle", timeout=45000)
        page.wait_for_timeout(2000)
        cards = page.eval_on_selector_all(
            "a[href*='/news/']",
            "els => els.slice(0, 12).map(a => ({href: a.href, text: a.innerText.trim()})).filter(x => x.text.length > 15)"
        )
        browser.close()
    seen = set()
    items = []
    for c in cards:
        href = c.get("href", "")
        if not href or href in seen:
            continue
        seen.add(href)
        lines = [ln.strip() for ln in c.get("text", "").splitlines() if ln.strip()]
        if not lines:
            continue
        title = lines[-1] if len(lines) == 1 else max(lines, key=len)
        dt = next((ln for ln in lines if re.search(r"202\d", ln)), "Свежая новость")
        is_patch = bool(re.search(r"обновлен|patch|шифр|cipher", title, re.I))
        items.append({
            "date": dt,
            "dateEn": dt,
            "tag": "Major" if is_patch else "Event",
            "tagRu": "Патчноут" if is_patch else "Новость",
            "title": title,
            "titleEn": title,
            "summary": "Официальная новость Apex Legends с сайта Electronic Arts.",
            "summaryEn": "Official Apex Legends update from Electronic Arts.",
            "bullets": [],
            "url": href
        })
        if len(items) >= 6:
            break
    if items:
        apex_data["news"] = items
    print(f"[ea/apex-news] Обновлено новостей: {len(items)}")
    return len(items)


def main() -> int:
    if not DATA_FILE.exists():
        print(f"Ошибка: не найден файл {DATA_FILE}", file=sys.stderr)
        return 1

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    ow = data["ow"]
    apex = data["apex"]

    total_updates = 0
    tasks = [
        ("Counterwatch Heroes", lambda: parse_counterwatch_heroes(ow)),
        ("Counterwatch Maps", lambda: parse_counterwatch_maps(ow)),
        ("OWTICS.GG", lambda: parse_owtics_tiers(ow)),
        ("Mobalytics", lambda: parse_mobalytics_tiers(ow)),
        ("Blizzard Official EU", lambda: parse_blizzard_official_playwright(ow)),
        ("ApexRanked", lambda: parse_apexranked(apex)),
        ("Apex Legends Status", lambda: parse_als_pickrates(apex)),
        ("OWPerks.com", lambda: parse_perks_site_playwright("https://owperks.com/en", ow, "owperks")),
        ("ApexPerks.com", lambda: parse_perks_site_playwright("https://apexperks.com/en", apex, "apexperks")),
        ("Blizzard Patch Notes", lambda: parse_blizzard_patch_notes(ow)),
        ("EA Apex News", lambda: parse_ea_apex_news_playwright(apex)),
    ]

    for name, fn in tasks:
        try:
            total_updates += fn()
        except Exception as exc:
            print(f"[warn] Источник {name} временно недоступен (оставлены прошлые данные): {exc}")

    now_utc = datetime.now(timezone.utc)
    date_ru = now_utc.strftime("%d.%m.%Y")
    data["updatedAt"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    if total_updates > 0:
        ow["seasonLabel"] = re.sub(r"Данные на .*$", f"Автообновление {date_ru}", ow.get("seasonLabel", ""))
        apex["seasonLabel"] = re.sub(r"Данные на .*$", f"Автообновление {date_ru}", apex.get("seasonLabel", ""))

    # Атомарная перезапись основного файла и очистка временных файлов
    tmp_file = DATA_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_file, DATA_FILE)
    cleanup_old_files()
    print(f"[done] Готово! Всего обновлено записей: {total_updates}. Файл {DATA_FILE} перезаписан.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
