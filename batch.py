"""Process a whole folder:  python batch.py samples/   [--retry-failed]
Status per file: QUEUED (not finished), DONE (stored with a route), FAILED (reason saved)."""
import argparse
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from perception.intake import intake, sha256_of
from perception.pipeline import process_record

TABLE = """CREATE TABLE IF NOT EXISTS batch_files (
    path TEXT PRIMARY KEY, sha TEXT, status TEXT NOT NULL, reason TEXT, route TEXT, record TEXT, updated TEXT)"""


def _store_hook():
    try:
        from store.records import save_record        # B: save_record(connection, record)
        return save_record
    except ImportError:
        return None


def _mark(conn, path, status, reason=None, route=None, record=None):
    conn.execute("UPDATE batch_files SET status=?, reason=?, route=?, record=?, updated=? WHERE path=?",
                 (status, reason, route, record, datetime.now(timezone.utc).isoformat(timespec="seconds"), path))
    conn.commit()


def run(folder: str, db: str = "caveat_batch.db", retry_failed: bool = False, process=process_record) -> dict:
    start = time.time()
    conn = sqlite3.connect(db)
    conn.execute(TABLE)
    files = sorted(p for p in Path(folder).rglob("*") if p.is_file() and not p.name.startswith("."))
    for p in files:                                  # queue everything first, so a stop loses nothing
        path = str(p.resolve())
        try:
            sha = sha256_of(p)
        except OSError:
            sha = ""
        old = conn.execute("SELECT sha, status FROM batch_files WHERE path=?", (path,)).fetchone()
        if old is None or old[0] != sha or (retry_failed and old[1] == "FAILED"):
            conn.execute("INSERT OR REPLACE INTO batch_files (path, sha, status) VALUES (?, ?, 'QUEUED')", (path, sha))
    conn.commit()

    s = {"files": len(files), "accepted": 0, "review": 0, "failed": 0, "duplicates": 0, "skipped": 0}
    save = _store_hook()
    wanted = {str(p.resolve()) for p in files}
    s["skipped"] = sum(1 for path, status in conn.execute("SELECT path, status FROM batch_files")
                       if path in wanted and status != "QUEUED")
    queue = [r for r in conn.execute("SELECT path, sha FROM batch_files WHERE status='QUEUED' ORDER BY path")
             if r[0] in wanted]
    try:
        for n, (path, sha) in enumerate(queue, 1):
            try:
                check = intake(path)
                if not check.ok:
                    raise ValueError(check.reason)
                twin = conn.execute("SELECT path FROM batch_files WHERE sha=? AND status='DONE' AND path!=?",
                                    (sha, path)).fetchone()
                if twin:
                    _mark(conn, path, "DONE", f"duplicate of {Path(twin[0]).name}")
                    s["duplicates"] += 1
                    continue
                record = process(path)
                if str(record.get("unsupported_reason") or "").startswith("The file could not be processed"):
                    raise ValueError(record["unsupported_reason"])
                if save:
                    save(conn, record)
                _mark(conn, path, "DONE", None, record["route"], json.dumps(record, ensure_ascii=False))
                s["accepted" if record["route"] == "AUTO_ACCEPT" else "review"] += 1
            except Exception as e:  # noqa: BLE001  one bad file must not stop the batch
                conn.rollback()
                _mark(conn, path, "FAILED", str(e) or type(e).__name__)
                s["failed"] += 1
            print(f"{n}/{len(queue)} {Path(path).name}", flush=True)
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to continue.")
    finally:
        conn.close()
    s["seconds"] = round(time.time() - start, 1)
    return s


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--db", default="caveat_batch.db")
    ap.add_argument("--retry-failed", action="store_true")
    a = ap.parse_args()
    if not Path(a.folder).is_dir():
        raise SystemExit(f"Not a folder: {a.folder}")
    s = run(a.folder, a.db, a.retry_failed)
    print(f"{s['files']} files: {s['accepted']} accepted, {s['review']} sent to review, {s['failed']} failed, "
          f"{s['duplicates']} duplicates skipped, {s['skipped']} already finished. Total time {s['seconds']} s.")
