import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from .listing import same_home


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def key(row):
    return row["source"] + ":" + row["id"]


def merge(rows, records, baseline):
    """Keep per-source prices separate even when two ads describe the same home."""
    by_street = defaultdict(list)
    for item in records.values():
        by_street[item["last"]["address"]].append(item)
    known = {item["group"] for item in records.values()}
    new = set()
    for row in rows:
        uid = key(row)
        if uid not in records:
            candidates = {x["group"] for x in by_street[row["address"]]
                          if same_home(row, x["last"])}
            group = candidates.pop() if len(candidates) == 1 else uid
            records[uid] = dict(group=group, history=[], last=row)
            by_street[row["address"]].append(records[uid])
            if (row["source"], row["city"]) in baseline and group not in known:
                new.add(group)
            known.add(group)
        record = records[uid]
        if not row.get("stale"):
            record["last"] = row
        history = record["history"]
        if not row.get("stale") and (not history or history[-1][0] != row["seen"]):
            history.append([row["seen"], row["price"]])
    groups = defaultdict(list)
    for row in rows:
        rec = records[key(row)]
        changes = []
        for stamp, price in rec["history"]:
            if not changes or price != changes[-1][1]:
                changes.append([stamp, price])
        groups[rec["group"]].append(dict(row, changes=changes))
    result = []
    for group, offers in groups.items():
        offers.sort(key=lambda r: (r.get("stale", False), r["price"]))
        result.append(dict(offers=offers, new=group in new))
    return result


def export_sqlite(records, path=Path("houses.sqlite")):
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY, group_id TEXT NOT NULL, last_data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS prices (
                id TEXT, seen TEXT, price REAL NOT NULL, PRIMARY KEY(id, seen));
        """)
        for uid, record in records.items():
            db.execute("INSERT OR REPLACE INTO listings VALUES (?,?,?)",
                       (uid, record["group"], json.dumps(record["last"], ensure_ascii=False)))
            db.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?)",
                           ((uid, stamp, price) for stamp, price in record["history"]))
    db.close()
