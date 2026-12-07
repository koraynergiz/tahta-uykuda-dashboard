"""Users, passwords and login tokens (standard library only).

Beginner note
-------------
* Passwords are never stored. We store a *hash* made with PBKDF2-SHA256
  (200 000 rounds + random salt). Even we cannot read the password back.
* After login the server gives a signed *token*. The browser sends it with
  every request. The signature (HMAC) proves the server created it, so it
  cannot be forged without the secret key.
* Roles:  viewer  < teacher < admin
    - viewer : can look at dashboards and reports
    - teacher: + Teacher Mode commands and "report wrong decision"
    - admin  : + timetables, boards, settings, users, measurements, training
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Optional

from .db import Database

ROLES = {"viewer": 1, "teacher": 2, "admin": 3}
TOKEN_TTL_S = 12 * 3600
ITERATIONS = 200_000


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def hash_token(token: str) -> str:
    """Board tokens are random 32-byte values, so a fast hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()


def load_or_create_secret(data_dir: Path, configured: str = "") -> bytes:
    if configured:
        return configured.encode()
    path = data_dir / "secret.key"
    if path.is_file():
        return path.read_bytes()
    key = secrets.token_bytes(32)
    path.write_bytes(key)
    path.chmod(0o600)
    return key


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(secret: bytes, username: str, role: str, ttl: int = TOKEN_TTL_S) -> str:
    body = _b64(json.dumps({"u": username, "r": role, "exp": int(time.time()) + ttl}).encode())
    sig = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(secret: bytes, token: str) -> Optional[dict]:
    try:
        body, sig = token.split(".")
    except ValueError:
        return None
    expected = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    data = json.loads(_unb64(body))
    if data.get("exp", 0) < time.time():
        return None
    return data


def has_role(role: str, required: str) -> bool:
    return ROLES.get(role, 0) >= ROLES[required]


def create_user(db: Database, username: str, password: str, role: str) -> int:
    if role not in ROLES:
        raise ValueError("invalid role")
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    return db.insert("users", {"username": username.strip(), "password_hash": hash_password(password),
                               "role": role, "created_at": time.time()})


def ensure_initial_admin(db: Database, data_dir: Path, demo_password: Optional[str] = None) -> Optional[str]:
    """Create the first admin if there are no users. Returns the generated password (shown once)."""
    if db.scalar("SELECT COUNT(*) FROM users", default=0):
        return None
    password = demo_password or secrets.token_urlsafe(9)
    create_user(db, "admin", password, "admin")
    note = data_dir / "initial-admin-password.txt"
    note.write_text(f"username: admin\npassword: {password}\nChange it after the first login.\n")
    note.chmod(0o600)
    return password


class LoginLimiter:
    """Slow down password guessing: max 5 failures per username per 5 minutes."""

    def __init__(self, limit: int = 5, window_s: int = 300):
        self.limit, self.window = limit, window_s
        self.failures: dict[str, list[float]] = {}

    def allowed(self, key: str) -> bool:
        now = time.time()
        self.failures[key] = [t for t in self.failures.get(key, []) if now - t < self.window]
        return len(self.failures[key]) < self.limit

    def fail(self, key: str) -> None:
        self.failures.setdefault(key, []).append(time.time())

    def reset(self, key: str) -> None:
        self.failures.pop(key, None)
