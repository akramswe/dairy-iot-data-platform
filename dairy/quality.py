import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ("event_id", "farm_id", "cow_id", "event_ts", "temperature_c",
          "activity_steps", "rumination_minutes", "water_liters")
RANGES = {"temperature_c": (30, 45), "activity_steps": (0, 10000),
          "rumination_minutes": (0, 60), "water_liters": (0, 50)}


def validate(row: dict) -> dict:
    if not isinstance(row, dict):
        raise ValueError("expected a JSON object")
    clean = {}
    for key in FIELDS[:3]:
        val = row.get(key)
        if not isinstance(val, str) or not val.strip() or len(val) > 200:
            raise ValueError(f"invalid {key}")
        clean[key] = val.strip()
    try:
        ts = datetime.fromisoformat(row["event_ts"].replace("Z", "+00:00"))
        if ts.utcoffset() is None:
            raise ValueError("timezone required")
        clean["event_ts"] = ts.astimezone(timezone.utc).isoformat()
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid event_ts; expected timezone-aware ISO 8601") from exc
    for key, (low, high) in RANGES.items():
        val = row.get(key)
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not low <= val <= high or not math.isfinite(val):
            raise ValueError(f"{key} outside accepted range [{low}, {high}]")
        if key in ("activity_steps", "rumination_minutes") and not isinstance(val, int):
            raise ValueError(f"{key} must be an integer")
        clean[key] = val
    return clean


@dataclass
class Batch:
    rows: list[dict]
    rejected: list[dict]
    duplicates: int
    total: int


def read_batch(path: Path) -> Batch:
    seen = {}
    rejected = []
    duplicates = total = 0
    with path.open(encoding="utf-8") as stream:
        for total, line in enumerate(stream, 1):
            try:
                row = validate(json.loads(line))
                key = row["event_id"]
                if key in seen:
                    if seen[key] != row:
                        raise ValueError("conflicting duplicate event_id; first valid record retained")
                    duplicates += 1
                else:
                    seen[key] = row
            except (ValueError, TypeError) as exc:
                rejected.append({"line": total, "reason": str(exc), "raw": line.rstrip("\n")})
    return Batch(list(seen.values()), rejected, duplicates, total)


def write_rejections(path: Path, batch: Batch) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for row in batch.rejected:
            out.write(json.dumps(row) + "\n")
