"""Database lifecycle and credential primitives."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def now():
    return datetime.now(UTC)


def timestamp():
    return now().isoformat(timespec="milliseconds")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = secrets.token_hex(16) if salt is None else salt
    key = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=1,
        maxmem=64 * 1024 * 1024,
    )
    return f"{salt}:{key.hex()}"


@contextmanager
def transaction(db, write=False):
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def demo_login_path(db_path):
    return Path(db_path).with_suffix(".demo-login.json")


def ensure_demo_login(db_path):
    path = demo_login_path(db_path)
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        credentials = {
            "admin_username": "admin",
            "admin_password": secrets.token_urlsafe(24),
            "judge_codes": ["AX-" + secrets.token_urlsafe(20) for _ in range(5)],
            "code_key": secrets.token_urlsafe(32),
        }
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(credentials, file, indent=2)
            file.write("\n")
        return credentials


class Storage:
    def __init__(self, path, code_key, demo=False, draft_demo=False):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        self.demo = demo
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY)")
            for migration in sorted((ROOT / "migrations").glob("*.sql")):
                with transaction(db, write=True):
                    if db.execute(
                        "SELECT 1 FROM migrations WHERE name=?", (migration.name,)
                    ).fetchone():
                        continue
                    block = ""
                    for line in migration.read_text().splitlines(keepends=True):
                        block += line
                        if sqlite3.complete_statement(block):
                            db.execute(block)
                            block = ""
                    db.execute("INSERT INTO migrations VALUES (?)", (migration.name,))
            with transaction(db, write=True):
                mode = ("demo-draft" if draft_demo else "demo") if demo else "normal"
                db.execute(
                    "CREATE TABLE IF NOT EXISTS instance_mode (mode TEXT PRIMARY KEY)"
                )
                saved = db.execute("SELECT mode FROM instance_mode").fetchone()
                if saved and saved["mode"] != mode:
                    raise ValueError(
                        "Use separate database files for demo and normal mode"
                    )
                db.execute("INSERT OR IGNORE INTO instance_mode VALUES (?)", (mode,))
                initialized = db.execute("SELECT 1 FROM contest").fetchone() is not None
                credentials = None
                if demo and not initialized:
                    credentials = ensure_demo_login(self.path)
                if demo and not code_key:
                    if credentials is None:
                        with demo_login_path(self.path).open(encoding="utf-8") as file:
                            credentials = json.load(file)
                    code_key = credentials["code_key"]
                if len(code_key) < 32:
                    raise ValueError("AX_CODE_KEY must contain at least 32 characters")
                self.code_key = code_key.encode()
                if initialized:
                    return
                if demo:
                    from seed import seed

                    seed(
                        db,
                        now(),
                        self.hash_code,
                        password_hash,
                        credentials,
                        draft_demo,
                    )
                else:
                    username = os.environ.get("AX_ADMIN_USER", "").strip()
                    password = os.environ.get("AX_ADMIN_PASSWORD", "")
                    if not username or not 16 <= len(password) <= 256:
                        raise ValueError(
                            "Set AX_ADMIN_USER and a 16–256 character AX_ADMIN_PASSWORD for initial setup"
                        )
                    stamp = timestamp()
                    from datetime import timedelta

                    end = (now() + timedelta(days=14)).isoformat(
                        timespec="milliseconds"
                    )
                    db.execute(
                        "INSERT INTO contest VALUES (1,?,?,?,?,?,?)",
                        (
                            "2026 AX Challenge",
                            stamp,
                            end,
                            "draft",
                            0,
                            "AX Challenge 운영팀",
                        ),
                    )
                    db.execute(
                        "INSERT INTO admins(username,password_hash) VALUES (?,?)",
                        (username, password_hash(password)),
                    )
                    db.executemany(
                        "INSERT INTO categories(id,name,position) VALUES (?,?,?)",
                        [("A", "업무 개선 사례", 0), ("B", "업무 혁신 아이디어", 1)],
                    )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
        finally:
            db.close()

    def hash_code(self, code):
        return hmac.digest(self.code_key, code.encode(), "sha256").hex()
