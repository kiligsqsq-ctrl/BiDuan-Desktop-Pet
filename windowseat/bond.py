"""Pairing protocol and durable outbox. All transitions run on the GUI thread."""

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

from nacl.exceptions import CryptoError
from nacl.public import Box, PrivateKey, PublicKey
from nacl.secret import SecretBox
from vault import encode

DEFAULT_RELAY = (
    (Path(__file__).with_name("relay.txt")).read_text(encoding="utf-8").strip()
)
INVITE_SECONDS = 900
LETTER_DAYS = 7
MAX_CHARS = 420
ID = re.compile(r"[a-f0-9]{32}")


def relay_url(raw, local=False):
    raw = raw.strip().rstrip("/")
    parts = urlsplit(raw)
    if (
        len(raw) > 220
        or parts.username is not None
        or not parts.hostname
        or parts.path not in ("", "/pair")
        or parts.query
        or parts.fragment
        or any(c.isspace() for c in raw)
        or not re.fullmatch(r"[a-zA-Z0-9.:-]+", parts.netloc)
        or parts.scheme != "https"
        and not (local and parts.scheme == "http" and parts.hostname == "127.0.0.1")
    ):
        raise ValueError("请输入 HTTPS 中继地址，专用服务以 /pair 结尾")
    try:
        if parts.port == 0:
            raise ValueError
    except ValueError as exc:
        raise ValueError("中继端口不正确") from exc
    return raw


def dedicated_service(relay):
    try:
        return urlsplit(relay).path == "/pair"
    except ValueError:
        return False


def hash_bytes(tag, data, n=32):
    return hashlib.blake2b(data, digest_size=n, person=tag).digest()


def pack_invite(secret, expiry):
    data = expiry.to_bytes(4, "big") + secret
    check = hash_bytes(b"bd.check", data, 3)
    plain = base64.b32encode(data + check).decode().rstrip("=")
    return "BD1-" + "-".join(plain[i : i + 6] for i in range(0, len(plain), 6))


def parse_invite(raw, now):
    code = re.sub(r"[\s-]", "", raw.upper())
    if not re.fullmatch("BD1[A-Z2-7]{37}", code):
        raise ValueError("请粘贴完整的 BD1 邀请码")
    data = base64.b32decode(code[3:] + "===")
    if not hmac.compare_digest(hash_bytes(b"bd.check", data[:-3], 3), data[-3:]):
        raise ValueError("邀请码不完整，请让对方再复制一次")
    expiry = int.from_bytes(data[:4], "big")
    if not now < expiry <= now + INVITE_SECONDS + 120:
        raise ValueError("邀请码已过期或设备时间不准")
    return data[4:-3], expiry


def nickname(s):
    if not isinstance(s, str) or not 1 <= len(s.strip()) <= 12 or not s.isprintable():
        raise ValueError("昵称请用 1 到 12 个可见字符")
    return s.strip()


def valid_id(value):
    return isinstance(value, str) and bool(ID.fullmatch(value))


