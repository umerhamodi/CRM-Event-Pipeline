"""Incremental synthetic CRM events to SQL sales metrics."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone

FIELDS = ("event_id", "deal_id", "event_time", "stage", "amount_cents")
STAGES = {"lead", "qualified", "proposal", "won", "lost"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  event_id TEXT PRIMARY KEY NOT NULL,
  deal_id TEXT NOT NULL, event_time TEXT NOT NULL,
  stage TEXT NOT NULL CHECK(stage IN ('lead','qualified','proposal','won','lost')),
  amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0)
);
CREATE INDEX IF NOT EXISTS ix_deal_time ON events(deal_id, event_time DESC, event_id DESC);
CREATE TABLE IF NOT EXISTS quarantine (
  fingerprint TEXT PRIMARY KEY NOT NULL, reason TEXT NOT NULL, raw_row TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS current_deals AS
SELECT deal_id,event_time,stage,amount_cents FROM (
 SELECT *, ROW_NUMBER() OVER(PARTITION BY deal_id
               ORDER BY event_time DESC,event_id DESC) AS rank
 FROM events
) WHERE rank=1;
"""
def parse(row):
    event_id, deal_id, when, stage, amount = [(row.get(key) or "").strip() for key in FIELDS]
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", x) for x in (event_id, deal_id)):
        raise ValueError("invalid identifier")
    stage = stage.lower()
    if stage not in STAGES:
        raise ValueError("unknown stage")
    if not re.fullmatch(r"[0-9]{1,12}", amount):
        raise ValueError("amount must be nonnegative integer cents")
    try:
        ts = datetime.fromisoformat(when.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            raise ValueError()
        ts = ts.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        raise ValueError("invalid timestamp or missing timezone") from None
    return event_id, deal_id, ts, stage, int(amount)

def ingest(db, path, stats):
    db.execute("BEGIN IMMEDIATE")
    with db, open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("Missing CSV headers: " + ", ".join(sorted(set(FIELDS) - set(reader.fieldnames or ()))))
        for row in reader:
            stats["read"] += 1
            try:
                event = parse(row)
                prior = db.execute("SELECT * FROM events WHERE event_id=?", (event[0],)).fetchone()
                if prior is not None:
                    if prior != event:
                        raise ValueError("event ID reused with different content")
                    stats["duplicate"] += 1
                    continue
                most_recent = db.execute("SELECT max(event_time) FROM events WHERE deal_id=?", (event[1],)).fetchone()[0]
                if most_recent is not None and most_recent > event[2]:
                    stats["late"] += 1
                db.execute("INSERT INTO events VALUES (?,?,?,?,?)", event)
                stats["inserted"] += 1
            except ValueError as error:
                reason = str(error)
                raw = json.dumps({field: row.get(field) for field in FIELDS}, sort_keys=True)
                key = hashlib.sha256(f"{reason}:{raw}".encode()).hexdigest()
                db.execute("INSERT OR IGNORE INTO quarantine VALUES(?,?,?)", (key, reason, raw))
                stats["rejected"] += 1

def report(db):
    funnel = dict.fromkeys(("lead","qualified","proposal","won","lost"), 0)
    funnel.update(db.execute("SELECT stage,COUNT(DISTINCT deal_id) FROM events GROUP BY stage").fetchall())
    counts = dict(db.execute("SELECT stage,COUNT(*) FROM current_deals GROUP BY stage").fetchall())
    closed = counts.get("won",0) + counts.get("lost",0)
    total_open = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM current_deals WHERE stage IN ('lead','qualified','proposal')").fetchone()[0]
    return {"events": db.execute("SELECT count(*) FROM events").fetchone()[0],
            "quarantined_distinct": db.execute("SELECT count(*) FROM quarantine").fetchone()[0],
            "funnel_deals_ever_at_stage": funnel, "current_stage_counts": counts,
            "open_pipeline_cents": total_open,
            "closed_win_rate": round(counts.get("won",0) / closed, 4) if closed else None}

def run(paths, db_path):
    db = sqlite3.connect(db_path)
    try:
        db.executescript(SCHEMA)
        stats = dict(read=0, inserted=0, duplicate=0, late=0, rejected=0)
        for path in paths:
            ingest(db, path, stats)
        return {"batch": stats, "metrics": report(db)}
    finally:
        db.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--db", default="crm.sqlite")
    args = parser.parse_args()
    print(json.dumps(run(args.files,args.db), indent=2))

