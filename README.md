<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/lockups/kindle-dashboard-horizontal-white.svg">
  <img src="logo/kindle-dashboard-horizontal.svg" alt="Kindle Dashboard" width="320">
</picture>

# CASA//ARCO — a wall dashboard for an old Kindle

Turns a jailbroken Kindle 4 into a wall panel with the weather, a to-do list, a countdown, a film and a tech project. The Kindle does almost nothing: it downloads a 600×800 greyscale PNG from a small server on your network and paints it with `eips`. With the daily mode, a charge lasts weeks.

![Dashboard](docs/screenshot.png)

## How it works

```
server (any always-on machine)            Kindle (KUAL extension)
  dashboard/server.py  ──── HTTP ────▶     run.sh downloads /dashboard.png
  renders the PNG                          and paints it with eips
  serves the tasks page for your phone     sends its battery level in the URL
```

| Card | Source |
|---|---|
| Weather | [Open-Meteo](https://open-meteo.com) (free, no key): temperature, max/min, chance of rain and the hours with rain expected |
| Countdown | Days left to a date you choose |
| Tasks | A SQLite list you edit from your phone; dated tasks only appear from their day on |
| Film and Tech | *Optional.* A random film and a random software project from a personal knowledge-base API (see [Film and Tech cards](#film-and-tech-cards-optional)). Without it, the cards say so and everything else works |
| Header | Date, time of the last repaint and the Kindle's battery |

The on-screen text is in Spanish (days, months, labels).

## What you need

- **A Kindle 4** (the non-touch model with the 5-way pad), jailbroken (guides on the [MobileRead forums](https://www.mobileread.com/forums/)), with [KUAL](https://www.mobileread.com/forums/showthread.php?t=203326) installed. [KOReader](https://github.com/koreader/koreader) is recommended: its SSH server is the easiest way to copy files, and the dashboard steps aside while you read in it. Other Kindles may work but need their own screen size and button codes (see `run.sh`).
- **A server** that stays on: any computer, NAS or single-board computer on the same network, with Docker, or with Python 3.9+ and Pillow.
- Both on the same Wi-Fi. Give the server a fixed IP (a DHCP reservation in your router): the Kindle can't resolve `.local` names.

## 1. Configure

All settings live in one file, `.env`. Copy the example and edit it:

```bash
cp .env.example .env
```

| Setting | What it does |
|---|---|
| `WEATHER_CITY` | City for the weather card, any name [Open-Meteo](https://open-meteo.com/en/docs/geocoding-api) can find. It also titles the card. Empty: no weather |
| `COUNTDOWN_DATE` | Target date of the countdown card (`YYYY-MM-DD`). Empty: the card asks for one |
| `COUNTDOWN_LABEL` | Title of the countdown card |
| `TITLE` | Header title |
| `TZ` | Server timezone ([tz database name](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)): dates, times and what counts as "today" for tasks |
| `THEME` | `light`, or `dark` (neon glow) |
| `GARDEN_URL`, `GARDEN_TOKEN`, `VAULT` | Optional Film and Tech cards, see [below](#film-and-tech-cards-optional) |

`.env` is ignored by git, so your settings and tokens stay local. Docker Compose passes it to the container, and `server.py` reads it too when run without Docker. Restart the server after changing it.

The Kindle has two settings of its own, in `run.sh` (see step 3). The layout is in `PANELS`, `dashboard/server.py`: each card draws inside its box, so moving or resizing one means changing its box.

## 2. Run the server

### With Docker (recommended)

```bash
docker compose up -d --build
```

The page and the image are then on port 80 of that machine. The build runs the test suite and stops if it fails. Tasks and the battery log are kept in `./data`, which survives rebuilds.

For Docker settings that only apply to your machine (extra volumes or networks, such as the folder with the posters), create a `compose.override.yaml` next to `compose.yaml`: Docker Compose merges it automatically, and it's ignored by git.

To update a remote server from your computer, copy the code and rebuild:

```bash
rsync -a --exclude __pycache__ --exclude .DS_Store Dockerfile compose.yaml .dockerignore .env dashboard web <user>@<server>:~/kindle-dashboard/
```

```bash
ssh <user>@<server> 'cd ~/kindle-dashboard && docker compose up -d --build'
```

### Without Docker

```bash
pip install pillow
python3 dashboard/server.py 8000
```

It needs the font Menlo (ships with macOS) or DejaVu Sans Mono (`fonts-dejavu-core` on Debian-based systems).

Check that `http://<server-ip>/dashboard.png` shows the dashboard before moving on to the Kindle.

## 3. Install on the Kindle

1. In `kindle/dashboard/run.sh`, set `URL=` to `http://<server-ip>/dashboard.png` (add `:8000` if you run without Docker). If you're not in Central Europe, also set `TZ_LOCAL` to your POSIX TZ string: the Kindle's clock runs in UTC.
2. Copy the `kindle/dashboard` folder to `extensions/` on the Kindle. Over USB, copy it into the `extensions` folder of the Kindle drive. Or over KOReader's SSH server (Tools → SSH server, port 2222, your key in `koreader/settings/SSH/authorized_keys`):

```bash
scp -P 2222 -r kindle/dashboard root@<kindle-ip>:/mnt/us/extensions/
```

3. Open KUAL → **Dashboard** → **Start dashboard (diario)**.

> If a mode is already running, stop it (KUAL → Stop dashboard) before copying a new `run.sh`: a running shell script breaks if it's overwritten.

### Modes (KUAL → Dashboard)

| Option | What it does |
|---|---|
| **Start dashboard (diario)** | Recommended. Sleeps until 00:01, wakes on its own, updates and sleeps again. About 0.06 % battery per hour (weeks per charge). |
| Start dashboard | Always awake, downloads every minute. About 2.1 % per hour (about 2 days). |
| Show dashboard | Paints the image once, now. |
| Stop dashboard | Stops the running mode. |

In daily mode:

- **Refresh now:** press the power button. It downloads, paints and sleeps again after 90 s.
- **Read in KOReader:** press the power button and open KOReader within those 90 s. The dashboard waits until you close it.
- **Leave the mode:** press the power button and, within those 90 s, KUAL → Stop dashboard.

In both modes, while the Kindle is awake, the centre button of the 5-way pad also refreshes the image (except inside KOReader).

The daily mode logs to `extensions/dashboard/nap.log` on the Kindle.

## 4. Tasks from your phone

Open `http://<server-ip>/` on your phone (same Wi-Fi) and use *Add to Home screen* in the browser menu. There you can:

- Add a task, or use the helper buttons: ❄ "take X out of the freezer", 🛒 "buy X", and 📅 to pick a date from which the task shows up.
- Delete a task (with undo for 4 seconds).
- See what's on the Kindle, what doesn't fit (the Kindle shows 6) and what's scheduled for later.

The Kindle picks up changes on its next refresh. The page is a single file, `web/index.html`, with no build step.

**Security:** there are no users or passwords; anyone on your Wi-Fi can edit the tasks. The API only accepts JSON, so other websites open on your phone can't touch them. To use it away from home, put the phone and the server on a VPN such as [Tailscale](https://tailscale.com) instead of opening ports.

API: `GET /api/tasks` returns `{"shown", "overflow", "later"}` already sorted; `POST /api/tasks` with `{"text": "…", "date": "YYYY-MM-DD"}` (date optional); `DELETE /api/tasks/<id>`.

## Film and Tech cards (optional)

These cards read from a personal knowledge-base API ([digital-garden](GLOSSARY.md), in this setup). To use your own, set in `.env`:

| Variable | Meaning |
|---|---|
| `GARDEN_URL` | Base URL of the API |
| `GARDEN_TOKEN` | Sent as `Authorization: Bearer <token>` |
| `VAULT` | Folder where poster images live (default `/vault`; mount it read-only in `compose.override.yaml`) |

The API needs two endpoints that return one random item each:

- `GET /media/rand` → `{"title": "Dune (2021)", "year": 2021, "poster": "[[Posters/dune.jpg]]"}`. The poster is a path inside `VAULT`, written as a wikilink.
- `GET /tech/rand` → `{"title": "ripgrep", "repo": "BurntSushi/ripgrep", "kind": "cli", "stars": 48210, "language": "Rust", "description": "…"}`.

If a request fails, the card repeats the last good result. Everything about this source lives in `dashboard/garden.py`, so adapting it to another API only touches that file.

## Development

```bash
python3 dashboard/test_server.py
```

```bash
python3 dashboard/server.py --once /tmp/check.png
```

The first command runs the tests, which need no internet. The second renders one image to check a design change.

`snapshot()` gathers all the data (weather, time, tasks, digital-garden) and `render(snapshot, theme)` is a pure function, so the whole image can be tested without a network. The project's terms are in [`GLOSSARY.md`](GLOSSARY.md) and design decisions in [`docs/adr/`](docs/adr/).

## Battery log

Each download sends `?bat=…&mv=…&ma=…&mode=…`. The server shows the percentage in the header and appends the reading to `data/battery.csv`, handy for comparing modes.

## Known limitations

- The server must be reachable at 00:01. If it isn't, the Kindle retries for a few minutes, keeps the previous image and tries again the next night.
- Only the power button wakes the Kindle 4 from suspend; the centre button only refreshes while it's awake.
- `powerd rtcWakeup` doesn't wake the Kindle 4, so the daily mode sets the alarm in `/sys/class/rtc/rtc1/wakealarm` directly.
- The Kindle 4's BusyBox 1.7.2 has a `wget` without timeout or overwrite and no `nohup`; `run.sh` works around all three.

## Files

| Path | Purpose |
|---|---|
| `dashboard/` | Server: image and API (`server.py`), tasks (`tasks.py`), Film and Tech source (`garden.py`), tests (`test_server.py`) |
| `web/` | Tasks page for the phone, with its manifest and icons |
| `kindle/dashboard/` | KUAL extension (`run.sh`, `menu.json`, `config.xml`) |
| `data/` | Created at runtime: `tasks.db` and `battery.csv`. Not in git |
| `logo/` | Logo files and usage guide ([`logo/GUIA.md`](logo/GUIA.md)) |
| `docs/` | README screenshot and design decisions (`adr/`) |
| `GLOSSARY.md` | The project's terms |
