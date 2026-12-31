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
TOTAL = int(os.getenv("TOTAL", "20000"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "4"))
PORT = int(os.getenv("PORT", "10000"))  # Render сам подставит порт
# ==============================

console = Console()

COLOR_MAP = {
    "#d62828": "красный", "#dc2626": "красный", "#ef4444": "красный", "#b91c1c": "красный",
    "#16a34a": "зелёный", "#22c55e": "зелёный", "#15803d": "зелёный",
    "#2563eb": "синий", "#3b82f6": "синий", "#1d4ed8": "синий",
    "#eab308": "жёлтый", "#facc15": "жёлтый", "#ca8a04": "жёлтый",
    "#9333ea": "фиолетовый", "#a855f7": "фиолетовый",
    "#ea580c": "оранжевый", "#f97316": "оранжевый",
    "#000000": "чёрный", "#111827": "чёрный", "#1f2937": "чёрный",
    "#ffffff": "белый", "#f8fafc": "белый",
}

# ---------- Health Server ----------
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, format, *args):
        # отключаем спам в логи
        pass


def start_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    console.print(f"[cyan]Health server started on port {PORT}[/]")


# ---------- API ----------
def api(path: str, body: dict | None = None) -> dict:
    url = f"{BASE}/{path}"
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "x-init-data": INIT_DATA,
        "origin": "https://captchacash.top",
    }
    data = body or {}

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.post(url, json=data, headers=headers, timeout=15)
            res = r.json()
            if "error" in res and "быстро" in str(res.get("error", "")).lower():
                time.sleep(SLEEP_BEFORE_SOLVE * attempt)
                continue
            return res
        except Exception as e:
            if attempt == MAX_RETRIES:
                raise
            time.sleep(1.5 * attempt)
    return {}


# ---------- Парсинг SVG ----------
def parse_items(svg: str):
    try:
        root = ET.fromstring(svg)
    except Exception:
        return []

    items = []
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower()
        text = (el.text or "").strip()
        fill = el.get("fill", "").lower()
        color = COLOR_MAP.get(fill, fill)

        if tag == "text" and text:
            items.append({"type": "text", "value": text, "color": color})
        elif tag in ("circle", "ellipse"):
            items.append({"type": "shape", "value": "круг", "color": color})
        elif tag == "rect":
            items.append({"type": "shape", "value": "квадрат", "color": color})
        elif tag == "polygon":
            points = el.get("points", "")
            if points.count(",") >= 5:
                items.append({"type": "shape", "value": "треугольник", "color": color})
            else:
                items.append({"type": "shape", "value": "многоугольник", "color": color})
    return items


# ---------- Решение ----------
def solve(task: dict) -> str | None:
    prompt = task.get("prompt", "").lower()
    svg = task.get("svg", "")
    items = parse_items(svg)

    # Математика
    if "решите пример" in prompt or "решите" in prompt:
        expr = re.search(r"(\d+)\s*([+\-*/])\s*(\d+)", prompt)
        if expr:
            a, op, b = expr.groups()
            try:
                return str(int(eval(f"{a}{op}{b}")))
            except Exception:
                return None

    # Цвет
    for color_name in ["красные", "зелёные", "синие", "жёлтые", "фиолетовые", "оранжевые", "чёрные", "белые"]:
        if color_name in prompt:
            target = color_name.replace("ые", "ый").replace("ие", "ий")
            result = "".join(
                i["value"] for i in items
                if i["type"] == "text" and target in i.get("color", "")
            )
            return result or None

    # Фигуры
    if "треугольников" in prompt or "треугольник" in prompt:
        result = "".join(i["value"] for i in items if i["type"] == "shape" and "треуголь" in i["value"])
        return result or None
    if "круг" in prompt:
        result = "".join(i["value"] for i in items if i["type"] == "shape" and "круг" in i["value"])
        return result or None

    # Просто символы с картинки
    if "символы" in prompt or "картинки" in prompt:
        result = "".join(i["value"] for i in items if i["type"] == "text")
        return result or None

    return None


