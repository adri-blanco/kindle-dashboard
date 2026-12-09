#!/usr/bin/env python3
"""Serves /dashboard.png (600×800, greyscale) for the Kindle, in a HUD/terminal style.
Panels: weather (Open-Meteo), countdown, two generic feeds (feed.py, contract in docs/openapi.yaml)
and tasks (SQLite, tasks.py). All settings come from .env (see .env.example).
Usage: python3 dashboard/server.py [port]           -> server (8000 by default)
       python3 dashboard/server.py --once out.png   -> render once (for testing)
At / it serves web/ (the phone's task manager) and the API /api/tasks (GET, POST {"text"}, DELETE /<id>).

Flow: snapshot() gathers all the data (network, clock, files) -> render(snapshot, tema) is pure."""
from __future__ import annotations

import io
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from feed import Feed, Item
from tasks import Task, Tasks

ROOT = Path(__file__).resolve().parent.parent


def load_env(path):
    """KEY=value lines from .env into the environment, never overriding what comes from outside (Docker passes it with env_file)."""
    if path.exists():
        for line in path.read_text().splitlines():
            key, eq, value = line.strip().partition("=")
            if eq and key and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    time.tzset()  # in case .env sets TZ


load_env(ROOT / ".env")
W, H = 600, 800  # Kindle 4
DATA = ROOT / "data"  # content shared with the frontend
TITLE = os.environ.get("TITLE", "CASA//ARCO")
WEATHER_CITY = os.environ.get("WEATHER_CITY", "")  # no city: no weather
# an invalid date fails at startup, better than a wrong countdown on the wall
COUNTDOWN = date.fromisoformat(os.environ["COUNTDOWN_DATE"]) if os.environ.get("COUNTDOWN_DATE") else None
COUNTDOWN_LABEL = os.environ.get("COUNTDOWN_LABEL", "CUENTA ATRÁS")
TASKS = Tasks(DATA / "tasks.db")
WEB = ROOT / "web"  # phone frontend, served at /
STATIC = {".html": "text/html; charset=utf-8", ".webmanifest": "application/manifest+json",
          ".png": "image/png", ".svg": "image/svg+xml"}
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}"
    "&current=temperature_2m,weather_code"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    "&hourly=precipitation,precipitation_probability"
    "&timezone={timezone}&forecast_days=1"
)
WEATHER_TTL = 15 * 60
THEME = os.environ.get("THEME", "light")  # "dark": dark version with a neon glow
# Menlo (Mac) and DejaVu Sans Mono (Raspberry Pi/Debian) are almost the same font
FONTS = {
    "regular": [("/System/Library/Fonts/Menlo.ttc", 0), ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 0)],
    "bold": [("/System/Library/Fonts/Menlo.ttc", 1), ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 0)],
    "italic": [("/System/Library/Fonts/Menlo.ttc", 2),
               ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Oblique.ttf", 0)],
}
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


# ---------- helpers ----------
def font(size, style="regular"):
    for path, idx in FONTS[style]:
        if Path(path).exists():
            return ImageFont.truetype(path, size, index=idx)
    return ImageFont.load_default(size)


def fitted(text, size, maxw, style="regular"):
    """The largest font (≤ size) at which text fits in maxw."""
    while size > 8 and font(size, style).getlength(text) > maxw:
        size -= 2
    return font(size, style)


def wrap(d, text, f, width):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if d.textlength(test, font=f) <= width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def crop_fill(img, w, h):
    """Scales and centre-crops to fill w×h."""
    r = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


# ---------- forecast (Open-Meteo) ----------
@dataclass(frozen=True)
class Forecast:
    temp: int
    description: str
    max: int
    min: int
    rain: int  # the day's highest chance of rain, %
    rain_hours: list  # [(hour "HH:MM", mm, prob)] left today


def describe(code):
    """WMO code -> short text."""
    for codes, text in [((0,), "Despejado"), ((1, 2), "Poco nuboso"), ((3,), "Nublado"),
                        ((45, 48), "Niebla"), (range(51, 58), "Llovizna"),
                        (range(61, 68), "Lluvia"), (range(71, 78), "Nieve"),
                        (range(80, 83), "Chubascos"), (range(95, 100), "Tormenta")]:
        if code in codes:
            return text
    return "—"


def rain_hours(hourly, now):
    """Hours left today with possible rain: (hour, mm, prob). Prob rounded to tens so the image doesn't change for nothing."""
    out = []
    for t, mm, p in zip(hourly["time"], hourly["precipitation"], hourly["precipitation_probability"]):
        mm, p = round(mm or 0, 1), round(p or 0, -1)
        if t[:10] == f"{now:%Y-%m-%d}" and int(t[11:13]) >= now.hour and (mm >= 0.1 or p >= 30):
            out.append((t[11:16], mm, int(p)))
    return out


