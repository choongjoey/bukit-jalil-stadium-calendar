"""Remember each source's last successful events, so one failed fetch doesn't drop its shows."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .models import RawEvent, SourceConfig, SourceMethod

MAX_AGE = timedelta(days=7)


@dataclass
class LastGood:
    """Per-source snapshots. With no path, nothing is loaded or saved."""

    path: Path | None = None
    entries: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None) -> LastGood:
        if path is None or not path.exists():
            return cls(path)
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            entries = {}
        return cls(path, entries if isinstance(entries, dict) else {})

    def remember(self, source: SourceConfig, events: list[RawEvent], run_at: datetime) -> None:
        self.entries[source.id] = {
            "url": source.url,
            "saved_at": run_at.isoformat(),
            "events": [_to_dict(event) for event in events],
        }

    def recall(
        self, source: SourceConfig, run_at: datetime
    ) -> tuple[list[RawEvent], datetime] | None:
        """Events and their age, unless missing, too old, or saved for a different URL."""
        try:
            entry = self.entries[source.id]
            saved_at = datetime.fromisoformat(entry["saved_at"])
            if entry["url"] != source.url or run_at - saved_at > MAX_AGE:
                return None
            events = [_from_dict(item) for item in entry["events"]]
        except (KeyError, TypeError, ValueError):
            return None
        return (events, saved_at) if events else None

    def save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, ensure_ascii=False), encoding="utf-8")


def _to_dict(event: RawEvent) -> dict[str, Any]:
    data = asdict(event)
    del data["raw"]
    data["start"] = event.start.isoformat() if event.start else None
    data["end"] = event.end.isoformat() if event.end else None
    return data


def _from_dict(data: dict[str, Any]) -> RawEvent:
    values = dict(data)
    values["method"] = SourceMethod(values["method"])
    for key in ("start", "end"):
        values[key] = datetime.fromisoformat(values[key]) if values[key] else None
    return RawEvent(**values)
