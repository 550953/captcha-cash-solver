#!/usr/bin/env python3
"""
CaptchaCash Auto Solver
Безопасная версия для Git + Render Cron
"""

import os
import re
import time
import logging
from xml.etree import ElementTree as ET
from collections import deque

import requests
from dotenv import load_dotenv
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.layout import Layout

load_dotenv()

# ====== НАСТРОЙКИ ИЗ ENV ======
BASE = "https://captchacash.top/api/captcha"
INIT_DATA = os.getenv("INIT_DATA", "").strip()
TARGET_RUB = float(os.getenv("TARGET_RUB", "6900"))
SLEEP_BEFORE_SOLVE = float(os.getenv("SLEEP_BEFORE_SOLVE", "1.3"))
TOTAL = int(os.getenv("TOTAL", "5000"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "4"))
# ==============================

if not INIT_DATA:
    raise SystemExit("Ошибка: переменная окружения INIT_DATA не задана")

COLOR_MAP = {
    "#d62828": "красный", "#dc2626": "красный", "#ef4444": "красный", "#b91c1c": "красный",
    "#1d4ed8": "синий", "#2563eb": "синий", "#3b82f6": "синий", "#1e40af": "синий",
    "#15803d": "зелёный", "#16a34a": "зелёный", "#22c55e": "зелёный", "#166534": "зелёный",
    "#ca8a04": "жёлтый", "#eab308": "жёлтый", "#f59e0b": "жёлтый",
    "#7c3aed": "фиолетовый", "#9333ea": "фиолетовый", "#a855f7": "фиолетовый",
}