def parse_forecast(data, now):
    """Open-Meteo JSON -> Forecast. The only place that knows the JSON's shape."""
    cur, day = data["current"], data["daily"]
    return Forecast(round(cur["temperature_2m"]), describe(cur["weather_code"]),
                    round(day["temperature_2m_max"][0]), round(day["temperature_2m_min"][0]),
                    day["precipitation_probability_max"][0] or 0, rain_hours(data["hourly"], now))


_weather = {"at": 0, "data": None, "place": None}


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.load(r)


def weather_url(place):
    """place: the first result of Open-Meteo's geocoding (latitude, longitude, timezone)."""
    return WEATHER_URL.format(latitude=place["latitude"], longitude=place["longitude"],
                              timezone=urllib.parse.quote(place.get("timezone") or "auto", safe=""))


def forecast(now):
    """Cached for WEATHER_TTL; on failure, the last good data (or None). The city is geocoded once."""
    if WEATHER_CITY and time.time() - _weather["at"] > WEATHER_TTL:
        try:
            if not _weather["place"]:
                found = get_json(GEOCODE_URL + urllib.parse.quote(WEATHER_CITY)).get("results")
                if not found:
                    raise ValueError(f"city not found: {WEATHER_CITY}")
                _weather["place"] = found[0]
            _weather["data"] = get_json(weather_url(_weather["place"]))
            _weather["at"] = time.time()
        except Exception as e:
            print("weather unavailable:", e, file=sys.stderr)
    return parse_forecast(_weather["data"], now) if _weather["data"] else None


# ---------- snapshot: everything that gets drawn ----------
@dataclass(frozen=True)
class Snapshot:
    now: datetime
    forecast: Forecast | None
    poster: Item | None  # feed of the big card with an image (CINE by default)
    tasks: list  # Task from Board.shown
    text_card: Item | None  # feed of the text card (TECH by default)
    bat: int | None = None


# no url: the card says there's no data
POSTER = Feed(os.environ.get("POSTER_URL"), os.environ.get("POSTER_TOKEN", ""))
TEXT_FEED = Feed(os.environ.get("TEXT_URL"), os.environ.get("TEXT_TOKEN", ""))
POSTER_LABEL = os.environ.get("POSTER_LABEL", "CINE")
TEXT_LABEL = os.environ.get("TEXT_LABEL", "TECH")


def snapshot(bat=None):
    now = datetime.now()
    return Snapshot(now, forecast(now), POSTER.item(), TASKS.board(now.date(), KINDLE_TASKS).shown, TEXT_FEED.item(), bat)


# ---------- theme (light / dark) ----------
def glow(img, draw_fn, blur=5):
    """Draws draw_fn with a neon glow (on a dark background)."""
    layer = Image.new("L", img.size, 0)
    draw_fn(ImageDraw.Draw(layer))
    halo = layer.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: min(255, int(v * 1.6)))
    img = ImageChops.lighter(img, halo)
    draw_fn(ImageDraw.Draw(img))
    return img


@dataclass(frozen=True)
class Tema:
    """Everything is drawn dark (white on black). Light = no glow, inverted at the end."""
    light: bool

    def halo(self, img, draw_fn):
        if self.light:
            draw_fn(ImageDraw.Draw(img))
            return img
        return glow(img, draw_fn)

    def photo(self, im):  # pre-inverted in light mode: finish() inverts it back = original
        return ImageOps.invert(im) if self.light else im

    def finish(self, img):
        return ImageOps.invert(img) if self.light else img


# ---------- drawing ----------
def chamfer(box, c=14):
    x0, y0, x1, y1 = box
    return [(x0 + c, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1), (x0, y1), (x0, y0 + c)]


def logo(img, x, y, size, ss=4):
    """Pastes the symbol (logo/kindle-dashboard-symbol.svg) in white, antialiased at 4×."""
    k = size * ss / 200  # the panel spans 200 SVG units (28..228)
    arc = [(128 + 36 * math.cos(math.radians(a)), 128 - 36 * math.sin(math.radians(a))) for a in range(0, 181, 10)]
    pts = [(68, 28), (228, 28), (228, 188), (188, 228), (164, 228), *arc, (92, 228), (28, 228), (28, 68)]
    mask = Image.new("L", (size * ss,) * 2, 0)
    ImageDraw.Draw(mask).polygon([((px - 28) * k, (py - 28) * k) for px, py in pts], fill=255)
    img.paste(255, (x, y), mask.resize((size, size), Image.LANCZOS))


