# Glossary

**Task**: one line of the to-do list, with an optional date. A dated task doesn't appear on the Kindle until that day. Stored in `data/tasks.db` (`dashboard/tasks.py`).

**Board**: which task goes where today, decided only by `Tasks.board(today, limit)` with the server's clock. The Kindle's TAREAS card and the phone page both draw it; neither filters or sorts on its own. It has three groups, each already sorted: undated tasks first in creation order, then dated ones by date, ties by creation order.

**shown**: tasks that are due and fit on the Kindle (the first `KINDLE_TASKS`, set in `server.py`).

**overflow**: tasks that are due but don't fit on the Kindle. The phone lists them under "no caben en el Kindle".

**later**: tasks with a future date. The phone lists them under "programadas"; they move to shown or overflow on their day.

**Feed**: any HTTP API that returns one Item per `GET`, as described in `docs/openapi.yaml`. Read only through `Feed(url, token)` in `dashboard/feed.py`. If a request fails, `Feed` repeats its last good Item; with none yet (e.g. right after a restart) or no `url`, it returns `None` and the card says so.

**Item**: what a Feed returns: `title`, and optionally `subtitle`, `text` and an `image` (loaded in greyscale).

**Poster card**: the big card on the right (`POSTER_*`, titled CINE by default): the Item's image and `title · subtitle`.

**Text card**: the wide card at the bottom (`TEXT_*`, titled TECH by default): the Item's title, subtitle and two lines of text.
