"""Pruebas sin red: python3 dashboard/test_server.py (o pytest)."""
import json
import tempfile
import threading
import urllib.request
from datetime import date, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from PIL import Image
import server as s
from garden import Film, Garden, Tech
from tasks import Task, Tasks

s.COUNTDOWN = date(2027, 2, 28)  # las pruebas no dependen de .env
NOW = datetime(2026, 12, 8, 15, 42)
OPEN_METEO = {  # recorte de una respuesta real de Open-Meteo
    "current": {"temperature_2m": 14.6, "weather_code": 2},
    "daily": {"temperature_2m_max": [16.2], "temperature_2m_min": [9.8], "precipitation_probability_max": [70]},
    "hourly": {"time": [f"2026-12-08T{h:02d}:00" for h in range(24)],
               "precipitation": [0] * 16 + [0, 0.4, 1.8, 3.2, 0.05, 0, 17, 0],
               "precipitation_probability": [0] * 16 + [20, 40, 60, 80, 30, 10, 90, None]},
}


def snap(**kw):
    base = dict(now=NOW, forecast=s.parse_forecast(OPEN_METEO, NOW), film=Film("Blade Runner", "1982", Image.new("L", (300, 450), 128)), tasks=[Task(1, "Comprar leche"), Task(2, "🛒 Comprar pilas", "2026-12-08")], tech=Tech("ripgrep", "BurntSushi/ripgrep", "cli", "Rust", 48210, "Busca " * 40), bat=77)
    return s.Snapshot(**{**base, **kw})


def test_parse_forecast():
    f = s.parse_forecast(OPEN_METEO, NOW)
    assert (f.temp, f.description, f.max, f.min, f.rain) == (15, "Poco nuboso", 16, 10, 70)
    # 15:00 ya pasó; 16:00 sin lluvia y prob 20 -> fuera; 21:00 prob 10 y 0 mm -> fuera
    assert f.rain_hours == [("17:00", 0.4, 40), ("18:00", 1.8, 60), ("19:00", 3.2, 80),
                            ("20:00", 0.1, 30), ("22:00", 17, 90)]


def test_render_is_pure_and_handles_gaps():
    for tema in (s.Tema(True), s.Tema(False)):
        a, b = s.render(snap(), tema), s.render(snap(), tema)
        assert a.size == (s.W, s.H) and a.mode == "L" and a.tobytes() == b.tobytes()
    empty = snap(forecast=None, film=None, tasks=[], tech=None, bat=None)
    s.COUNTDOWN = None  # sin fecha configurada
    assert s.render(empty, s.Tema(True)).size == (s.W, s.H)
    s.COUNTDOWN = date(2027, 2, 28)


def test_battery_report():
    q = {"bat": ["56"], "mv": ["3865"], "ma": ["-16"], "mode": ["awa;ke"]}
    assert s.battery_report(q) == s.BatteryReport(56, 3865, -16, "awake")
    assert s.battery_report({"bat": ["56"]}) is None
    assert s.battery_report({**q, "mv": [""]}) is None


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
    import sqlite3  # una base de antes de las fechas gana la columna al arrancar
    sqlite3.connect(d / "v1.db").executescript("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL); INSERT INTO tasks (text) VALUES ('vieja');")
    assert Tasks(d / "v1.db").list() == [Task(1, "vieja", None)]


def test_board():
    store = Tasks(Path(tempfile.mkdtemp()) / "b.db")
    for text, when in [("a", None), ("b", "2026-12-15"), ("c", "2026-12-08"), ("d", None), ("e", "2026-12-01"),
                       ("f", "2026-12-08"), ("g", "2026-12-10")]:
        store.add(text, when)
    names = lambda ts: "".join(t.text for t in ts)
    b = store.board(date(2026, 12, 8), 4)
    # sin fecha por creación (a, d), luego por fecha (e); empate del 08 por creación (c, f); f no cabe
    assert (names(b.shown), names(b.overflow), names(b.later)) == ("adec", "f", "gb")
    b = store.board(date(2026, 12, 10), 10)  # la de hoy (g) ya toca; la de mañana no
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
        assert json.loads(call("GET", "/api/tasks")[1])["later"] == [json.loads(body)]  # futura: aún no toca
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
    (d / ".env").write_text('# comentario\nKD_CITY="A Coruña"\nKD_EMPTY=\nKD_KEEP=de .env\nsin igual\n')
    s.os.environ["KD_KEEP"] = "de fuera"
    s.load_env(d / ".env")
    assert (s.os.environ["KD_CITY"], s.os.environ["KD_EMPTY"], s.os.environ["KD_KEEP"]) == ("A Coruña", "", "de fuera")
    s.load_env(d / "no-existe")
    url = s.weather_url({"latitude": 43.37, "longitude": -8.4, "timezone": "Europe/Madrid"})
    assert "latitude=43.37&longitude=-8.4" in url and "timezone=Europe%2FMadrid" in url
    assert "timezone=auto" in s.weather_url({"latitude": 0, "longitude": 0})


def test_countdown():
    assert s.days_left(date(2026, 12, 8)) == 82
    assert s.days_left(date(2027, 2, 28)) == 0 and s.days_left(date(2027, 3, 1)) == -1


def test_garden():
    from http.server import BaseHTTPRequestHandler
    with tempfile.TemporaryDirectory() as vault:
        (Path(vault) / "Posters").mkdir()
        Image.new("L", (20, 30), 99).save(Path(vault) / "Posters/1.jpg")
        reply = {}

        class Fake(BaseHTTPRequestHandler):
            def do_GET(self):
                ok = self.path in ("/media/rand", "/tech/rand") and self.headers["Authorization"] == "Bearer secreto"
                self.send_response(200 if ok else 401)
                self.end_headers()
                self.wfile.write(json.dumps(reply[self.path]).encode() if ok else b"{}")

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}"
        try:
            g = Garden(url, "secreto", Path(vault))
            reply["/media/rand"] = {"title": "Dune (2021)", "year": 2021, "poster": "[[Posters/1.jpg]]"}
            reply["/tech/rand"] = {"title": "nodeterm (eneskirca)", "repo": "eneskirca/nodeterm", "kind": "app",
                                   "stars": 2110, "language": "[[Languages/TypeScript|TypeScript]]",
                                   "description": "Terminales como nodos."}
            film = g.film()
            assert (film.title, film.year, film.poster.size) == ("Dune", "2021", (20, 30))
            assert g.tech() == Tech("nodeterm", "eneskirca/nodeterm", "app", "TypeScript", 2110, "Terminales como nodos.")
            reply["/media/rand"] = {"title": "Fuera", "poster": "[[../../etc/passwd]]"}
            assert g.film().poster is None  # nunca lee fuera del vault
            g.token = "mal"  # falla (401): se repite el último bueno
            assert g.film().title == "Fuera" and g.tech().name == "nodeterm"
            assert Garden(url, "mal", Path(vault)).film() is None  # falla sin nada guardado
            assert Garden(None).film() is None and Garden(None).tech() is None  # sin configurar
            assert s.stars(2110) == "2.1k" and s.stars(22783) == "22.8k" and s.stars(3000) == "3k" and s.stars(233) == "233"
        finally:
            srv.shutdown()

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
