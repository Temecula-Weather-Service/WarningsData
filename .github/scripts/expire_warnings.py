#!/usr/bin/env python3
"""Remove expired warnings from the GeoJSON, CAP XML and plain-text feeds.

Prints the seconds until the next warning expires, or nothing if none are active.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

GEOJSON = Path("geojson/v1/warnings.geojson")
XML = Path("xml/v1/warnings.xml")
TEXT = Path("descriptions/v1/warnings.txt")

# A record starts with a headline line followed by its ID line.
RECORD_START = re.compile(r"^[^\n]+\nID: TWS-", re.M)


def parse(stamp):
    parsed = datetime.fromisoformat(stamp.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp has no UTC offset: {stamp}")
    return parsed


def prune_text(text, expired):
    starts = [m.start() for m in RECORD_START.finditer(text)]
    if not starts:
        return text
    separator = "\n-----\n"
    end = text.rfind(separator)
    if end < starts[-1]:
        raise ValueError("text feed: last record has no ----- separator")
    end += len(separator)
    header, footer = text[: starts[0]], text[end:]
    records = [text[a:b] for a, b in zip(starts, starts[1:] + [end])]
    kept = [r for r in records if re.search(r"^ID: (\S+)$", r, re.M)[1] not in expired]
    if len(kept) == len(records):
        return text
    if not kept:
        return header + "No active warnings.\n\n" + footer.lstrip("\n")
    return header + "".join(kept) + footer


def main():
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    data = json.loads(GEOJSON.read_text(encoding="utf-8"))

    active, expired = [], set()
    for feature in data["features"]:
        if parse(feature["properties"]["expires"]) <= now:
            expired.add(feature["properties"]["id"])
        else:
            active.append(feature)

    if expired:
        # Build every output before writing, so a parse error changes nothing.
        def keep_alert(match):
            found = re.search(r"<identifier>(.*?)</identifier>", match[0])
            return "" if found and found[1] in expired else match[0]

        xml = XML.read_text(encoding="utf-8")
        xml = re.sub(r"<alert>.*?</alert>", keep_alert, xml, flags=re.S)
        xml = re.sub(r'\bupdated="[^"]*"', f'updated="{stamp}"', xml, count=1)
        text = prune_text(TEXT.read_text(encoding="utf-8"), expired)

        data["features"] = active
        data["metadata"]["updated"] = stamp
        data["metadata"]["activeCount"] = len(active)

        GEOJSON.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        XML.write_text(xml, encoding="utf-8")
        TEXT.write_text(text, encoding="utf-8")

    if active:
        soonest = min(parse(f["properties"]["expires"]) for f in active)
        print(max(1, int((soonest - now).total_seconds()) + 1))


if __name__ == "__main__":
    main()
