"""One local, transactional store. Only the Windows profile can unseal its master key."""

import ctypes as ct
import json
import sqlite3
from contextlib import contextmanager
from ctypes import wintypes as win
from pathlib import Path

from nacl.secret import SecretBox
from nacl.utils import random


class Blob(ct.Structure):
    _fields_ = [("size", win.DWORD), ("data", ct.c_void_p)]


def protect(data, unlock=False):
    memory = ct.create_string_buffer(data)
    original = Blob(len(data), ct.addressof(memory))
    result = Blob()
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    fn = crypt.CryptUnprotectData if unlock else crypt.CryptProtectData
    if not fn(ct.byref(original), None, None, None, None, 1, ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(result.data, result.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(result.data))


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


class Vault:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=4)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS mail(
                seq INTEGER PRIMARY KEY, room TEXT NOT NULL, ident TEXT NOT NULL,
                outgoing INTEGER NOT NULL, stamp INTEGER NOT NULL, body BLOB NOT NULL,
                opened INTEGER NOT NULL, state TEXT NOT NULL,
                UNIQUE(room, ident)
            );
            CREATE INDEX IF NOT EXISTS shelf ON mail(room, seq);
            CREATE TABLE IF NOT EXISTS queue(
                seq INTEGER PRIMARY KEY, room TEXT NOT NULL, ident TEXT NOT NULL,
                category TEXT NOT NULL, body BLOB NOT NULL, due REAL NOT NULL, expires INTEGER NOT NULL,
                tries INTEGER NOT NULL DEFAULT 0, UNIQUE(room, ident)
            );
            CREATE INDEX IF NOT EXISTS ready ON queue(room, due);
        """)
        with self.db:
            row = self.db.execute("SELECT v FROM meta WHERE k='master'").fetchone()
            if row:
                master = protect(row[0], True)
            else:
                if any(
                    self.db.execute("SELECT 1 FROM " + t + " LIMIT 1").fetchone()
                    for t in ("meta", "mail", "queue")
                ):
                    raise ValueError("缺少本机数据保护信息")
                master = random(SecretBox.KEY_SIZE)
                self.db.execute(
                    "INSERT INTO meta VALUES('master',?)", (protect(master),)
                )
        self.box = SecretBox(master)

    def seal(self, value):
        return bytes(self.box.encrypt(encode(value)))

    def read(self, record):
        return json.loads(self.box.decrypt(record))

    def get(self, name, default=None):
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (name,)).fetchone()
        return self.read(row[0]) if row else default

    def put(self, name, value):
        if name == "master":
            raise ValueError("reserved")
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES(?,?)", (name, self.seal(value))
        )

    @contextmanager
    def write(self):
        with self.db:
            yield

    def rows(self, room, before=None, limit=30):
        result = self.db.execute(
            "SELECT seq,ident,stamp,outgoing,opened,state,body FROM mail "
            "WHERE room=? AND seq<? ORDER BY seq DESC LIMIT ?",
            (room, before or 2**63 - 1, limit),
        )
        return [self.unpack(row) for row in result]

    def unpack(self, row):
        fields = dict(row)
        body = self.read(fields.pop("body"))
        return {**fields, **body}

    def letter(self, room, ident):
        data = self.db.execute(
            "SELECT * FROM mail WHERE room=? AND ident=?", (room, ident)
        ).fetchone()
        return self.unpack(data) if data else None

    def opened(self, room, ident):
        with self.db:
            self.db.execute(
                "UPDATE mail SET opened=1 WHERE room=? AND ident=?", (room, ident)
            )

    def count(self, room):
        return self.db.execute(
            "SELECT COUNT(*) FROM mail WHERE room=? AND opened=0", (room,)
        ).fetchone()[0]

    def pending(self, room):
        return self.db.execute(
            "SELECT COUNT(*) FROM queue WHERE room=? AND category='letter'", (room,)
        ).fetchone()[0]

    def next_unread(self, room):
        row = self.db.execute(
            "SELECT ident FROM mail WHERE room=? AND opened=0 ORDER BY seq LIMIT 1",
            (room,),
        ).fetchone()
        return row[0] if row else None

    def insert_mail(self, room, ident, outgoing, stamp, body):
        result = self.db.execute(
            "INSERT OR IGNORE INTO mail(room,ident,outgoing,stamp,body,opened,state) VALUES(?,?,?,?,?,?,?)",
            (
                room,
                ident,
                int(outgoing),
                stamp,
                self.seal(body),
                int(outgoing),
                "pending" if outgoing else "in",
            ),
        )
        return bool(result.rowcount)

    def answer(self, room, ident):
        return self.get("reply:" + room + ":" + ident, False)

    def queue(self, room, name, category, content, due, expires):
        self.db.execute(
            "INSERT OR REPLACE INTO queue(room,ident,category,body,due,expires) "
            "VALUES(?,?,?,?,?,?)",
            (room, name, category, self.seal(content), due, expires),
        )

    def close(self):
        self.db.close()