console = Console()
LOG_SIZE = 16

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    handlers=[
        logging.FileHandler("solver.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger("solver")

s = requests.Session()
s.headers.update({
    "x-init-data": INIT_DATA,
    "origin": "https://captchacash.top",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
})


def api(path: str, body: dict) -> dict:
    r = s.post(f"{BASE}/{path}", json=body, timeout=20)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def parse_items(svg: str) -> list[dict]:
    svg = re.sub(r'\sxmlns="[^"]+"', "", svg)
    root = ET.fromstring(svg)
    items = []

    for g in root.findall(".//g"):
        text_el = g.find("text")
        if text_el is None or not (text_el.text or "").strip():
            continue
        char = text_el.text.strip()
        x = float(text_el.get("x", 0))
        shape = None
        if g.find("circle") is not None:
            shape = "круг"
        elif g.find("rect") is not None:
            shape = "квадрат"
        elif g.find("polygon") is not None or g.find("path") is not None:
            shape = "треугольник"
        fill = (text_el.get("fill") or "").lower()
        color = COLOR_MAP.get(fill, fill)
        items.append({"char": char, "x": x, "color": color, "shape": shape})

    if items:
        items.sort(key=lambda i: i["x"])
        return items

    for t in root.findall(".//text"):
        if not (t.text or "").strip():
            continue
        char = t.text.strip()
        x = float(t.get("x", 0))
        fill = (t.get("fill") or "").lower()
        color = COLOR_MAP.get(fill, fill)
        items.append({"char": char, "x": x, "color": color, "shape": None})

    items.sort(key=lambda i: i["x"])
    return items


def solve(task: dict) -> str | None:
    typ = task.get("type", "")
    prompt = (task.get("prompt") or "").lower()
    items = parse_items(task["svg"])
    if not items:
        return None

    if typ == "math" or "решите" in prompt or "пример" in prompt:
        expr = "".join(i["char"] for i in items)
        if "=" in expr:
            expr = expr.split("=")[0]
        expr = expr.replace("×", "*").replace("÷", "/").replace("−", "-")
        try:
            if re.fullmatch(r"[\d\+\-\*/\.\(\)\s]+", expr):
                return str(int(eval(expr)))
        except Exception:
            return None

    color_checks = [
        ("красн", "красн"),
        ("син", "син"),
        ("зелён", "зелён"),
        ("зелен", "зелен"),
        ("жёлт", "жёлт"),
        ("желт", "желт"),
        ("фиолет", "фиолет"),
    ]
    for key, color_part in color_checks:
        if key in prompt:
            return "".join(i["char"] for i in items if color_part in (i["color"] or ""))

    if "круг" in prompt:
        return "".join(i["char"] for i in items if i["shape"] == "круг")
    if "квадрат" in prompt or "прямоуг" in prompt:
        return "".join(i["char"] for i in items if i["shape"] == "квадрат")
    if "треугольн" in prompt:
        return "".join(i["char"] for i in items if i["shape"] == "треугольник")

    return "".join(i["char"] for i in items)


def fmt_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f} сек"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}ч {m}м"
    return f"{m}м {s}с"


def make_layout(logs, solved, failed, balance, elapsed, earned, rate_per_hour, eta_str):
    layout = Layout()

    log_text = Text()
    for line in logs:
        log_text.append(line + "\n")
    history = Panel(log_text, title="История", border_style="cyan", height=LOG_SIZE + 2)

    table = Table(show_header=True, expand=True, box=None)
    table.add_column("Успешно", style="green", justify="center")
    table.add_column("Ошибок", style="red", justify="center")
    table.add_column("Баланс", style="yellow", justify="center")
    table.add_column("Заработано", style="cyan", justify="center")
    table.add_column("Время", style="white", justify="center")
    table.add_column("Скорость", style="magenta", justify="center")
    table.add_column(f"До {TARGET_RUB:.0f}₽", style="bold yellow", justify="center")

    table.add_row(
        str(solved),
        str(failed),
        f"{balance:.2f}₽",
        f"+{earned:.2f}₽",
        fmt_time(elapsed),
        f"{rate_per_hour:.1f}₽/ч",
        eta_str
    )

    stats = Panel(table, title="Статистика", border_style="green")

    layout.split_column(
        Layout(history, name="history"),
        Layout(stats, name="stats", size=6),
    )
    return layout


def main():
    logs = deque(maxlen=LOG_SIZE)
    solved = failed = 0
    balance = 0.0
    start_balance = None
    start_time = time.time()

    def add_log(msg: str):
        logs.append(msg)
        log.info(msg)

    with Live(console=console, refresh_per_second=6) as live:
        try:
            task = api("new", {})
        except Exception as e:
            add_log(f"[red]Не удалось получить первую капчу: {e}[/]")
            return

        for i in range(1, TOTAL + 1):
            ans = solve(task)
            typ = task.get("type", "?")
            prompt = task.get("prompt", "")

            add_log(f"[{i}/{TOTAL}] {typ:6} | {prompt} → {ans!r}")

            if not ans:
                add_log("  ⚠ не смог решить")
                try:
                    task = api("new", {})
                except Exception:
                    break
                continue

            time.sleep(SLEEP_BEFORE_SOLVE)

            success = False
            res = None
            for attempt in range(MAX_RETRIES):
                try:
                    res = api("solve", {"id": task["id"], "answer": ans, "auto": False})
                    success = True
                    break
                except RuntimeError as e:
                    err = str(e)
                    if "Слишком быстро" in err or "400" in err:
                        wait = 2.0 + attempt * 0.9
                        add_log(f"  [yellow]Слишком быстро → жду {wait:.1f}с (попытка {attempt+1})[/]")
                        time.sleep(wait)
                        continue
                    else:
                        add_log(f"  [red]ошибка: {e}[/]")
                        break

            if not success or res is None:
                try:
                    task = api("new", {})
                except Exception:
                    break
                continue

            if res.get("correct"):
                solved += 1
                reward = res.get("reward", 0) / 100
                balance = res.get("balance", 0) / 100
                if start_balance is None:
                    start_balance = balance - reward
                add_log(f"  [green]✅ +{reward:.2f}₽ | баланс {balance:.2f}₽[/]")
            else:
                failed += 1
                balance = res.get("balance", 0) / 100
                add_log(f"  [red]❌ неверно | баланс {balance:.2f}₽[/]")

            elapsed = time.time() - start_time
            earned = balance - (start_balance or balance)
            rate_per_hour = (earned / elapsed * 3600) if elapsed > 5 else 0.0

            if rate_per_hour > 0:
                need = max(0, TARGET_RUB - balance)
                eta_str = fmt_time(need / rate_per_hour * 3600)
            else:
                eta_str = "—"

            live.update(make_layout(
                logs, solved, failed, balance,
                elapsed, earned, rate_per_hour, eta_str
            ))

            task = res.get("next") or api("new", {})

    elapsed = time.time() - start_time
    earned = balance - (start_balance or balance)
    rate = (earned / elapsed * 3600) if elapsed > 0 else 0

    summary = (
        f"Готово\n"
        f"Успешно: {solved}  |  Ошибок: {failed}\n"
        f"Баланс: {balance:.2f}₽  |  Заработано: +{earned:.2f}₽\n"
        f"Время: {fmt_time(elapsed)}\n"
        f"Скорость: {rate:.1f}₽/час"
    )
    console.print(Panel.fit(summary, border_style="green"))
    log.info(summary)


if __name__ == "__main__":
    main()
