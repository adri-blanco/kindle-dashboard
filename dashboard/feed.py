"""Feed: any API that returns a random Item (contract in docs/openapi.yaml, see GLOSSARY.md).
If the API fails, the last good result is repeated; with none, or no url, None."""
from __future__ import annotations

import io
import json
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from PIL import Image

MAX_IMAGE = 5 * 1024 * 1024  # bytes


@dataclass(frozen=True)
class Item:
    title: str
    subtitle: str = ""
    text: str = ""
    image: Image.Image | None = None  # greyscale


class Feed:
    def __init__(self, url: str | None, token: str = ""):
        self.url, self.token = url, token
        self._last: Item | None = None

    def item(self) -> Item | None:
        if not self.url:
            return None
        try:
            d = json.loads(self._get(self.url))
            if not (isinstance(d, dict) and isinstance(d.get("title"), str) and d["title"].strip()):
                raise ValueError("missing title")
            self._last = Item(d["title"].strip(), str(d.get("subtitle") or ""), str(d.get("text") or ""),
                              self._image(d.get("image")))
        except (OSError, ValueError) as e:
            print(f"feed {self.url}: {e}", file=sys.stderr)
        return self._last

    def _get(self, url, limit=MAX_IMAGE):
        """The token only goes to the feed url's own origin: an image on another host never sees it."""
        same = urllib.parse.urlsplit(url)[:2] == urllib.parse.urlsplit(self.url)[:2]
        headers = {"Authorization": f"Bearer {self.token}"} if self.token and same else {}
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as r:
            body = r.read(limit + 1)
        if len(body) > limit:
            raise ValueError("response too large")
        return body

    def _image(self, link):
        """URL absolute or relative to the feed; if it fails, the Item has no image."""
        if not link:
            return None
        url = urllib.parse.urljoin(self.url, str(link))
        if urllib.parse.urlsplit(url).scheme not in ("http", "https"):  # no file:// or the like
            return None
        try:
            return Image.open(io.BytesIO(self._get(url))).convert("L")
        except (OSError, ValueError, Image.DecompressionBombError) as e:
            print(f"feed image {url}: {e}", file=sys.stderr)
            return None
