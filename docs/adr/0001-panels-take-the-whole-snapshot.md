# 1. Panels take the whole Snapshot

Date: 2026-12-09 · Status: accepted

## Context

Every panel drawing function in `dashboard/server.py` (`clima`, `cine`, `tareas`, `tech`, `cuenta`) has the signature `(img, box, s, tema)` and receives the whole `Snapshot`. An architecture review proposed handing each panel only the field it draws, so a panel test wouldn't have to build every field.

## Decision

Keep passing the whole `Snapshot`. Don't introduce per-panel slices or a `Panel` dataclass for this.

## Why

- Each panel already reads exactly one field (`forecast`, `poster`, `tasks`, `text_card`, `now`), so there's no hidden coupling to remove.
- No test draws a panel on its own: panels are tested through `render(snap(...))`, and `snap()` fills every field with defaults. The setup cost the proposal targets doesn't exist.
- `render` is already pure and tested in both themes and with missing data.
- The deletion test fails: the change would move the "which field" knowledge from each panel's body into a declaration plus wiring in `render`, without concentrating anything.

## Revisit when

A panel needs its own tests outside `render`, a panel starts reading several fields, or panels get reused outside the Kindle image.
