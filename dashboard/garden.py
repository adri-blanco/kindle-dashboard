"""digital-garden: una película o serie y un proyecto tech al azar (ver GLOSSARY.md).
Si la API falla, se repite el último resultado bueno; sin ninguno, o sin url, None."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from PIL import Image

WIKILINK = re.compile(r"\[\[([^|\]]+)(?:\|([^\]]*))?\]\]")


@dataclass(frozen=True)
class Film:
    title: str
    year: str
    poster: Image.Image | None  # en grises; None si no hay o está fuera del vault


@dataclass(frozen=True)
class Tech:
    name: str
    repo: str
    kind: str
    lang: str
    stars: int | None
    about: str


class Garden:
    def __init__(self, url: str | None, token: str = "", vault: Path | None = None):
        self.url, self.token, self.vault = url, token, vault
        self._film: Film | None = None  # último resultado bueno de cada uno
        self._tech: Tech | None = None

    def film(self) -> Film | None:
        d = self._get("/media/rand")
        if d and "title" in d:
            self._film = Film(re.sub(r"\s*\(\d{4}\)$", "", str(d["title"])),  # la nota puede llevar el año
                              str(d.get("year") or ""), self._poster(d.get("poster")))
        return self._film

    def tech(self) -> Tech | None:
        d = self._get("/tech/rand")
        if d and "title" in d:
            self._tech = Tech(re.sub(r"\s*\([^)]*\)$", "", str(d["title"])),  # "nodeterm (eneskirca)" -> "nodeterm"
                              str(d.get("repo") or ""), str(d.get("kind") or ""), unlink(d.get("language")),
                              d.get("stars") if isinstance(d.get("stars"), int) else None,
                              str(d.get("description") or d.get("summary") or ""))
        return self._tech

    def _get(self, path):
        """GET con el token; None si no hay url o falla (red, 4xx/5xx, JSON)."""
        if not self.url:
            return None
        try:
            req = urllib.request.Request(f"{self.url}{path}", headers={"Authorization": f"Bearer {self.token}"})
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            print(f"digital-garden {path}: {e}", file=sys.stderr)
            return None

    def _poster(self, link):
        m = WIKILINK.fullmatch(str(link or ""))
        if not (m and self.vault):
            return None
        path = (self.vault / m[1]).resolve()
        if not (path.is_relative_to(self.vault.resolve()) and path.is_file()):  # nunca fuera del vault
            return None
        try:
            return Image.open(path).convert("L")
        except OSError:
            return None


def unlink(v):  # "[[Languages/TypeScript|TypeScript]]" -> "TypeScript"
    m = WIKILINK.fullmatch(str(v or ""))
    return (m[2] or m[1].rsplit("/", 1)[-1]) if m else str(v or "")
