"""Prevent repeated discounts on recently repriced items."""

import contextlib
import json
import logging
import time
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

logger = logging.getLogger(__name__)


def _fingerprint(game: int, league: str, body: bytes, price: int, currency: str) -> str:
    identity = json.dumps([game, league, body.hex(), price, currency])
    return sha256(identity.encode()).hexdigest()


class DuplicateGuard:
    """Keep the pending copy local and persist only discounted fingerprints and paste times."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.recent: dict[str, float] = {}
        if path is not None:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.recent = {k: t for k, t in data.items() if isinstance(t, (int, float))}
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                logger.warning("Could not read duplicate history. Starting with an empty cache.")
        self.pending: tuple[int, str, bytes, int, str] | None = None
        self.opened = False
        self.duplicate = False
        self.confirm = False

    def _save(self) -> None:
        if self.path is None:
            return
        temp = None
        try:
            with NamedTemporaryFile("w", dir=self.path.parent, delete=False, encoding="utf-8") as file:
                temp = Path(file.name)
                json.dump(self.recent, file)
            temp.replace(self.path)
        except OSError:
            logger.warning("Could not save duplicate history. Protection continues in memory.")
            if temp is not None:
                with contextlib.suppress(OSError):
                    temp.unlink()

    def clear_copy(self) -> None:
        self.pending = None
        self.opened = self.duplicate = self.confirm = False

    def prepare(
        self, game: int, league: str, text: str, minutes: int, *, price: int, currency: str, force: bool
    ) -> None:
        self.clear_copy()
        now = time.time()
        active = {k: t for k, t in self.recent.items() if 0 <= now - t < minutes * 60}
        if len(active) != len(self.recent):
            self.recent = active
            self._save()
        body = "\n".join(
            line.strip() for line in text.splitlines() if line.strip() and not line.strip().lower().startswith("note:")
        )
        key = (game, league, sha256(body.encode()).digest(), price, currency)
        self.duplicate = not force and _fingerprint(*key) in self.recent
        if not self.duplicate:
            self.pending = key

    def pasted(self, price: int, currency: str | None, *, manual: bool) -> None:
        if self.pending is not None:
            game, league, body, _, original_currency = self.pending
            key = _fingerprint(game, league, body, price, currency or original_currency)
            self.recent[key] = time.time()
            self.pending = None
            self.duplicate = True
            self.confirm = manual
            self._save()