# ---------- UI ----------
def make_layout(logs, solved, failed, balance, current, elapsed, earned, rate, eta):
    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body"),
        Layout(name="footer", size=3),
    )

    header = Panel(
        f"[bold cyan]CaptchaCash Solver[/]  |  Баланс: [green]{balance:.2f}₽[/]  |  "
        f"Успешно: {solved}  |  Ошибок: {failed}",
        style="bold",
    )
    layout["header"].update(header)

    table = Table(show_header=False, expand=True, box=None)
    for line in list(logs)[-18:]:
        table.add_row(line)
    layout["body"].update(Panel(table, title="Логи", border_style="blue"))

    footer = Text.from_markup(
        f"Скорость: [yellow]{rate:.1f}₽/час[/]  |  "
        f"Заработано: [green]+{earned:.2f}₽[/]  |  "
        f"ETA до {TARGET_RUB}₽: [cyan]{eta}[/]  |  "
        f"Задача: {current}/{TOTAL}"
    )
    layout["footer"].update(Panel(footer, style="dim"))
    return layout


def fmt_time(seconds: float) -> str:
    if seconds <= 0:
        return "—"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}ч {m}м"
    return f"{m}м {s}с"


def add_log(logs: deque, msg: str):
    logs.append(msg)
    while len(logs) > 40:
        logs.popleft()


# ---------- Main ----------
def main():
    if not INIT_DATA:
        console.print("[red]Ошибка: не задан INIT_DATA[/]")
        # Не выходим сразу, чтобы health-check оставался живым
        while True:
            time.sleep(60)

    start_health_server()

    logs = deque(maxlen=40)
    solved = 0
    failed = 0
    start_time = time.time()
    start_balance = None
    balance = 0.0

    console.print("[bold green]Запуск решателя...[/]")

    task = api("new", {})
    if not task or "id" not in task:
        console.print("[red]Не удалось получить первую задачу. Проверь INIT_DATA[/]")
        # Держим процесс живым
        while True:
            time.sleep(30)
            task = api("new", {})
            if task and "id" in task:
                console.print("[green]Задача получена, продолжаем...[/]")
                break
            console.print("[yellow]Повторная попытка получить задачу...[/]")

    with Live(console=console, refresh_per_second=4) as live:
        for current in range(1, TOTAL + 1):
            if not task or "id" not in task:
                task = api("new", {})
                if not task or "id" not in task:
                    time.sleep(2)
                    continue

            prompt = task.get("prompt", "")
            answer = solve(task)

            if answer is None:
                failed += 1
                add_log(logs, f"[red]❌ не смог решить: {prompt[:60]}[/]")
                task = api("new", {})
                continue

            time.sleep(SLEEP_BEFORE_SOLVE)

            res = api("solve", {"id": task["id"], "answer": answer})
            balance = float(res.get("balance", balance))
            if start_balance is None:
                start_balance = balance

            if res.get("ok") or res.get("success") or res.get("correct"):
                solved += 1
                earned_now = float(res.get("reward", 0.02))
                add_log(logs, f"[green]✔ +{earned_now:.2f}₽ | баланс {balance:.2f}₽[/]")
            else:
                failed += 1
                add_log(logs, f"[red]❌ неверно | баланс {balance:.2f}₽[/]")

            elapsed = time.time() - start_time
            earned = balance - (start_balance or balance)
            rate_per_hour = (earned / elapsed * 3600) if elapsed > 5 else 0.0
            eta_str = fmt_time((TARGET_RUB - balance) / rate_per_hour * 3600) if rate_per_hour > 0 else "—"

            live.update(make_layout(
                logs, solved, failed, balance, current,
                elapsed, earned, rate_per_hour, eta_str
            ))

            task = res.get("next") or api("new", {})

    console.print(Panel.fit(
        f"[bold]Готово[/]\n"
        f"Успешно: {solved}  |  Ошибок: {failed}\n"
        f"Баланс: {balance:.2f}₽",
        border_style="green"
    ))


if __name__ == "__main__":
    main()
