"""Store analysis snapshots in SQLite. Keep JPEG evidence outside of the DB."""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(os.getenv("FINDDESK_DATA") or Path(__file__).resolve().parent).resolve()
DB = ROOT / "database" / "events.db"
EVIDENCE = ROOT / "evidence"
KEY = re.compile(r"[0-9a-f]{64}")
IMAGE = re.compile(r"(last|before_[0-9]+)\.jpg")


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
      CREATE TABLE IF NOT EXISTS runs(
        id TEXT PRIMARY KEY, created TEXT NOT NULL, source TEXT NOT NULL,
        object TEXT NOT NULL, summary TEXT NOT NULL, frames BLOB NOT NULL
      );
      CREATE TABLE IF NOT EXISTS events(
        run_id TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
        time REAL NOT NULL, event TEXT NOT NULL, zone TEXT, last_time REAL,
        last_zone TEXT, image TEXT, PRIMARY KEY(run_id, seq)
      );
    """)
    return conn


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def image_path(run, name):
    if not KEY.fullmatch(run) or not IMAGE.fullmatch(name):
        raise ValueError("無效的紀錄或影格名稱。")
    return EVIDENCE / run / name


def save(data, source, video):
    """Stable ID prevents duplicate writes on a Streamlit rerun; include file hash and actual detections."""
    summary = {k:v for k,v in data.items() if k not in ("pictures","frames","events","id")}
    summary.update(source=source, video_sha256=hashlib.sha256(video).hexdigest() if video is not None else None)
    frames = encode(data["frames"])
    summary["frames_sha256"] = hashlib.sha256(frames).hexdigest()
    run = hashlib.sha256(encode([summary, data["events"]])).hexdigest()
    for name, content in data["pictures"].items():
        path = image_path(run, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file() or path.read_bytes() != content:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(content)
            os.replace(tmp.name, path)
    with closing(connect()) as db, db:
        created = datetime.now().astimezone().isoformat(timespec="seconds")
        cur = db.execute("INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?,?)",
                         (run, created, source, data["object"], encode(summary).decode(), zlib.compress(frames)))
        if cur.rowcount:
            db.executemany("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                [(run, i, e["time"], e["event"], e["zone"], e["last_time"], e["last_zone"], e["image"])
                 for i,e in enumerate(data["events"])])
    return run


def recent():
    with closing(connect()) as db:
        return [dict(row) for row in db.execute(
            "SELECT id,created,source,object FROM runs ORDER BY rowid DESC")]


def load(run, full=False):
    if not KEY.fullmatch(run):
        raise ValueError("無效的紀錄編號。")
    with closing(connect()) as db:
        row = db.execute("SELECT summary FROM runs WHERE id=?", (run,)).fetchone()
        if not row:
            raise LookupError("查無這筆紀錄，請重新分析。")
        data = json.loads(row["summary"])
        data["events"] = [dict(e) for e in db.execute(
            "SELECT time,event,zone,last_time,last_zone,image FROM events WHERE run_id=? ORDER BY seq", (run,))]
        if full:
            stored = db.execute("SELECT frames FROM runs WHERE id=?", (run,)).fetchone()
            data["frames"] = json.loads(zlib.decompress(stored[0]))
            names = [e["image"] for e in data["events"] if e["image"]]
            if data["last"]:
                names.append("last.jpg")
            data["pictures"] = {name:image_path(run,name).read_bytes() for name in names}
    return data


def catalog():
    """Read only the searchable metadata, newest first. Preserve pre-upgrade IDs."""
    from finddesk_query import search_label
    with closing(connect()) as db:
        rows = db.execute("SELECT id,created,source,object,summary FROM runs ORDER BY rowid DESC")
        for row in rows:
            data = json.loads(row["summary"])
            entry = {key:row[key] for key in ("id","created","source","object")}
            entry["search_label"] = search_label(data)
            yield entry