class Link:
    def __init__(self, vault, gestures, statuses, clock=time.time):
        self.v = vault
        self.db = vault.db
        self.gestures = set(gestures)
        self.statuses = set(statuses)
        self.clock = clock
        self.state = self.v.get("connection", {})
        self.events = []
        self._reset_keys()
        self.expire()

    def _reset_keys(self):
        self.box = self.gate = self.key = None
        if not self.state:
            return
        self.key = PrivateKey(bytes.fromhex(self.state["private"]))
        self.gate = SecretBox(
            hash_bytes(b"bd.invite", bytes.fromhex(self.state["secret"]))
        )
        if self.state.get("peer"):
            self.box = Box(self.key, PublicKey(bytes.fromhex(self.state["peer"])))

    @property
    def room(self):
        return self.state.get("room", "")

    @property
    def paired(self):
        return bool(self.state.get("mine") and self.state.get("theirs"))

    @property
    def topic(self):
        return self.state.get("channel", "")

    @property
    def code(self):
        if (
            not self.state
            or self.state["side"]
            or self.paired
            or self.state.get("peer")
        ):
            return ""
        return pack_invite(bytes.fromhex(self.state["secret"]), self.state["expires"])

    @property
    def fingerprint(self):
        if not self.box:
            return ""
        number = (
            int.from_bytes(hash_bytes(b"bd.compare", self.box.shared_key(), 8), "big")
            % 100000000
        )
        return f"{number // 10000:04d}  {number % 10000:04d}"

    def service_headers(self):
        state = self.state
        if not state.get("device") or not dedicated_service(state["relay"]):
            return {}
        return {
            "Authorization": "Bearer " + state["device"],
            "X-Biduan-Side": str(state["side"]),
            "X-Biduan-Invite": hash_bytes(
                b"bd.ticket", bytes.fromhex(state["secret"])
            ).hex(),
            "X-Biduan-Expiry": str(state["expires"]),
            "X-Biduan-Matched": "1" if self.paired else "0",
        }

    def _save(self):
        self.v.put("connection", self.state)

    def start(self, name, actor, relay=DEFAULT_RELAY, invite=None, local=False):
        if self.state:
            raise ValueError("请先结束上一次配对")
        name = nickname(name)
        relay = relay_url(relay, local)
        secret, expiry = (
            parse_invite(invite, self.clock())
            if invite is not None
            else (secrets.token_bytes(16), int(self.clock()) + INVITE_SECONDS)
        )
        channel = "bd1" + hash_bytes(b"bd.channel", secret, 21).hex()
        if self.v.get("retired:" + channel):
            raise ValueError("这个邀请已用过，请让对方重新创建")
        key = PrivateKey.generate()
        self.state = {
            "name": name,
            "actor": int(bool(actor)),
            "side": int(invite is not None),
            "relay": relay,
            "device": secrets.token_hex(32) if dedicated_service(relay) else "",
            "private": bytes(key).hex(),
            "self": bytes(key.public_key).hex(),
            "secret": secret.hex(),
            "expires": expiry,
            "channel": channel,
            "room": channel,
            "mine": False,
            "theirs": False,
            "peer": "",
            "peer_name": "",
            "status_rev": 0,
            "remote_rev": 0,
            "remote_until": 0,
            "remote": "",
            "peer_ready": False,
        }
        self._reset_keys()
        with self.db:
            self._save()
            self.enqueue_hello()
        self.events.append("link")

    def _post(self, name, category, payload, duration, delay=0):
        self.v.queue(
            self.room,
            name,
            category,
            payload,
            self.clock() + delay,
            int(self.clock()) + duration,
        )

    def enqueue_hello(self):
        s = self.state
        self._post(
            "hello",
            "hello",
            {
                "pub": s["self"],
                "name": s["name"],
                "actor": s["actor"],
                "expires": s["expires"],
            },
            INVITE_SECONDS,
        )

    def confirm(self):
        if not self.box or self.clock() >= self.state["expires"] or self.paired:
            raise ValueError("请等待有效的双人核对码")
        with self.db:
            self.state["mine"] = True
            self._post("confirm", "confirm", {}, INVITE_SECONDS + 120)
            self._ready()
            self._save()
        self.events.append("link")

    def _ready(self):
        if self.paired:
            self.db.execute(
                "DELETE FROM queue WHERE room=? AND category='hello'", (self.room,)
            )
            self._post("ready", "ready", {}, INVITE_SECONDS)

    def _retire(self):
        self.v.put("retired:" + self.topic, True)
        if self.paired:
            self.v.put(
                "archive:" + self.room,
                {"name": self.state["peer_name"], "date": int(self.clock())},
            )
            self.db.execute(
                "UPDATE mail SET state='stopped' WHERE room=? AND state IN ('pending','relay')",
                (self.room,),
            )
            self.v.put(
                "archives",
                list(dict.fromkeys([self.room] + self.v.get("archives", []))),
            )
        self.db.execute("DELETE FROM queue WHERE room=?", (self.room,))
        self.state = {}
        self._reset_keys()
        self._save()

    def end(self, remote=False):
        if not self.state:
            return None
        packet = None
        if self.paired and not remote:
            packet = self.wrap("end", {})
        with self.db:
            self._retire()
        self.events.append("remote_end" if remote else "ended")
        return packet

    def expire(self):
        if not self.state:
            return
        now = self.clock()
        if not self.paired and now >= self.state["expires"]:
            self.end()
            self.events.append("expired")
            return
        with self.db:
            expired = self.db.execute(
                "UPDATE mail SET state='expired' WHERE room=? AND ident IN "
                "(SELECT ident FROM queue WHERE room=? AND category='letter' AND expires<=?)",
                (self.room, self.room, now),
            )
            if expired.rowcount:
                self.events.append("mail")
            self.db.execute(
                "DELETE FROM queue WHERE room=? AND expires<=?", (self.room, now)
            )
            if self.state["remote"] and now >= self.state["remote_until"]:
                self.state["remote"] = ""
                self._save()
                self.events.append("status")

    def send(self, gesture="", body="", parent=""):
        body = body.strip()
        if not self.paired:
            raise ValueError("请先完成双方配对")
        if (
            not (body or gesture)
            or len(body) > MAX_CHARS
            or (gesture and gesture not in self.gestures)
        ):
            raise ValueError(f"请检查动作和纸条长度（上限 {MAX_CHARS} 字）")
        ident = secrets.token_hex(16)
        stamp = int(self.clock() * 1000)
        data = {"gesture": gesture, "body": body, "parent": parent}
        payload = {"id": ident, "stamp": stamp, **data}
        # Version 1.0 ignores unknown fields but rejects a new gesture identifier.
        if re.fullmatch(r"v[0-9]+", gesture):
            payload.update(gesture="letter", clip=gesture)
        self.wrap("letter", payload)
        with self.db:
            if parent:
                prev = self.v.letter(self.room, parent)
                if not prev or prev["outgoing"] or self.v.answer(self.room, parent):
                    raise ValueError("这封信已回抱或不属于当前配对")
                self.v.put("reply:" + self.room + ":" + parent, True)
            self.v.insert_mail(self.room, ident, True, stamp, data)
            self._post(
                ident,
                "letter",
                payload,
                86400 * LETTER_DAYS,
            )
        self.events.append("mail")
        return ident

    def share(self, status, until):
        if not self.paired:
            return
        if status and status not in self.statuses:
            raise ValueError("近况不可用")
        with self.db:
            self.state["status_rev"] += 1
            rev = self.state["status_rev"]
            self._post(
                "status",
                "status",
                {"rev": rev, "value": status, "until": int(until) if status else 0},
                3600,
            )
            self._save()

    def wrap(self, kind, content):
        obj = encode({"v": 1, "d": self.state["side"], "k": kind, "data": content})
        if kind == "hello":
            packet = "H" + base64.urlsafe_b64encode(self.gate.encrypt(obj)).decode()
        else:
            packet = "W" + base64.urlsafe_b64encode(self.box.encrypt(obj)).decode()
        if len(packet) > 4000:
            raise ValueError("内容超过加密信件长度")
        return packet

    def accept(self, packet):
        if (
            not self.state
            or not isinstance(packet, str)
            or not 50 < len(packet) <= 4000
        ):
            return
        if packet[0] not in ("H", "W") or (packet[0] == "W" and not self.box):
            return
        # Untrusted relay content is never interpreted as local paths, rich text or commands.
        try:
            box = self.gate if packet[0] == "H" else self.box
            raw = box.decrypt(
                base64.b64decode(packet[1:], altchars=b"-_", validate=True)
            )
            msg = json.loads(raw)
            if (
                not isinstance(msg, dict)
                or msg.get("v") != 1
                or msg.get("d") != 1 - self.state["side"]
                or not isinstance(msg.get("data"), dict)
                or not isinstance(msg.get("k"), str)
                or (packet[0] == "H") != (msg["k"] == "hello")
            ):
                return
            with self.db:
                self._apply(msg["k"], msg["data"])
        except (
            CryptoError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            RuntimeError,
            RecursionError,
        ):
            self.state = self.v.get("connection", {})
            self._reset_keys()

    def _apply(self, kind, data):
        s = self.state
        if not self.paired and self.clock() >= s["expires"]:
            return
        if kind == "hello":
            if self.paired or self.box or data["expires"] != s["expires"]:
                return
            pub = data["pub"]
            if (
                not isinstance(pub, str)
                or not re.fullmatch(r"[a-f0-9]{64}", pub)
                or pub == s["self"]
            ):
                return
            name = nickname(data["name"])
            if data["actor"] not in (0, 1):
                return
            self.box = Box(self.key, PublicKey(bytes.fromhex(pub)))
            s.update(peer=pub, peer_name=name, peer_actor=data["actor"])
            self._save()
            self.enqueue_hello()
            self.events.append("link")
        elif kind == "confirm":
            if not s["theirs"]:
                s["theirs"] = True
                self._ready()
                self._save()
                self.events.append("link")
            elif self.paired:
                self._post("ready", "ready", {}, INVITE_SECONDS)
        elif kind == "ready" and s["mine"]:
            # Ready can only be sent by the peer after they received our confirmation.
            if not s["theirs"]:
                s["theirs"] = True
                self._ready()
                self.events.append("link")
            s["peer_ready"] = True
            self.db.execute(
                "DELETE FROM queue WHERE room=? AND category='confirm'", (self.room,)
            )
            self._save()
        elif not self.paired:
            return
        elif kind == "end":
            self._retire()
            self.events.append("remote_end")
        elif kind == "letter":
            ident = data["id"]
            body = data["body"]
            stamp = data["stamp"]
            gesture = data["gesture"]
            clip = data.get("clip")
            if gesture == "letter" and isinstance(clip, str) and clip in self.gestures:
                gesture = clip
            parent = data["parent"]
            if (
                not valid_id(ident)
                or not isinstance(body, str)
                or len(body) > MAX_CHARS
                or not isinstance(gesture, str)
                or (gesture and gesture not in self.gestures)
                or not isinstance(parent, str)
                or (parent and not valid_id(parent))
                or not (body.strip() or gesture)
                or type(stamp) is not int
                or not 1_500_000_000_000 <= stamp <= 4_102_444_800_000
            ):
                return
            inserted = self.v.insert_mail(
                self.room,
                ident,
                False,
                stamp,
                {"body": body, "gesture": gesture, "parent": parent},
            )
            if inserted:
                self.events.append("incoming")
            self._ack(ident)
        elif kind == "ack":
            ids = data.get("ids")
            if (
                not isinstance(ids, list)
                or len(ids) > 40
                or not all(map(valid_id, ids))
            ):
                return
            changed = False
            for ident in ids:
                self.db.execute(
                    "DELETE FROM queue WHERE room=? AND category='letter' AND ident=?",
                    (self.room, ident),
                )
                changed |= bool(
                    self.db.execute(
                        "UPDATE mail SET state='received' WHERE room=? AND ident=? AND outgoing=1 AND state!='received'",
                        (self.room, ident),
                    ).rowcount
                )
            if changed:
                s["last_ack"] = int(self.clock())
                self._save()
                self.events.append("mail")
        elif kind == "status":
            rev, status, until = data["rev"], data["value"], data["until"]
            if (
                type(rev) is not int
                or not 0 < rev < 2**53
                or type(until) is not int
                or not isinstance(status, str)
                or status
                and status not in self.statuses
            ):
                return
            if rev > s["remote_rev"]:
                s.update(
                    remote_rev=rev,
                    remote_until=min(until, int(self.clock()) + 3600),
                    remote=status if until > self.clock() else "",
                )
                self._save()
                self.events.append("status")
            self._post("status_ack", "status_ack", {"rev": s["remote_rev"]}, 3600)
        elif kind == "status_ack" and data.get("rev") == s["status_rev"]:
            self.db.execute(
                "DELETE FROM queue WHERE room=? AND category='status'", (self.room,)
            )

    def _ack(self, ident):
        row = self.db.execute(
            "SELECT * FROM queue WHERE room=? AND category='ack' ORDER BY seq DESC LIMIT 1",
            (self.room,),
        ).fetchone()
        ids = self.v.read(row["body"])["ids"] if row else []
        if ident in ids:
            return
        if row and len(ids) < 40:
            # Replace with a new sequence so an in-flight publish cannot erase a newer batch.
            self.v.queue(
                self.room,
                row["ident"],
                "ack",
                {"ids": ids + [ident]},
                row["due"],
                row["expires"],
            )
        else:
            self._post(
                "a" + secrets.token_hex(16), "ack", {"ids": [ident]}, 86400, 0.35
            )

    def next_packet(self):
        if not self.state:
            return
        now = self.clock()
        row = self.db.execute(
            "SELECT * FROM queue WHERE room=? AND due<=? AND expires>? "
            "ORDER BY CASE category WHEN 'ready' THEN 0 WHEN 'ack' THEN 1 WHEN 'status_ack' THEN 1 "
            "WHEN 'letter' THEN 3 ELSE 2 END, tries, seq LIMIT 1",
            (self.room, now, now),
        ).fetchone()
        if row:
            # SQLite may reuse the last rowid after an ACK empties a 1.0 queue.
            # Match the sealed record as well, including for replaced status updates.
            ticket = (row["seq"], row["body"])
            return ticket, self.wrap(row["category"], self.v.read(row["body"]))

    def published(self, ticket):
        seq, body = ticket
        row = self.db.execute(
            "SELECT * FROM queue WHERE seq=? AND room=? AND body=?",
            (seq, self.room, body),
        ).fetchone()
        if not row:
            return
        category = row["category"]
        tries = row["tries"]
        with self.db:
            if category in ("ready", "ack", "status_ack"):
                self.db.execute("DELETE FROM queue WHERE seq=?", (seq,))
                return
            if category == "letter":
                if self.db.execute(
                    "UPDATE mail SET state='relay' WHERE room=? AND ident=? AND state='pending'",
                    (self.room, row["ident"]),
                ).rowcount:
                    self.events.append("mail")
                delays = (120, 1800, 10800, 25200, 39600)
            elif category == "status":
                delays = (120, 900, 1800)
            else:
                delays = (20, 60, 120, 240)
            self.db.execute(
                "UPDATE queue SET tries=tries+1,due=? WHERE seq=?",
                (self.clock() + delays[min(tries, len(delays) - 1)], seq),
            )

    def retry(self):
        with self.db:
            self.db.execute(
                "UPDATE queue SET due=? WHERE room=? AND due>? AND category IN ('letter','status')",
                (self.clock(), self.room, self.clock()),
            )

    def take_events(self):
        events = self.events
        self.events = []
        return set(events)
