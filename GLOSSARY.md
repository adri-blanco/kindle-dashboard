# Glossary

**Task**: one line of the to-do list, with an optional date. A dated task doesn't appear on the Kindle until that day. Stored in `data/tasks.db` (`dashboard/tasks.py`).

**Board**: which task goes where today, decided only by `Tasks.board(today, limit)` with the server's clock. The Kindle's TAREAS card and the phone page both draw it; neither filters or sorts on its own. It has three groups, each already sorted: undated tasks first in creation order, then dated ones by date, ties by creation order.

**shown**: tasks that are due and fit on the Kindle (the first `KINDLE_TASKS`, set in `server.py`).

**overflow**: tasks that are due but don't fit on the Kindle. The phone lists them under "no caben en el Kindle".

**later**: tasks with a future date. The phone lists them under "programadas"; they move to shown or overflow on their day.

**digital-garden**: the user's Obsidian vault and its API, the source of the Film and Tech cards. Read only through `Garden(url, token, vault)` in `dashboard/garden.py`. If a request fails, `Garden` repeats its last good result; with none yet (e.g. right after a restart) or no `url`, it returns `None` and the card says so.

**Film**: a random film or series from digital-garden (`GET /media/rand`): title, year and a greyscale poster read from the vault, never from outside it. Drawn on the CINE card.

**Tech**: a random saved project from digital-garden (`GET /tech/rand`): name, repo, kind, language, stars and a short description. Drawn on the TECH card.
