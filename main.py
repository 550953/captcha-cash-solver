#!/usr/bin/env python3
"""
CaptchaCash Auto Solver
С поддержкой Health Check для Render
"""

import os
import re
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from xml.etree import ElementTree as ET
from collections import deque

import requests
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.layout import Layout

# ====== НАСТРОЙКИ ИЗ ENV ======
BASE = "https://captchacash.top/api/captcha"
INIT_DATA = os.getenv("INIT_DATA", "").strip()
TARGET_RUB = float(os.getenv("TARGET_RUB", "6900"))
SLEEP_BEFORE_SOLVE = float(os.getenv("SLEEP_BEFORE_SOLVE", "1.2"))
TOTAL = int(os.getenv("TOTAL", "5000"))
PORT = int(os.getenv("PORT", "10000"))
# ==============================

COLOR_MAP = {
    "#d62828": "красный", "#dc2626": "красный", "#ef4444": "красный", "#b91c1c": "красный",
    "#1d4ed8": "синий", "#2563eb": "синий", "#3b82f6": "синий", "#1e40af": "синий",
    "#15803d": "зелёный", "#16a34a": "зелёный", "#22c55e": "зелёный", "#166534": "зелёный",
    "#ca8a04": "жёлтый", "#eab308": "жёлтый", "#f59e0b": "жёлтый",
    "#7c3aed": "фиолетовый", "#9333ea": "фиолетовый", "#a855f7": "фиолетовый",
}

console = Console()
LOG_SIZE = 16

s = requests.Session()
s.headers.update({
    "x-init-data": INIT_DATA,
    "origin": "https://captchacash.top",
    "content-type": "application/json",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
})


# ---------- Health Server ----------
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):
        pass


def start_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    console.print(f"[cyan]Health server started on port {PORT}[/]")


def api(path: str, body: dict) -> dict:
    r = s.post(f"{BASE}/{path}", json=body, timeout=15)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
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

    if "красн" in prompt:
        return "".join(i["char"] for i in items if "красн" in (i["color"] or ""))
    if "син" in prompt:
        return "".join(i["char"] for i in items if "син" in (i["color"] or ""))
    if "зелён" in prompt or "зелен" in prompt:
        return "".join(i["char"] for i in items if "зелён" in (i["color"] or "") or "зелен" in (i["color"] or ""))
    if "жёлт" in prompt or "желт" in prompt:
        return "".join(i["char"] for i in items if "жёлт" in (i["color"] or "") or "желт" in (i["color"] or ""))
    if "фиолет" in prompt:
        return "".join(i["char"] for i in items if "фиолет" in (i["color"] or ""))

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


def make_layout(logs, solved, failed, balance, current, elapsed, earned, rate_per_hour, eta_str):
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
    table.add_column(f"До {TARGET_RUB}₽", style="bold yellow", justify="center")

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


def main(total: int = TOTAL):
    if not INIT_DATA:
        console.print("[red]Ошибка: не задан INIT_DATA[/]")
        while True:
            time.sleep(60)

    start_health_server()

    logs = deque(maxlen=LOG_SIZE)
    solved = failed = 0
    balance = 0.0
    start_balance = None
    current = "запуск..."
    start_time = time.time()

    def add_log(msg: str):
        logs.append(msg)

    console.print("[bold green]Запуск решателя...[/]")

    with Live(console=console, refresh_per_second=8) as live:
        try:
            task = api("new", {})
        except Exception as e:
            add_log(f"[red]Не удалось получить первую капчу: {e}[/]")
            console.print(f"[red]Не удалось получить первую капчу: {e}[/]")
            # Держим процесс живым
            while True:
                time.sleep(30)
                try:
                    task = api("new", {})
                    add_log("[green]Задача получена, продолжаем...[/]")
                    break
                except Exception as e2:
                    add_log(f"[yellow]Повтор: {e2}[/]")
                    live.update(make_layout(logs, solved, failed, balance, current, 0, 0, 0, "—"))

        i = 0
        while i < total:
            i += 1
            ans = solve(task)
            typ = task.get("type", "?")
            prompt = task.get("prompt", "")
            current = f"[{i}/{total}] {typ} → {ans}"

            add_log(f"[{i}/{total}] {typ:6} | {prompt} → {ans!r}")

            if not ans:
                add_log("  ⚠ не смог решить")
                try:
                    task = api("new", {})
                except Exception:
                    break
                continue

            time.sleep(SLEEP_BEFORE_SOLVE)

            # --- умная отправка с повтором при "Слишком быстро" ---
            success = False
            res = None
            for attempt in range(4):
                try:
                    res = api("solve", {"id": task["id"], "answer": ans, "auto": False})
                    success = True
                    break
                except RuntimeError as e:
                    err = str(e)
                    if "Слишком быстро" in err or "400" in err:
                        wait = 2.0 + attempt * 0.8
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

            # --- расчёты ---
            elapsed = time.time() - start_time
            earned = balance - (start_balance or balance)
            rate_per_hour = (earned / elapsed * 3600) if elapsed > 5 else 0.0

            if rate_per_hour > 0:
                need = max(0, TARGET_RUB - balance)
                eta_str = fmt_time(need / rate_per_hour * 3600)
            else:
                eta_str = "—"

            live.update(make_layout(
                logs, solved, failed, balance, current,
                elapsed, earned, rate_per_hour, eta_str
            ))

            task = res.get("next") or api("new", {})

    elapsed = time.time() - start_time
    earned = balance - (start_balance or balance)
    rate = (earned / elapsed * 3600) if elapsed > 0 else 0

    console.print()
    console.print(Panel.fit(
        f"[bold]Готово[/]\n"
        f"Успешно: {solved}  |  Ошибок: {failed}\n"
        f"Баланс: {balance:.2f}₽  |  Заработано: +{earned:.2f}₽\n"
        f"Время: {fmt_time(elapsed)}\n"
        f"Скорость: {rate:.1f}₽/час\n"
        f"Прогноз до {TARGET_RUB}₽: {fmt_time((TARGET_RUB - balance) / rate * 3600) if rate > 0 else '—'}",
        border_style="green"
    ))


if __name__ == "__main__":
    main()
