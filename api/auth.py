"""Local user credential store backed by SQLite + JSON snapshot (`registered_users.json`).

Supports standard email/password registration & sign-in as well as Continue with Google.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
from typing import Any

from api.excel_logger import utc_iso


class AuthStore:
    """Manages local user registration and authentication (local password + Google OAuth)."""

    def __init__(self, db_path: Path, json_backup_path: Path | None = None) -> None:
        self.db_path = db_path
        self.json_backup_path = json_backup_path or db_path.with_name("registered_users.json")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._sync_json_snapshot()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS auth_users (
                    user_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    signup_timestamp TEXT NOT NULL,
                    auth_provider TEXT NOT NULL DEFAULT 'local',
                    google_sub TEXT DEFAULT '',
                    avatar_url TEXT DEFAULT ''
                )"""
            )
            cols = {row[1] for row in conn.execute("PRAGMA table_info(auth_users)").fetchall()}
            if "auth_provider" not in cols:
                conn.execute("ALTER TABLE auth_users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'local'")
            if "google_sub" not in cols:
                conn.execute("ALTER TABLE auth_users ADD COLUMN google_sub TEXT DEFAULT ''")
            if "avatar_url" not in cols:
                conn.execute("ALTER TABLE auth_users ADD COLUMN avatar_url TEXT DEFAULT ''")
            conn.commit()

    def _sync_json_snapshot(self) -> None:
        """Persist sanitized registered user profiles locally in JSON alongside SQLite & Excel."""
        try:
            users = self.list_registered_users()
            tmp = self.json_backup_path.with_suffix(".tmp.json")
            tmp.write_text(json.dumps(users, indent=2), encoding="utf-8")
            tmp.replace(self.json_backup_path)
        except Exception:
            pass

    def list_registered_users(self) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                """SELECT user_id, name, email, auth_provider, avatar_url, signup_timestamp
                   FROM auth_users ORDER BY signup_timestamp DESC"""
            ).fetchall()
        return [
            {
                "user_id": r[0],
                "name": r[1],
                "email": r[2],
                "auth_provider": r[3] or "local",
                "avatar_url": r[4] or "",
                "signup_timestamp": r[5],
            }
            for r in rows
        ]

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return dk.hex()

    def register(self, name: str, email: str, password: str) -> dict[str, Any]:
        norm_email = email.strip().lower()
        with sqlite3.connect(self.db_path) as conn:
            existing = conn.execute("SELECT user_id FROM auth_users WHERE email = ?", (norm_email,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists")

            user_id = f"USR_{secrets.token_hex(4).upper()}"
            salt = secrets.token_hex(16)
            pw_hash = self._hash_password(password, salt)
            ts = utc_iso()
            conn.execute(
                """INSERT INTO auth_users
                   (user_id, name, email, password_hash, salt, signup_timestamp, auth_provider, google_sub, avatar_url)
                   VALUES (?, ?, ?, ?, ?, ?, 'local', '', '')""",
                (user_id, name.strip(), norm_email, pw_hash, salt, ts),
            )
            conn.commit()

        self._sync_json_snapshot()
        return {
            "user_id": user_id,
            "name": name.strip(),
            "email": norm_email,
            "signup_timestamp": ts,
            "auth_provider": "local",
            "avatar_url": "",
            "is_new_user": True,
            "token": secrets.token_urlsafe(24),
        }

    def authenticate(self, email: str, password: str) -> dict[str, Any]:
        norm_email = email.strip().lower()
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT user_id, name, email, password_hash, salt, auth_provider, avatar_url FROM auth_users WHERE email = ?",
                (norm_email,),
            ).fetchone()
        if not row:
            raise ValueError("Invalid email or password")

        user_id, name, em, stored_hash, salt, provider, avatar = row
        if provider == "google" and not stored_hash:
            raise ValueError("This email uses Continue with Google. Please sign in with Google.")
        cand_hash = self._hash_password(password, salt)
        if not hmac.compare_digest(cand_hash, stored_hash):
            raise ValueError("Invalid email or password")

        return {
            "user_id": user_id,
            "name": name,
            "email": em,
            "auth_provider": provider or "local",
            "avatar_url": avatar or "",
            "is_new_user": False,
            "token": secrets.token_urlsafe(24),
        }

    def google_signin(
        self,
        name: str,
        email: str,
        google_sub: str = "",
        avatar_url: str = "",
    ) -> dict[str, Any]:
        """Sign in or auto-register a Google user and persist locally."""
        norm_email = email.strip().lower()
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT user_id, name, email, signup_timestamp, avatar_url FROM auth_users WHERE email = ?",
                (norm_email,),
            ).fetchone()
            if row:
                user_id, existing_name, em, ts, existing_avatar = row
                final_name = name.strip() or existing_name
                final_avatar = avatar_url or existing_avatar or ""
                conn.execute(
                    "UPDATE auth_users SET name = ?, auth_provider = 'google', google_sub = ?, avatar_url = ? WHERE user_id = ?",
                    (final_name, google_sub, final_avatar, user_id),
                )
                conn.commit()
                self._sync_json_snapshot()
                return {
                    "user_id": user_id,
                    "name": final_name,
                    "email": em,
                    "signup_timestamp": ts,
                    "auth_provider": "google",
                    "avatar_url": final_avatar,
                    "is_new_user": False,
                    "token": secrets.token_urlsafe(24),
                }

            user_id = f"USR_{secrets.token_hex(4).upper()}"
            ts = utc_iso()
            conn.execute(
                """INSERT INTO auth_users
                   (user_id, name, email, password_hash, salt, signup_timestamp, auth_provider, google_sub, avatar_url)
                   VALUES (?, ?, ?, '', '', ?, 'google', ?, ?)""",
                (user_id, name.strip(), norm_email, ts, google_sub, avatar_url),
            )
            conn.commit()

        self._sync_json_snapshot()
        return {
            "user_id": user_id,
            "name": name.strip(),
            "email": norm_email,
            "signup_timestamp": ts,
            "auth_provider": "google",
            "avatar_url": avatar_url,
            "is_new_user": True,
            "token": secrets.token_urlsafe(24),
        }

    def ensure_demo_user(self, user_id: str, name: str, email: str, password: str) -> dict[str, Any] | None:
        """Create or update demo user cleanly without colliding on user_id or email."""
        norm_email = email.strip().lower()
        with sqlite3.connect(self.db_path) as conn:
            existing_by_email = conn.execute(
                "SELECT user_id FROM auth_users WHERE email = ?", (norm_email,)
            ).fetchone()
            if existing_by_email:
                return None
            existing_by_id = conn.execute(
                "SELECT user_id FROM auth_users WHERE user_id = ?", (user_id,)
            ).fetchone()
            salt = secrets.token_hex(16)
            pw_hash = self._hash_password(password, salt)
            ts = utc_iso()
            if existing_by_id:
                conn.execute(
                    "UPDATE auth_users SET name = ?, email = ?, password_hash = ?, salt = ? WHERE user_id = ?",
                    (name, norm_email, pw_hash, salt, user_id),
                )
                conn.commit()
                self._sync_json_snapshot()
                return None
            conn.execute(
                """INSERT INTO auth_users
                   (user_id, name, email, password_hash, salt, signup_timestamp, auth_provider)
                   VALUES (?, ?, ?, ?, ?, ?, 'local')""",
                (user_id, name, norm_email, pw_hash, salt, ts),
            )
            conn.commit()
        self._sync_json_snapshot()
        return {"user_id": user_id, "name": name, "email": norm_email, "signup_timestamp": ts}
