"""Offline tests: python3 dashboard/test_server.py (or pytest)."""
import io
import json
import tempfile
import threading
import urllib.request
from datetime import date, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from PIL import Image
import server as s
from feed import Feed, Item
from tasks import Task, Tasks

s.COUNTDOWN = date(2027, 2, 28)  # tests don't depend on .env
NOW = datetime(2026, 12, 8, 15, 42)
OPEN_METEO = {  # trimmed from a real Open-Meteo response
    "current": {"temperature_2m": 14.6, "weather_code": 2},
    "daily": {"temperature_2m_max": [16.2], "temperature_2m_min": [9.8], "precipitation_probability_max": [70]},
    "hourly": {"time": [f"2026-12-08T{h:02d}:00" for h in range(24)],
               "precipitation": [0] * 16 + [0, 0.4, 1.8, 3.2, 0.05, 0, 17, 0],
               "precipitation_probability": [0] * 16 + [20, 40, 60, 80, 30, 10, 90, None]},
}


def snap(**kw):
    base = dict(now=NOW, forecast=s.parse_forecast(OPEN_METEO, NOW), poster=Item("Blade Runner", "1982", image=Image.new("L", (300, 450), 128)), tasks=[Task(1, "Comprar leche"), Task(2, "🛒 Comprar pilas", "2026-12-08")], text_card=Item("ripgrep", "★ 48k · Rust", "Busca " * 40), bat=77)
    return s.Snapshot(**{**base, **kw})


def test_parse_forecast():
    f = s.parse_forecast(OPEN_METEO, NOW)
    assert (f.temp, f.description, f.max, f.min, f.rain) == (15, "Poco nuboso", 16, 10, 70)
    # 15:00 is past; 16:00 no rain and prob 20 -> out; 21:00 prob 10 and 0 mm -> out
    assert f.rain_hours == [("17:00", 0.4, 40), ("18:00", 1.8, 60), ("19:00", 3.2, 80),
                            ("20:00", 0.1, 30), ("22:00", 17, 90)]


def test_render_is_pure_and_handles_gaps():
    for tema in (s.Tema(True), s.Tema(False)):
        a, b = s.render(snap(), tema), s.render(snap(), tema)
        assert a.size == (s.W, s.H) and a.mode == "L" and a.tobytes() == b.tobytes()
    empty = snap(forecast=None, poster=None, tasks=[], text_card=None, bat=None)
    s.COUNTDOWN = None  # no date configured
    assert s.render(empty, s.Tema(True)).size == (s.W, s.H)
    s.COUNTDOWN = date(2027, 2, 28)


def test_battery():
    q = {"bat": ["56"], "mv": ["3865"], "ma": ["-16"], "mode": ["awa;ke"]}
    assert s.battery(q) == 56 and s.battery({"bat": ["56"]}) == 56
    assert s.battery({}) is None and s.battery({"bat": [""]}) is None and s.battery({"bat": ["120"]}) is None


