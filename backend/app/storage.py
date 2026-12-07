"""Local SQLite history for Zotero chat sessions."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ACTION_TITLES = {
    "query_wiki": "Vault 问答", "ingest_raw": "Ingest 待处理",
    "approve_ingest": "批准归档", "inspool": "问题归档",
}
NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class SessionStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with self.connection() as db:
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, engine TEXT NOT NULL,
                    cli_conversation_id TEXT, item_key TEXT, item_title TEXT,
                    created_at TEXT NOT NULL DEFAULT ({NOW}),
                    updated_at TEXT NOT NULL DEFAULT ({NOW})
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL, action TEXT, content TEXT NOT NULL,
                    thoughts_json TEXT, tools_json TEXT, approvals_json TEXT, zotero_context_json TEXT,
                    created_at TEXT NOT NULL DEFAULT ({NOW})
                );
                CREATE INDEX IF NOT EXISTS sessions_item ON sessions(item_key, updated_at);
                CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id, id);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def create(self, session_id, engine, item_key=None, item_title=None):
        stamp = timestamp()
        with self.connection() as db:
            db.execute(
                "INSERT OR IGNORE INTO sessions "
                "(id, title, engine, item_key, item_title, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session_id, "新会话", engine, item_key, item_title, stamp, stamp),
            )

    def list(self, item_key=None):
        with self.connection() as db:
            query = "SELECT * FROM sessions"
            params = ()
            if item_key is not None:
                query += " WHERE item_key = ?"
                params = (item_key,)
            return [dict(row) for row in db.execute(query + " ORDER BY updated_at DESC, rowid DESC", params)]

    def get(self, session_id, *, messages=True):
        with self.connection() as db:
            row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            if messages:
                result["messages"] = [
                    self.decode_message(row) for row in db.execute(
                        "SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)
                    )
                ]
            return result

    @staticmethod
    def decode_message(row):
        return {
            (key.removesuffix("_json") if key.endswith("_json") else key):
            (json.loads(value) if key.endswith("_json") and value is not None else value)
            for key, value in dict(row).items()
        }

    def append(self, session_id, role, content, *, action=None, thoughts=None, tools=None,
               approvals=None, zotero_context=None):
        with self.connection() as db:
            if role == "user":
                context = zotero_context or {}
                first = not db.execute(
                    "SELECT 1 FROM messages WHERE session_id = ? LIMIT 1", (session_id,)
                ).fetchone()
                if first:
                    title = " ".join(content.split())[:48] or ACTION_TITLES.get(action, "新会话")
                    db.execute(
                        "UPDATE sessions SET title = CASE WHEN title = '新会话' THEN ? ELSE title END, "
                        "item_key = COALESCE(item_key, ?), item_title = COALESCE(item_title, ?) WHERE id = ?",
                        (title, context.get("item_key"), context.get("title"), session_id),
                    )
            encoded = [None if value is None else json.dumps(value, ensure_ascii=False)
                       for value in (thoughts, tools, approvals, zotero_context)]
            db.execute(
                """INSERT INTO messages
                (session_id, role, action, content, thoughts_json, tools_json, approvals_json, zotero_context_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, role, action, content, *encoded),
            )
            db.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (timestamp(), session_id))

    def set_conversation(self, session_id, conversation_id):
        with self.connection() as db:
            db.execute("UPDATE sessions SET cli_conversation_id = ? WHERE id = ?", (conversation_id, session_id))

    def rename(self, session_id, title):
        with self.connection() as db:
            return bool(db.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?", (title, timestamp(), session_id)
            ).rowcount)

    def delete(self, session_id):
        with self.connection() as db:
            return bool(db.execute("DELETE FROM sessions WHERE id = ?", (session_id,)).rowcount)
