import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path


def generate(path: Path, cows: int = 20, days: int = 14, seed: int = 42,
             start: str = "2025-01-01", inject_errors: bool = True) -> int:
    if cows < 1 or days < 1:
        raise ValueError("cows and days must be positive")
    rng = random.Random(seed)
    beginning = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    first = None
    with path.open("w", encoding="utf-8") as out:
        for offset in range(days * 24):
            timestamp = beginning + timedelta(hours=offset)
            for i in range(1, cows + 1):
                farm = f"farm-{(i - 1) % 3 + 1:02}"
                cow = f"cow-{i:04}"
                # Add a deliberately unusual period for a few simulated animals.
                unusual = i % 7 == 0 and offset // 24 == days // 2
                event = {
                    "event_id": f"{cow}-{timestamp:%Y%m%d%H}",
                    "farm_id": farm, "cow_id": cow,
                    "event_ts": timestamp.isoformat(),
                    "temperature_c": round(rng.gauss(38.5 + (1.3 if unusual else 0), 0.25), 2),
                    "activity_steps": max(0, int(rng.gauss(45 if unusual else 100, 25))),
                    "rumination_minutes": max(0, min(60, int(rng.gauss(10 if unusual else 23, 6)))),
                    "water_liters": round(max(0, rng.gauss(3.0, 1.0)), 2),
                }
                first = first or event.copy()
                out.write(json.dumps(event) + "\n")
                count += 1
        if inject_errors:
            out.write(json.dumps(first) + "\n")
            out.write(json.dumps({**first, "event_id": "bad-temperature", "temperature_c": 99}) + "\n")
            out.write(json.dumps({**first, "event_id": "bad-timestamp", "event_ts": "not-a-date"}) + "\n")
            out.write("{broken json\n")
            count += 4
    return count