def test_tasks_store():
    d = Path(tempfile.mkdtemp())
    store = Tasks(d / "t.db")
    t = store.add("  Pesar\nel pienso ")
    assert t.text == "Pesar el pienso" and store.list()[-1] == t
    assert store.remove(t.id) and not store.remove(t.id)
    for bad in ("", "   ", None, 5, "x" * 121):
        try:
            store.add(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    for bad in ("2026-02-30", "mañana", "2026-1-5", 20261205):
        try:
            store.add("con fecha", bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    dated = store.add("Llamar al dentista", "2026-12-15")
    assert dated.date == "2026-12-15" and store.list()[-1] == dated and store.add("sin", "").date is None
    import sqlite3  # a database from before dates gains the column on startup
    sqlite3.connect(d / "v1.db").executescript("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL); INSERT INTO tasks (text) VALUES ('vieja');")
    assert Tasks(d / "v1.db").list() == [Task(1, "vieja", None)]


def test_board():
    store = Tasks(Path(tempfile.mkdtemp()) / "b.db")
    for text, when in [("a", None), ("b", "2026-12-15"), ("c", "2026-12-08"), ("d", None), ("e", "2026-12-01"),
                       ("f", "2026-12-08"), ("g", "2026-12-10")]:
        store.add(text, when)
    names = lambda ts: "".join(t.text for t in ts)
    b = store.board(date(2026, 12, 8), 4)
    # undated by creation (a, d), then by date (e); the 08 tie by creation (c, f); f doesn't fit
    assert (names(b.shown), names(b.overflow), names(b.later)) == ("adec", "f", "gb")
    b = store.board(date(2026, 12, 10), 10)  # today's (g) is due; tomorrow's isn't
    assert (names(b.shown), names(b.overflow), names(b.later)) == ("adecfg", "", "b")
    assert store.board(date(2026, 12, 8), 0).shown == []


def test_api():
    s.TASKS = Tasks(Path(tempfile.mkdtemp()) / "t.db")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"

    def call(method, path, body=None, ctype="application/json"):
        req = urllib.request.Request(base + path, method=method, data=body, headers={"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    try:
        code, body = call("POST", "/api/tasks", json.dumps({"text": "Comprar pan"}).encode())
        task = json.loads(body)
        assert code == 201 and task["text"] == "Comprar pan"
        assert json.loads(call("GET", "/api/tasks")[1]) == {"shown": [task], "overflow": [], "later": []}
        assert task["date"] is None
        assert call("POST", "/api/tasks", b"text=x", "application/x-www-form-urlencoded")[0] == 415  # CSRF
        assert call("POST", "/api/tasks", b"{", )[0] == 400
        assert call("POST", "/api/tasks", b'{"text": ""}')[0] == 400
        assert call("POST", "/api/tasks", b"[]")[0] == 400
        code, body = call("POST", "/api/tasks", json.dumps({"text": "Dentista", "date": "2099-12-15"}).encode())
        assert code == 201 and json.loads(body)["date"] == "2099-12-15"
        assert json.loads(call("GET", "/api/tasks")[1])["later"] == [json.loads(body)]  # future: not due yet
        assert call("POST", "/api/tasks", b'{"text": "x", "date": "luego"}')[0] == 400
        call("DELETE", f"/api/tasks/{json.loads(body)['id']}")
        assert call("DELETE", f"/api/tasks/{task['id']}")[0] == 204
        assert call("DELETE", f"/api/tasks/{task['id']}")[0] == 404
        assert call("DELETE", "/api/tasks/abc")[0] == 404
        code, page = call("GET", "/")
        assert code == 200 and b"TAREAS" in page
        assert call("GET", "/../dashboard/server.py")[0] == 404
        assert call("GET", "/site.webmanifest")[0] == 200
    finally:
        srv.shutdown()


def test_config():
    d = Path(tempfile.mkdtemp())
    (d / ".env").write_text('# comment\nKD_CITY="A Coruña"\nKD_EMPTY=\nKD_KEEP=from .env\nno equals sign\n')
    s.os.environ["KD_KEEP"] = "from outside"
    s.load_env(d / ".env")
    assert (s.os.environ["KD_CITY"], s.os.environ["KD_EMPTY"], s.os.environ["KD_KEEP"]) == ("A Coruña", "", "from outside")
    s.load_env(d / "no-existe")
    url = s.weather_url({"latitude": 43.37, "longitude": -8.4, "timezone": "Europe/Madrid"})
    assert "latitude=43.37&longitude=-8.4" in url and "timezone=Europe%2FMadrid" in url
    assert "timezone=auto" in s.weather_url({"latitude": 0, "longitude": 0})


def test_countdown():
    assert s.days_left(date(2026, 12, 8)) == 82
    assert s.days_left(date(2027, 2, 28)) == 0 and s.days_left(date(2027, 3, 1)) == -1


def test_feed():
    from http.server import BaseHTTPRequestHandler
    png = io.BytesIO()
    Image.new("RGB", (20, 30), (99, 99, 99)).save(png, "PNG")
    reply, seen = {}, []

    class Fake(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers["Authorization"]))
            ok = self.path == "/img.png" or self.headers["Authorization"] == "Bearer secreto"
            body = png.getvalue() if self.path == "/img.png" else json.dumps(reply.get(self.path)).encode()
            self.send_response(200 if ok else 401)
            self.end_headers()
            self.wfile.write(body if ok else b"{}")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    try:
        f = Feed(url + "/api/pelis", "secreto")
        reply["/api/pelis"] = {"title": " Dune ", "subtitle": "2021", "image": "/img.png", "extra": 1}
        item = f.item()
        assert (item.title, item.subtitle, item.text, item.image.size, item.image.mode) == ("Dune", "2021", "", (20, 30), "L")
        assert seen[-1] == ("/img.png", "Bearer secreto")  # same origin: carries the token
        seen.clear()
        other = f"http://localhost:{srv.server_port}/img.png"  # other origin: no token
        reply["/api/pelis"] = {"title": "Otra", "image": other}
        assert f.item().image is not None and seen[-1] == ("/img.png", None)
        reply["/api/pelis"] = {"title": "Local", "image": "file:///etc/passwd"}
        assert f.item().image is None
        reply["/api/pelis"] = {"title": "Rota", "image": "/no-existe"}
        assert f.item().title == "Rota" and f.item().image is None  # broken image: the item stays
        for bad in ({"subtitle": "sin título"}, {"title": ""}, [1], None):
            reply["/api/pelis"] = bad
            assert f.item().title == "Rota"  # invalid: the last good one repeats
        f.token = "mal"  # 401
        assert f.item().title == "Rota"
        assert Feed(url + "/api/pelis", "mal").item() is None  # fails with nothing stored
        assert Feed(None).item() is None and Feed("").item() is None  # not configured
        reply["/abierto"] = {"title": "Séneca", "text": "Frase"}
        assert Feed(url + "/abierto").item() is None  # no token and the server requires one: 401
    finally:
        srv.shutdown()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