def tab(d, x, y, text):
    f = font(13, "bold")
    d.rectangle((x, y, x + d.textlength(text, font=f) + 16, y + 20), fill=255)
    d.text((x + 8, y + 10), text, fill=0, font=f, anchor="lm")


def intensity(mm):  # AEMET thresholds in mm/h
    for limit, name in ((0.1, "POSIBLE"), (2, "DÉBIL"), (15, "MODERADA"), (30, "FUERTE")):
        if mm < limit:
            return name
    return "MUY FUERTE"


def rain_list(d, rows, box):
    """One row per rainy hour: hour, intensity (4 blocks), mm and probability. Only the ones that fit."""
    x0, y0, x1, y1 = box
    if not rows:
        d.text((x0, y0 + 12), "SIN LLUVIA PREVISTA", fill=150, font=font(15), anchor="lm")
        return
    f, fb, step = font(15), font(15, "bold"), 24
    levels = ("POSIBLE", "DÉBIL", "MODERADA", "FUERTE", "MUY FUERTE")
    for i, (h, mm, p) in enumerate(rows[: (y1 - y0) // step]):
        y = y0 + i * step + 12
        name = intensity(mm)
        d.text((x0, y), h, fill=255, font=fb, anchor="lm")
        for b in range(4):
            bx = x0 + 54 + b * 11
            box_ = (bx, y - 6, bx + 7, y + 6)
            d.rectangle(box_, fill=255) if b < levels.index(name) else d.rectangle(box_, outline=150)
        nums = f"{mm:g}mm {p}%"
        d.text((x1, y), nums, fill=255, font=f, anchor="rm")
        room = x1 - d.textlength(nums, font=f) - 8 - (x0 + 106)
        d.text((x0 + 106, y), name, fill=255, font=fitted(name, 15, room), anchor="lm")


# Each panel draws relative to its box (x0, y0, x1, y1); content starts at x0 + 20.
def clima_temp(s):
    temp = f"{s.forecast.temp}°" if s.forecast else "--°"
    return temp, fitted(temp, 104, 150, "bold")


def clima_neon(g, box, s):  # the temperature glows
    temp, f = clima_temp(s)
    g.text((box[0] + 20, box[1] + 86), temp, fill=255, font=f, anchor="lm")


def clima(img, box, s, tema):
    x0, y0, x1, y1 = box
    left, right, fc = x0 + 20, x1 - 16, s.forecast
    d = ImageDraw.Draw(img)
    if not fc:
        d.text((left, y0 + 152), "SIN DATOS DEL TIEMPO", fill=255, font=font(17), anchor="lm")
        return
    temp, f_temp = clima_temp(s)
    col = left + d.textlength(temp, font=f_temp) + 14
    words = fc.description.split()[:2]  # "Poco / nuboso"
    for i, word in enumerate(words):
        d.text((col, y0 + 66 + i * 24 - (len(words) > 1) * 12), word, fill=255,
               font=fitted(word, 20, right - col, "bold"), anchor="lm")
    stats = f"MÁX {fc.max}°  MÍN {fc.min}°  LLUVIA {fc.rain}%"
    d.text((left, y0 + 152), stats, fill=255, font=fitted(stats, 17, right - left), anchor="lm")
    d.rectangle((left, y0 + 170, right, y0 + 175), outline=255)
    d.rectangle((left, y0 + 170, left + (right - left) * fc.rain / 100, y0 + 175), fill=255)
    rain_list(d, fc.rain_hours, (left, y0 + 192, right, y1 - 10))


def cine(img, box, s, tema):
    x0, y0, x1, y1 = box
    pw, ph, p = x1 - x0 - 32, y1 - y0 - 56, s.poster
    if p and p.image:
        img.paste(tema.photo(crop_fill(p.image, pw, ph)), (x0 + 16, y0 + 18))
    d = ImageDraw.Draw(img)
    d.rectangle((x0 + 16, y0 + 18, x0 + 16 + pw, y0 + 18 + ph), outline=255)
    caption = " · ".join(x for x in (p.title, p.subtitle) if x) if p else "SIN DATOS"
    d.text(((x0 + x1) // 2, y1 - 19), caption, fill=255, font=fitted(caption, 15, x1 - x0 - 28, "bold"), anchor="mm")


CART = "🛒"  # DejaVu lacks it, so it's drawn (the freezer's ❄ is in the font)


def cart(d, x, y):
    """20 px cart, vertically centred on y."""
    d.line([(x, y - 8), (x + 4, y - 8), (x + 7, y + 3), (x + 18, y + 3)], fill=255, width=2)
    d.polygon([(x + 5, y - 5), (x + 20, y - 5), (x + 18, y + 1), (x + 6, y + 1)], fill=255)
    for wx in (x + 8, x + 16):
        d.ellipse((wx - 2, y + 6, wx + 2, y + 10), fill=255)


def tareas(img, box, s, tema):
    """Undated tasks from the top; dated ones stuck to the bottom, with their date on the right."""
    x0, y0, x1, y1 = box
    d, f_task, f_due = ImageDraw.Draw(img), font(21), font(16)
    tasks = s.tasks or [Task(0, "(sin tareas)")]

    def lines_of_task(text, due):
        icon = text.startswith(CART)
        text = text[len(CART):].strip() if icon else text
        room = x1 - x0 - 87 - (30 if icon else 0) - (d.textlength("00/00", font=f_due) + 12 if due else 0)
        return icon, text, wrap(d, text, f_task, room)

    def draw(i, text, due, y, limit):
        icon, text, lines = lines_of_task(text, due)
        d.text((x0 + 20, y + 13), f"{i:02d}", fill=140, font=font(18, "bold"), anchor="lm")
        if icon:
            cart(d, x0 + 64, y + 13)
        if due:
            d.text((x1 - 16, y + 13), f"{due[8:10]}/{due[5:7]}", fill=150, font=f_due, anchor="rm")
        for line in lines:
            if y > limit - 25:
                break
            d.text((x0 + 64 + (30 if icon else 0), y + 13), line, fill=255, font=f_task, anchor="lm")
            y += 27
        return y + 8

    undated = [t for t in tasks if not t.date]
    dated = [t for t in tasks if t.date]
    height = sum(27 * len(lines_of_task(t.text, t.date)[2]) + 8 for t in dated)
    bottom = max(y0 + 26, y1 - 12 - height)  # where the dated ones start
    y = y0 + 26
    for i, t in enumerate(undated, 1):
        y = draw(i, t.text, t.date, y, bottom)
    y = bottom
    for i, t in enumerate(dated, len(undated) + 1):
        y = draw(i, t.text, t.date, y, y1)


def tech(img, box, s, tema):
    x0, y0, x1, y1 = box
    d, t, left, right = ImageDraw.Draw(img), s.text_card, x0 + 20, x1 - 16
    if not t:
        d.text((left, y0 + 34), "SIN DATOS", fill=150, font=font(15), anchor="lm")
        return
    meta = t.subtitle
    d.text((right, y0 + 32), meta, fill=150, font=font(14), anchor="rm")
    room = right - d.textlength(meta, font=font(14)) - 12 - left
    d.text((left, y0 + 32), t.title, fill=255, font=fitted(t.title, 20, room, "bold"), anchor="lm")
    f = font(15)
    lines = wrap(d, t.text, f, right - left)
    if len(lines) > 2:  # two lines at most, with an ellipsis
        lines = lines[:2]
        while d.textlength(lines[1] + "…", font=f) > right - left:
            lines[1] = lines[1][:-1]
        lines[1] = lines[1].rstrip() + "…"
    for i, line in enumerate(lines):
        d.text((left, y0 + 56 + i * 20), line, fill=255, font=f, anchor="lm")


def days_left(today):
    return (COUNTDOWN - today).days


def cuenta(img, box, s, tema):
    x0, y0, x1, y1 = box
    d, y = ImageDraw.Draw(img), (y0 + y1) // 2 + 5
    if not COUNTDOWN:
        d.text((x0 + 20, y), "SIN FECHA (COUNTDOWN_DATE)", fill=150, font=font(15), anchor="lm")
        return
    n = days_left(s.now.date())
    big = "¡HOY!" if n == 0 else "HECHO" if n < 0 else f"{n} DÍA" + ("S" if n != 1 else "")
    d.text((x0 + 20, y), big, fill=255, font=font(26, "bold"), anchor="lm")
    d.text((x1 - 16, y), f"{COUNTDOWN:%d·%m·%Y}", fill=150, font=font(14), anchor="rm")


KINDLE_TASKS = 6  # how many fit on the TAREAS card; the rest go to Board.overflow

# The single source of layout: moving a panel = changing its box.
PANELS = [  # (box, tab, draw, glowing part)
    ((24, 74, 336, 326), f"CLIMA · {WEATHER_CITY.upper()}" if WEATHER_CITY else "CLIMA", clima, clima_neon),  # fits 2 rainy hours
    ((24, 346, 336, 400), COUNTDOWN_LABEL, cuenta, None),
    ((352, 74, 576, 400), POSTER_LABEL, cine, None),
    ((24, 420, 576, 650), "TAREAS", tareas, None),
    ((24, 668, 576, 776), TEXT_LABEL, tech, None),
]


def render(s, tema):
    now = s.now
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 20):  # background grid
        d.line((x, 0, x, H), fill=30, width=3)
    for y in range(0, H, 20):
        d.line((0, y, W, y), fill=30, width=3)
    d.rectangle((0, 0, W, 60), fill=0)  # header without grid, down to the line
    for box, *_ in PANELS:
        d.polygon(chamfer(box), fill=0)

    day = f"{DAYS[now.weekday()][:3]} {now.day:02d} {MONTHS[now.month - 1][:3]}".upper()
    f_day = font(30, "bold")

    def neon(g):  # everything that glows
        g.text((44, 36), TITLE, fill=255, font=font(13), anchor="lm")
        g.text((576, 52), day, fill=255, font=f_day, anchor="rs")
        g.line((24, 60, 576, 60), fill=255, width=2)
        for box, _, _, glow_part in PANELS:
            g.polygon(chamfer(box), outline=255, width=2)
            if glow_part:
                glow_part(g, box, s)
    img = tema.halo(img, neon)
    # render time, subtle and without glow: shows when it was last repainted
    ImageDraw.Draw(img).text((576 - f_day.getlength(day) - 12, 52),
                             f"{now:%H:%M}" + (f" · {s.bat}%" if s.bat is not None else ""),
                             fill=150, font=font(14), anchor="rs")
    logo(img, 24, 29, 14)  # no glow, as logo/GUIA.md asks

    order = sorted(PANELS, key=lambda p: (p[0][1], p[0][0]))  # numbered in reading order: top to bottom, left to right
    for box, label, draw, _ in PANELS:
        tab(ImageDraw.Draw(img), box[0] + 16, box[1] - 10, f"{order.index((box, label, draw, _)) + 1:02d} // {label}")
        draw(img, box, s, tema)
    return tema.finish(img)


# ---------- battery ----------
def battery(q):
    """The Kindle sends ?bat=56: the % for the header. None if missing or not a valid %."""
    try:
        bat = int(q["bat"][0])
    except (KeyError, ValueError):
        return None
    return bat if 0 <= bat <= 100 else None


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, obj):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode())

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/dashboard.png":
            return self.dashboard(parse_qs(query))
        if path == "/api/tasks":
            board = TASKS.board(date.today(), KINDLE_TASKS)  # the server's clock decides what's due
            return self.json(200, {k: [asdict(t) for t in v] for k, v in vars(board).items()})
        f = WEB / ("index.html" if path == "/" else path.lstrip("/"))
        if f.parent == WEB and f.suffix in STATIC and f.is_file():  # only top-level files of web/
            return self.send(200, f.read_bytes(), STATIC[f.suffix])
        self.send_error(404)

    def do_POST(self):
        if self.path != "/api/tasks":
            return self.send_error(404)
        # requiring JSON forces a CORS preflight: another website can't add tasks behind your back
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.json(415, {"error": "se espera JSON"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 4096:
                return self.json(413, {"error": "demasiado grande"})
            body = json.loads(self.rfile.read(size) or b"null")
            if not isinstance(body, dict):
                raise ValueError("se espera un objeto JSON")
            task = TASKS.add(body.get("text"), body.get("date"))
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        self.json(201, asdict(task))

    def do_DELETE(self):
        prefix = "/api/tasks/"
        if not (self.path.startswith(prefix) and self.path[len(prefix):].isdigit()):
            return self.send_error(404)
        if TASKS.remove(int(self.path[len(prefix):])):
            return self.send(204)
        self.json(404, {"error": "no existe"})

    def dashboard(self, q):
        tema = Tema(q.get("theme", [THEME])[0] == "light")
        buf = io.BytesIO()
        render(snapshot(battery(q)), tema).save(buf, "PNG")
        self.send(200, buf.getvalue(), "image/png")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--once"]:
        img = render(snapshot(77), Tema(THEME == "light"))
        assert img.size == (W, H) and img.mode == "L"
        img.save(sys.argv[2])
    else:
        port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
        print(f"http://0.0.0.0:{port}/dashboard.png")
        ThreadingHTTPServer(("", port), Handler).serve_forever()
