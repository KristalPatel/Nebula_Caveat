"""Process a whole folder:  python batch.py samples/   [--retry-failed]
Status per file: QUEUED (not finished), DONE (stored with a route), FAILED (reason saved)."""
import argparse
import json
import time
from pathlib import Path

import batch_state as BS
from perception.intake import intake, sha256_of
from perception.pipeline import process_record

def _store_hook():
    try:
        from store.records import save_record        # B: save_record(connection, record)
        return save_record
    except ImportError:
        return None


def run(folder: str, db: str = "caveat_batch.db", retry_failed: bool = False, process=process_record) -> dict:
    start = time.time()
    conn = BS.connect(db)
    files = sorted(p for p in Path(folder).rglob("*") if p.is_file() and not p.name.startswith("."))
    for p in files:                                  # queue everything first, so a stop loses nothing
        path = str(p.resolve())
        try:
            sha = sha256_of(p)
        except OSError:
            sha = ""
        BS.queue(conn, path, sha, retry_failed)
    conn.commit()

    s = {"files": len(files), "accepted": 0, "review": 0, "failed": 0, "duplicates": 0, "skipped": 0}
    save = _store_hook()
    wanted = {str(p.resolve()) for p in files}
    s["skipped"] = sum(1 for status in BS.status_of(conn, wanted).values() if status != "QUEUED")
    queue = [r for r in conn.execute("SELECT path, sha FROM batch_files WHERE status='QUEUED' ORDER BY path")
             if r[0] in wanted]
    try:
        for n, (path, sha) in enumerate(queue, 1):
            try:
                check = intake(path)
                if not check.ok:
                    raise ValueError(check.reason)
                twin = BS.twin_of(conn, sha, path)
                if twin:
                    BS.mark(conn, path, "DONE", f"duplicate of {Path(twin).name}")
                    s["duplicates"] += 1
                    continue
                record = process(path)
                if str(record.get("unsupported_reason") or "").startswith("The file could not be processed"):
                    raise ValueError(record["unsupported_reason"])
                if save and save(conn, record) is False:      # B: False means this doc_id is already stored
                    BS.mark(conn, path, "DONE", "duplicate record", record["route"])
                    s["duplicates"] += 1
                    continue
                BS.mark(conn, path, "DONE", None, record["route"], json.dumps(record, ensure_ascii=False))
                s["accepted" if record["route"] == "AUTO_ACCEPT" else "review"] += 1
            except Exception as e:  # noqa: BLE001  one bad file must not stop the batch
                conn.rollback()
                BS.mark(conn, path, "FAILED", str(e) or type(e).__name__)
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
