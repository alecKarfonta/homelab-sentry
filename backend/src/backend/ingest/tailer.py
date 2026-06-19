"""Position-aware tailer.

Reads new bytes from a file, parses lines, advances a position file alongside
the source so restarts don't lose data or re-read.

Position files live under the worker data dir (default `/var/lib/sentry`), named
after the SHA-1 of the source path + inode, so log rotation is detected: if
inode differs from the position file's recorded inode, treat as a new file.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from backend.logging import get_logger


@dataclass
class Position:
    inode: int
    offset: int

    def to_json(self) -> str:
        return json.dumps({"inode": self.inode, "offset": self.offset})

    @classmethod
    def from_json(cls, s: str | None) -> "Position | None":
        if not s:
            return None
        try:
            d = json.loads(s)
        except (ValueError, TypeError):
            return None
        return cls(inode=int(d.get("inode", 0)), offset=int(d.get("offset", 0)))


class PositionTracker:
    """Reads + writes the position file for a given source path."""

    def __init__(self, source_path: str, state_dir: Path) -> None:
        self.source_path = source_path
        self.state_dir = state_dir
        slug = hashlib.sha1(source_path.encode("utf-8")).hexdigest()[:16]
        self.state_path = state_dir / f"tail-{slug}.json"

    def read(self) -> Position | None:
        if not self.state_path.exists():
            return None
        return Position.from_json(self.state_path.read_text())

    def write(self, pos: Position) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(pos.to_json())
        tmp.replace(self.state_path)


class FileTailer:
    """Async file tailer. Yields parsed lines."""

    def __init__(
        self,
        source_path: str,
        state_dir: Path,
        poll_interval: float = 0.5,
        follow: bool = True,
    ) -> None:
        self.source_path = source_path
        self.tracker = PositionTracker(source_path, state_dir)
        self.poll_interval = poll_interval
        self.follow = follow
        self._log = get_logger("ingest.tailer")
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def tail(self):  # type: ignore[override]
        """Yield raw lines (str) as they appear in the file."""
        # Wait for the file to exist if it doesn't yet.
        while not self._stop.is_set() and not os.path.exists(self.source_path):
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
            except asyncio.TimeoutError:
                pass
            if self._stop.is_set():
                return
        if self._stop.is_set():
            return

        pos = self.tracker.read()
        try:
            current_inode = os.stat(self.source_path).st_ino
        except FileNotFoundError:
            return

        if pos is None or pos.inode != current_inode:
            # New file (or first run) → start from end? No — for the motivating
            # investigation we want every line from the start of the current file.
            # If a position exists with a different inode, the file was rotated;
            # start from 0 of the new file.
            offset = 0 if pos is None or pos.inode != current_inode else pos.offset
            pos = Position(inode=current_inode, offset=offset)
            self._log.info("tailer_start", path=self.source_path, offset=offset)

        with open(self.source_path, "r", encoding="utf-8", errors="replace") as f:
            f.seek(pos.offset)
            while not self._stop.is_set():
                line = f.readline()
                if line:
                    pos.offset = f.tell()
                    self.tracker.write(pos)
                    yield line.rstrip("\n")
                    continue

                # Check for rotation.
                try:
                    stat = os.stat(self.source_path)
                except FileNotFoundError:
                    if not self.follow:
                        return
                    await asyncio.sleep(self.poll_interval)
                    continue
                if stat.st_ino != pos.inode:
                    # Rotated. Reopen the new file at offset 0.
                    self._log.info("tailer_rotated", path=self.source_path)
                    pos = Position(inode=stat.st_ino, offset=0)
                    f.close()
                    f = open(self.source_path, "r", encoding="utf-8", errors="replace")
                    continue
                if not self.follow:
                    return
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
                except asyncio.TimeoutError:
                    pass
