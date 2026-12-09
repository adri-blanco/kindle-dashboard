<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/adri-blanco/kindle-dashboard/main/logo/lockups/kindle-dashboard-horizontal-white.svg">
  <img src="https://raw.githubusercontent.com/adri-blanco/kindle-dashboard/main/logo/kindle-dashboard-horizontal.svg" alt="Kindle Dashboard" width="320">
</picture>

# CASA//ARCO — a wall dashboard for an old Kindle

Turns a jailbroken Kindle 4 into a wall panel with the weather, a to-do list, a countdown and two cards fed by any API you like (a film reminder or motivational notes, for example). The Kindle does almost nothing: it downloads a 600×800 greyscale PNG from a small server on your network and paints it with `eips`. With the daily mode, a charge lasts weeks.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/adri-blanco/kindle-dashboard/main/docs/screenshot-dark.png">
    <img src="https://raw.githubusercontent.com/adri-blanco/kindle-dashboard/main/docs/screenshot.png" alt="Dashboard">
  </picture>
</p>

## How it works

| Card | Source |
|---|---|
| Weather | [Open-Meteo](https://open-meteo.com) (free, no key): temperature, max/min, chance of rain and the hours with rain expected |
| Countdown | Days left to a date you choose |
| Tasks | A SQLite list you edit from your phone; dated tasks only appear from their day on |
| Feed cards (CINE, TECH) | *Optional.* One item each from any HTTP API that implements [`docs/openapi.yaml`](docs/openapi.yaml): films, games, quotes… (see [Feed cards](#feed-cards-optional)). Without one, the card says so and everything else works |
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
| `POSTER_*`, `TEXT_*` | Optional feed cards, see [below](#feed-cards-optional) |

`.env` is ignored by git, so your settings and tokens stay local. Docker Compose passes it to the container, and `server.py` reads it too when run without Docker. Restart the server after changing it.

The Kindle has two settings of its own, in `run.sh` (see step 3). The layout is in `PANELS`, `dashboard/server.py`: each card draws inside its box, so moving or resizing one means changing its box.

## 2. Run the server

### With Docker (recommended)

```bash
docker compose up -d --build
```

The page and the image are then on port 80 of that machine. The build runs the test suite and stops if it fails. Tasks are kept in `./data`, which survives rebuilds.

For Docker settings that only apply to your machine (extra volumes or networks, such as joining the network of the API that feeds the cards), create a `compose.override.yaml` next to `compose.yaml`: Docker Compose merges it automatically, and it's ignored by git.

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

## Feed cards (optional)

The two cards on the right and at the bottom aren't tied to any service: each one calls a URL you choose and draws the item it gets back. Point them at films and software projects, or at games and motivational quotes. Set in `.env`:

| Variable | Meaning |
|---|---|
| `POSTER_URL` | Full URL for the big card with an image. Empty: no card data |
| `POSTER_TOKEN` | Optional. Sent as `Authorization: Bearer <token>` |
| `POSTER_LABEL` | The card's title (default `CINE`) |
| `TEXT_URL`, `TEXT_TOKEN`, `TEXT_LABEL` | The same for the wide text card at the bottom (default title `TECH`) |

Each URL must answer `GET` with one JSON item, usually a random one. The contract, with examples, is in [`docs/openapi.yaml`](docs/openapi.yaml):

```json
{"title": "Blade Runner", "subtitle": "1982", "image": "/posters/blade-runner.jpg", "text": "…"}
```

Only `title` is required. The poster card draws `image` (absolute or relative to the URL) and `title · subtitle`; the text card draws `title`, `subtitle` and two lines of `text`. The token only goes to the feed's own origin, never to images on other hosts. If a request fails, the card repeats the last good item. The client is `dashboard/feed.py`.

## Development

```bash
python3 dashboard/test_server.py
```

```bash
python3 dashboard/server.py --once /tmp/check.png
```

The first command runs the tests, which need no internet. The second renders one image to check a design change.

`snapshot()` gathers all the data (weather, time, tasks, feeds) and `render(snapshot, theme)` is a pure function, so the whole image can be tested without a network. The project's terms are in [`GLOSSARY.md`](GLOSSARY.md) and design decisions in [`docs/adr/`](docs/adr/).

## Known limitations

- The server must be reachable at 00:01. If it isn't, the Kindle retries for a few minutes, keeps the previous image and tries again the next night.
- Only the power button wakes the Kindle 4 from suspend; the centre button only refreshes while it's awake.
- `powerd rtcWakeup` doesn't wake the Kindle 4, so the daily mode sets the alarm in `/sys/class/rtc/rtc1/wakealarm` directly.
- The Kindle 4's BusyBox 1.7.2 has a `wget` without timeout or overwrite and no `nohup`; `run.sh` works around all three.

## Files

| Path | Purpose |
|---|---|
| `dashboard/` | Server: image and API (`server.py`), tasks (`tasks.py`), feed client (`feed.py`), tests (`test_server.py`) |
| `web/` | Tasks page for the phone, with its manifest and icons |
| `kindle/dashboard/` | KUAL extension (`run.sh`, `menu.json`, `config.xml`) |
| `data/` | Created at runtime: `tasks.db`. Not in git |
| `logo/` | Logo files and usage guide ([`logo/GUIA.md`](logo/GUIA.md)) |
| `docs/` | README screenshot, feed contract (`openapi.yaml`) and design decisions (`adr/`) |
| `GLOSSARY.md` | The project's terms |
