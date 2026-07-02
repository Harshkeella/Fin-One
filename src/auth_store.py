from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
SQLITE_PATH = BASE_DIR / "finone_auth.sqlite3"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${digest.hex()}"


def _verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, expected = stored.split("$", 1)
    return hmac.compare_digest(_hash_password(password, salt).split("$", 1)[1], expected)


def _verify_google_credential(credential: str) -> dict:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise ValueError("Google login needs GOOGLE_CLIENT_ID in .env.")
    try:
        from google.auth.transport import requests as google_requests  # type: ignore
        from google.oauth2 import id_token  # type: ignore
    except Exception as exc:
        raise ValueError("Install google-auth to verify Google accounts.") from exc
    claims = id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)
    if not claims.get("email"):
        raise ValueError("Google account did not return an email address.")
    if not claims.get("email_verified"):
        raise ValueError("Google account email is not verified.")
    return claims


class AuthStore:
    def __init__(self):
        self.driver = "sqlite"
        self.conn = None
        self._lock = threading.RLock()
        self._connect()
        self.init_schema()

    def _connect(self):
        mysql_host = os.getenv("FINONE_MYSQL_HOST") or os.getenv("MYSQL_HOST")
        if mysql_host:
            try:
                import mysql.connector  # type: ignore

                self.conn = mysql.connector.connect(
                    host=mysql_host,
                    port=int(os.getenv("FINONE_MYSQL_PORT", os.getenv("MYSQL_PORT", "3306"))),
                    user=os.getenv("FINONE_MYSQL_USER", os.getenv("MYSQL_USER", "root")),
                    password=os.getenv("FINONE_MYSQL_PASSWORD", os.getenv("MYSQL_PASSWORD", "")),
                    database=os.getenv("FINONE_MYSQL_DATABASE", os.getenv("MYSQL_DATABASE", "fin_one")),
                    autocommit=True,
                    connection_timeout=10,
                )
                self.driver = "mysql"
                return
            except Exception:
                self.conn = None
                self.driver = "sqlite"
        self.conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

    def _fallback_to_sqlite(self):
        try:
            if self.conn:
                self.conn.close()
        except Exception:
            pass
        self.driver = "sqlite"
        self.conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_sqlite_schema()
        self._run_migrations()

    def _sql(self, sql: str) -> str:
        if self.driver == "mysql":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: tuple = ()):
        with self._lock:
            try:
                if self.driver == "mysql":
                    if hasattr(self.conn, "ping"):
                        self.conn.ping(reconnect=True, attempts=2, delay=0)
                    cursor = self.conn.cursor(buffered=True)
                else:
                    cursor = self.conn.cursor()
                cursor.execute(self._sql(sql), params)
                if self.driver == "sqlite":
                    self.conn.commit()
                return cursor
            except Exception:
                if self.driver == "mysql":
                    try:
                        self.conn.reconnect(attempts=2, delay=1)
                        cursor = self.conn.cursor(buffered=True)
                        cursor.execute(self._sql(sql), params)
                        return cursor
                    except Exception:
                        raise
                raise

    def fetchone(self, sql: str, params: tuple = ()):
        cursor = self.execute(sql, params)
        row = cursor.fetchone()
        if row is None:
            return None
        if self.driver == "mysql":
            columns = [desc[0] for desc in cursor.description]
            return dict(zip(columns, row))
        return dict(row)

    def init_schema(self):
        if self.driver == "mysql":
            self._init_mysql_schema()
        else:
            self._init_sqlite_schema()
        self._run_migrations()

    def _run_migrations(self):
        columns = self._table_columns("users")
        if "google_sub" not in columns:
            self.execute("ALTER TABLE users ADD COLUMN google_sub TEXT" if self.driver == "sqlite" else "ALTER TABLE users ADD COLUMN google_sub VARCHAR(255)")
        statement_columns = self._table_columns("user_statements")
        additions = {
            "storage_dir": ("TEXT", "TEXT"),
            "original_path": ("TEXT", "TEXT"),
            "cleaned_csv_path": ("TEXT", "TEXT"),
            "summary_json": ("TEXT", "JSON"),
            "selected": ("INTEGER NOT NULL DEFAULT 0", "TINYINT NOT NULL DEFAULT 0"),
            "updated_at": ("TEXT", "VARCHAR(40)"),
        }
        for name, (sqlite_type, mysql_type) in additions.items():
            if name not in statement_columns:
                column_type = mysql_type if self.driver == "mysql" else sqlite_type
                self.execute(f"ALTER TABLE user_statements ADD COLUMN {name} {column_type}")

    def _table_columns(self, table: str) -> set[str]:
        if self.driver == "mysql":
            rows = self.execute(f"SHOW COLUMNS FROM {table}").fetchall()
            return {row[0] for row in rows}
        rows = self.execute(f"PRAGMA table_info({table})").fetchall()
        return {row["name"] for row in rows}

    def _init_sqlite_schema(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                provider TEXT NOT NULL DEFAULT 'email',
                google_sub TEXT,
                password_hash TEXT,
                display_name TEXT,
                avatar_url TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY,
                nickname TEXT UNIQUE,
                plan TEXT NOT NULL DEFAULT 'free',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                theme TEXT NOT NULL DEFAULT 'dark',
                answer_mode TEXT NOT NULL DEFAULT 'proof',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_statements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                row_count INTEGER NOT NULL DEFAULT 0,
                storage_dir TEXT,
                original_path TEXT,
                cleaned_csv_path TEXT,
                summary_json TEXT,
                selected INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                statement_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                txn_date TEXT,
                description TEXT,
                reference_no TEXT,
                withdrawal REAL DEFAULT 0,
                deposit REAL DEFAULT 0,
                balance REAL DEFAULT 0,
                category TEXT,
                raw_json TEXT,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_session_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
        ]
        for statement in statements:
            self.execute(statement)

    def _init_mysql_schema(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS users (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                email VARCHAR(255) NOT NULL UNIQUE,
                provider VARCHAR(32) NOT NULL DEFAULT 'email',
                google_sub VARCHAR(255),
                password_hash VARCHAR(255),
                display_name VARCHAR(255),
                avatar_url TEXT,
                created_at VARCHAR(40) NOT NULL,
                updated_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_profiles (
                user_id BIGINT PRIMARY KEY,
                nickname VARCHAR(80) UNIQUE,
                plan VARCHAR(32) NOT NULL DEFAULT 'free',
                created_at VARCHAR(40) NOT NULL,
                updated_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS auth_sessions (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                user_id BIGINT NOT NULL,
                token VARCHAR(128) NOT NULL UNIQUE,
                created_at VARCHAR(40) NOT NULL,
                last_seen_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_settings (
                user_id BIGINT PRIMARY KEY,
                theme VARCHAR(32) NOT NULL DEFAULT 'dark',
                answer_mode VARCHAR(32) NOT NULL DEFAULT 'proof',
                created_at VARCHAR(40) NOT NULL,
                updated_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_statements (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                user_id BIGINT NOT NULL,
                filename VARCHAR(255) NOT NULL,
                row_count INT NOT NULL DEFAULT 0,
                storage_dir TEXT,
                original_path TEXT,
                cleaned_csv_path TEXT,
                summary_json JSON,
                selected TINYINT NOT NULL DEFAULT 0,
                updated_at VARCHAR(40),
                created_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS user_transactions (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                statement_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                txn_date VARCHAR(40),
                description TEXT,
                reference_no VARCHAR(255),
                withdrawal DOUBLE DEFAULT 0,
                deposit DOUBLE DEFAULT 0,
                balance DOUBLE DEFAULT 0,
                category VARCHAR(120),
                raw_json JSON,
                created_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS chat_sessions (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                user_id BIGINT NOT NULL,
                title VARCHAR(255) NOT NULL,
                created_at VARCHAR(40) NOT NULL,
                updated_at VARCHAR(40) NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS chat_messages (
                id BIGINT PRIMARY KEY AUTO_INCREMENT,
                chat_session_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                role VARCHAR(32) NOT NULL,
                content TEXT NOT NULL,
                created_at VARCHAR(40) NOT NULL
            )""",
        ]
        for statement in statements:
            self.execute(statement)

    def _ensure_profile_rows(self, user_id: int):
        now = _now()
        self.execute(
            "INSERT OR IGNORE INTO user_profiles (user_id, created_at, updated_at) VALUES (?, ?, ?)"
            if self.driver == "sqlite"
            else "INSERT IGNORE INTO user_profiles (user_id, created_at, updated_at) VALUES (?, ?, ?)",
            (user_id, now, now),
        )
        self.execute(
            "INSERT OR IGNORE INTO user_settings (user_id, created_at, updated_at) VALUES (?, ?, ?)"
            if self.driver == "sqlite"
            else "INSERT IGNORE INTO user_settings (user_id, created_at, updated_at) VALUES (?, ?, ?)",
            (user_id, now, now),
        )

    def _session_payload(self, user: dict, needs_nickname_setup: bool = False) -> dict:
        token = secrets.token_urlsafe(32)
        now = _now()
        self.execute("INSERT INTO auth_sessions (user_id, token, created_at, last_seen_at) VALUES (?, ?, ?, ?)", (user["id"], token, now, now))
        self._ensure_profile_rows(user["id"])
        return {
            "token": token,
            "user": self.get_user(user["id"]),
            "needs_nickname_setup": bool(needs_nickname_setup),
        }

    def login_email(self, email: str, password: str) -> dict:
        email = email.strip().lower()
        user = self.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        if not user:
            raise ValueError("No account found. Please sign up first.")
        if user.get("provider") != "email":
            raise ValueError("This account uses Google login.")
        if not _verify_password(password, user.get("password_hash")):
            raise ValueError("Invalid email or password.")
        return self._session_payload(user, needs_nickname_setup=False)

    def signup_email(self, email: str, password: str) -> dict:
        email = email.strip().lower()
        if len(password) < 6:
            raise ValueError("Password must be at least 6 characters.")
        if self.fetchone("SELECT id FROM users WHERE email = ?", (email,)):
            raise ValueError("An account already exists. Please login.")
        now = _now()
        cursor = self.execute(
            "INSERT INTO users (email, provider, password_hash, created_at, updated_at) VALUES (?, 'email', ?, ?, ?)",
            (email, _hash_password(password), now, now),
        )
        user = self.fetchone("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,))
        return self._session_payload(user, needs_nickname_setup=True)

    def auth_google(self, credential: str, mode: str) -> dict:
        claims = _verify_google_credential(credential)
        email = str(claims["email"]).strip().lower()
        google_sub = str(claims["sub"])
        display_name = str(claims.get("name") or email.split("@")[0])
        avatar_url = str(claims.get("picture") or "")
        user = self.fetchone("SELECT * FROM users WHERE google_sub = ? OR email = ?", (google_sub, email))
        if mode == "login" and not user:
            raise ValueError("No Google account found. Please sign up first.")
        if mode == "signup" and user:
            raise ValueError("This Google account is already signed up. Please login.")
        now = _now()
        if not user:
            cursor = self.execute(
                "INSERT INTO users (email, provider, google_sub, display_name, avatar_url, created_at, updated_at) VALUES (?, 'google', ?, ?, ?, ?, ?)",
                (email, google_sub, display_name, avatar_url, now, now),
            )
            user = self.fetchone("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,))
        elif user.get("provider") != "google":
            raise ValueError("This email already uses password login.")
        else:
            self.execute(
                "UPDATE users SET google_sub = ?, display_name = ?, avatar_url = ?, updated_at = ? WHERE id = ?",
                (google_sub, display_name, avatar_url, now, user["id"]),
            )
            user = self.fetchone("SELECT * FROM users WHERE id = ?", (user["id"],))
        return self._session_payload(user, needs_nickname_setup=(mode == "signup"))

    def get_user(self, user_id: int) -> dict:
        user = self.fetchone(
            """SELECT u.id, u.email, u.provider, u.display_name, u.avatar_url, p.nickname, p.plan
               FROM users u LEFT JOIN user_profiles p ON p.user_id = u.id WHERE u.id = ?""",
            (user_id,),
        )
        return user or {}

    def user_from_token(self, token: str | None) -> dict | None:
        if not token:
            return None
        row = self.fetchone("SELECT user_id FROM auth_sessions WHERE token = ?", (token,))
        if not row:
            return None
        self.execute("UPDATE auth_sessions SET last_seen_at = ? WHERE token = ?", (_now(), token))
        return self.get_user(row["user_id"])

    def nickname_available(self, nickname: str, user_id: int | None = None) -> bool:
        row = self.fetchone("SELECT user_id FROM user_profiles WHERE lower(nickname) = lower(?)", (nickname,))
        return row is None or (user_id is not None and int(row["user_id"]) == int(user_id))

    def set_nickname(self, user_id: int, nickname: str) -> dict:
        nickname = nickname.strip()
        if not (3 <= len(nickname) <= 30) or not nickname.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Nickname must be 3-30 characters using letters, numbers, hyphen or underscore.")
        if not self.nickname_available(nickname, user_id):
            raise ValueError("That nickname is already taken.")
        self._ensure_profile_rows(user_id)
        self.execute("UPDATE user_profiles SET nickname = ?, updated_at = ? WHERE user_id = ?", (nickname, _now(), user_id))
        return self.get_user(user_id)

    def store_statement(self, user_id: int, filenames: list[str], records: list[dict]):
        """Backward-compatible upload record. Prefer create_statement for saved files."""
        if not user_id:
            return
        filename = ", ".join(filenames)[:255] if filenames else "statement"
        row_count = len(records or [])
        now = _now()
        self.execute(
            "INSERT INTO user_statements (user_id, filename, row_count, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, filename, row_count, now, now),
        )

    def create_statement(
        self,
        user_id: int,
        filename: str,
        row_count: int,
        storage_dir: str,
        original_path: str,
        cleaned_csv_path: str,
        summary: dict | None = None,
        select: bool = True,
    ) -> dict:
        user_id = int(user_id or 0)
        now = _now()
        if select:
            self.execute("UPDATE user_statements SET selected = 0 WHERE user_id = ?", (user_id,))
        cursor = self.execute(
            """INSERT INTO user_statements
               (user_id, filename, row_count, storage_dir, original_path, cleaned_csv_path, summary_json, selected, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id,
                (filename or "statement")[:255],
                int(row_count or 0),
                storage_dir,
                original_path,
                cleaned_csv_path,
                json.dumps(summary or {}),
                1 if select else 0,
                now,
                now,
            ),
        )
        statement_id = int(cursor.lastrowid)
        return self.get_statement(user_id, statement_id) or {}

    def _statement_from_row(self, row) -> dict:
        if self.driver == "sqlite":
            item = dict(row)
        else:
            item = {
                "id": row[0],
                "user_id": row[1],
                "filename": row[2],
                "row_count": row[3],
                "storage_dir": row[4],
                "original_path": row[5],
                "cleaned_csv_path": row[6],
                "summary_json": row[7],
                "selected": row[8],
                "created_at": row[9],
                "updated_at": row[10],
            }
        summary_json = item.get("summary_json") or "{}"
        if isinstance(summary_json, dict):
            item["summary"] = summary_json
        else:
            try:
                item["summary"] = json.loads(summary_json)
            except Exception:
                item["summary"] = {}
        item["selected"] = bool(item.get("selected"))
        return item

    def list_statements(self, user_id: int) -> list[dict]:
        rows = self.execute(
            """SELECT id, user_id, filename, row_count, storage_dir, original_path, cleaned_csv_path,
                      summary_json, selected, created_at, updated_at
               FROM user_statements
               WHERE user_id = ?
               ORDER BY selected DESC, updated_at DESC, created_at DESC, id DESC""",
            (int(user_id or 0),),
        ).fetchall()
        statements = [self._statement_from_row(row) for row in rows]
        unique = []
        seen = set()
        for statement in statements:
            key = str(statement.get("filename") or "").strip().lower()
            key = key or str(statement.get("id"))
            if key in seen:
                continue
            seen.add(key)
            unique.append(statement)
        return unique

    def get_statement(self, user_id: int, statement_id: int) -> dict | None:
        rows = self.execute(
            """SELECT id, user_id, filename, row_count, storage_dir, original_path, cleaned_csv_path,
                      summary_json, selected, created_at, updated_at
               FROM user_statements
               WHERE user_id = ? AND id = ?""",
            (int(user_id or 0), int(statement_id)),
        ).fetchall()
        if not rows:
            return None
        return self._statement_from_row(rows[0])

    def update_statement_analysis(
        self,
        user_id: int,
        statement_id: int,
        row_count: int,
        cleaned_csv_path: str,
        summary: dict,
    ) -> dict | None:
        self.execute(
            """UPDATE user_statements
               SET row_count = ?, cleaned_csv_path = ?, summary_json = ?, updated_at = ?
               WHERE user_id = ? AND id = ?""",
            (
                int(row_count or 0),
                cleaned_csv_path,
                json.dumps(summary or {}),
                _now(),
                int(user_id or 0),
                int(statement_id),
            ),
        )
        return self.get_statement(user_id, statement_id)

    def selected_statement(self, user_id: int) -> dict | None:
        rows = self.execute(
            """SELECT id, user_id, filename, row_count, storage_dir, original_path, cleaned_csv_path,
                      summary_json, selected, created_at, updated_at
               FROM user_statements
               WHERE user_id = ? AND selected = 1
               ORDER BY updated_at DESC, id DESC LIMIT 1""",
            (int(user_id or 0),),
        ).fetchall()
        if not rows:
            return None
        return self._statement_from_row(rows[0])

    def find_statement_by_fingerprint(self, user_id: int, fingerprint: str) -> dict | None:
        fingerprint = str(fingerprint or "").strip()
        if not fingerprint:
            return None
        for statement in self.list_statements(user_id):
            summary = statement.get("summary") if isinstance(statement.get("summary"), dict) else {}
            if str(summary.get("fingerprint") or "") == fingerprint:
                return statement
        return None

    def select_statement(self, user_id: int, statement_id: int) -> dict | None:
        user_id = int(user_id or 0)
        statement = self.get_statement(user_id, int(statement_id))
        if not statement:
            return None
        now = _now()
        self.execute("UPDATE user_statements SET selected = 0 WHERE user_id = ?", (user_id,))
        self.execute(
            "UPDATE user_statements SET selected = 1, updated_at = ? WHERE user_id = ? AND id = ?",
            (now, user_id, int(statement_id)),
        )
        return self.get_statement(user_id, int(statement_id))

    def delete_statement(self, user_id: int, statement_id: int) -> dict | None:
        statement = self.get_statement(user_id, statement_id)
        if not statement:
            return None
        self.execute("DELETE FROM user_transactions WHERE user_id = ? AND statement_id = ?", (user_id, statement_id))
        self.execute("DELETE FROM user_statements WHERE user_id = ? AND id = ?", (user_id, statement_id))
        return statement

    def list_chat_sessions(self, user_id: int) -> list[dict]:
        rows = self.execute(
            "SELECT id, title, created_at, updated_at FROM chat_sessions WHERE user_id = ? ORDER BY updated_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()
        sessions = []
        for row in rows:
            item = dict(row) if self.driver == "sqlite" else {
                "id": row[0], "title": row[1], "created_at": row[2], "updated_at": row[3]
            }
            item["messages"] = self.list_chat_messages(user_id, int(item["id"]))
            sessions.append(item)
        return sessions

    def list_chat_messages(self, user_id: int, session_id: int) -> list[dict]:
        rows = self.execute(
            """SELECT role, content, created_at FROM chat_messages
               WHERE user_id = ? AND chat_session_id = ?
               ORDER BY id ASC LIMIT 200""",
            (user_id, session_id),
        ).fetchall()
        messages = []
        for row in rows:
            if self.driver == "sqlite":
                messages.append({"role": row["role"], "html": row["content"], "created_at": row["created_at"]})
            else:
                messages.append({"role": row[0], "html": row[1], "created_at": row[2]})
        return messages

    def upsert_chat_session(self, user_id: int, title: str, session_id: int | None = None) -> dict:
        now = _now()
        title = (title or "New conversation").strip()[:255]
        if session_id:
            existing = self.fetchone("SELECT id FROM chat_sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
            if existing:
                self.execute(
                    "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (title, now, session_id, user_id),
                )
                return {"id": session_id, "title": title, "updated_at": now}
        cursor = self.execute(
            "INSERT INTO chat_sessions (user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (user_id, title, now, now),
        )
        return {"id": cursor.lastrowid, "title": title, "updated_at": now}

    def add_chat_message(self, user_id: int, session_id: int, role: str, content: str) -> dict:
        if role not in {"user", "assistant"}:
            raise ValueError("Unsupported chat role.")
        session = self.fetchone("SELECT id FROM chat_sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
        if not session:
            session = self.upsert_chat_session(user_id, "New conversation")
            session_id = int(session["id"])
        now = _now()
        self.execute(
            "INSERT INTO chat_messages (chat_session_id, user_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, user_id, role, content, now),
        )
        self.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ? AND user_id = ?",
            (now, session_id, user_id),
        )
        return {"chat_session_id": session_id, "role": role, "html": content, "created_at": now}

    def replace_chat_messages(self, user_id: int, session_id: int, title: str, messages: list[dict]) -> dict:
        session = self.upsert_chat_session(user_id, title, session_id)
        sid = int(session["id"])
        self.execute("DELETE FROM chat_messages WHERE user_id = ? AND chat_session_id = ?", (user_id, sid))
        for message in messages[-200:]:
            role = str(message.get("role", "assistant"))
            content = str(message.get("html", ""))[:50000]
            if content:
                self.add_chat_message(user_id, sid, role, content)
        return {
            "id": sid,
            "title": title,
            "updated_at": _now(),
            "messages": self.list_chat_messages(user_id, sid),
        }

    def delete_chat_session(self, user_id: int, session_id: int) -> bool:
        existing = self.fetchone("SELECT id FROM chat_sessions WHERE id = ? AND user_id = ?", (session_id, user_id))
        if not existing:
            return False
        self.execute("DELETE FROM chat_messages WHERE user_id = ? AND chat_session_id = ?", (user_id, session_id))
        self.execute("DELETE FROM chat_sessions WHERE user_id = ? AND id = ?", (user_id, session_id))
        return True
