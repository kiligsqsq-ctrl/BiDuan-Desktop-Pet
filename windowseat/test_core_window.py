import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from bond import Link, relay_url
from motion import CLIPS, MANIFEST, PINK, POOL, STATUS_CLIPS
from vault import Vault
from verify_pack import verify_catalog


class StatusCatalog(unittest.TestCase):
    def test_only_reviewed_actions_are_rotated(self):
        verify_catalog(MANIFEST)
        for role, groups in enumerate((POOL, PINK)):
            empty = {name for name, pool in groups.items() if not pool}
            self.assertEqual(empty, {"洗澡", "上厕所"} if role else set())
        self.assertEqual(PINK["工作"], ["s7002"])
        self.assertEqual(PINK["无聊"], ["s2982"])
        self.assertTrue({"a7166", "a1217", "a1206"}.isdisjoint(POOL["工作"]))
        self.assertTrue({"a1482", "a13", "v6488"}.isdisjoint(PINK["吃饭"]))
        self.assertTrue({"a1489", "a1486", "v3470"}.isdisjoint(POOL["吃饭"]))
        self.assertNotIn("v10344", PINK["睡觉"])
        self.assertNotIn("v7361", PINK["难过"])
        self.assertNotIn("a60", POOL["难过"])
        self.assertNotIn("v6677", PINK["开心"])
        self.assertNotIn("v1045", PINK["生气"])
        self.assertNotIn("v10573", POOL["甜蜜"])
        self.assertTrue(set(STATUS_CLIPS).isdisjoint(CLIPS))


class Core(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="bd-unit-"))
        self.clock = time.time()
        self.stores = []
        self.a = self.make("a")
        self.b = self.make("b")

    def make(self, name):
        db = Vault(self.base / (name + ".db"))
        self.stores.append(db)
        return Link(db, CLIPS, POOL, lambda: self.clock)

    def tearDown(self):
        for db in self.stores:
            db.close()

    def introduce(self):
        a, b = self.a, self.b
        a.start("甲", 0)
        b.start("乙", 1, invite=a.code)
        a.accept(b.next_packet()[1])
        b.accept(a.next_packet()[1])
        self.assertTrue(a.fingerprint)
        self.assertEqual(a.fingerprint, b.fingerprint)

    def swap(self, a, b):
        for _ in range(25):
            changed = False
            for src, dst in ((a, b), (b, a)):
                ready = src.next_packet()
                if ready:
                    seq, payload = ready
                    src.published(seq)
                    dst.accept(payload)
                    changed = True
            if not changed:
                return
        self.fail("endless retry")

    def pair(self):
        self.introduce()
        a, b = self.a, self.b
        a.confirm()
        b.confirm()
        self.swap(a, b)
        self.assertTrue(a.paired and b.paired)

    def test_expired_invite_and_invalid_relay(self):
        self.a.start("甲", 0)
        code = self.a.code
        self.clock += 901
        self.a.expire()
        self.assertFalse(self.a.state)
        with self.assertRaises(ValueError):
            self.b.start("乙", 1, invite=code)
        for value in (
            "http://127.0.0.1:8000",
            "https://me:xx@example.test",
            "https://example.test/x",
            "ftp://x",
        ):
            with self.assertRaises(ValueError):
                relay_url(value)

    def test_consent_required_and_peer_is_pinned(self):
        self.introduce()
        a, b = self.a, self.b
        c = self.make("c")
        from bond import pack_invite

        self.assertEqual(a.code, "")
        original_invite = pack_invite(
            bytes.fromhex(a.state["secret"]), a.state["expires"]
        )
        c.start("丙", 1, invite=original_invite)
        a.accept(c.next_packet()[1])
        self.assertEqual(a.state["peer_name"], "乙")
        a.confirm()
        self.swap(a, b)
        self.assertFalse(a.paired or b.paired)
        with self.assertRaises(ValueError):
            a.send("hug")
        with self.assertRaises(ValueError):
            b.send("hug")
        b.confirm()
        self.swap(a, b)
        self.assertTrue(a.paired and b.paired)
        a.accept(c.next_packet()[1])
        self.assertEqual(a.state["peer_name"], "乙")

    def test_hundred_messages_duplicate_delivery_and_restart(self):
        self.pair()
        a, b = self.a, self.b
        ids = [a.send("flower", "测试" + str(i)) for i in range(100)]
        a.v.close()
        a = self.make("a")
        packets = []
        for _ in ids:
            seq, packet = a.next_packet()
            packets.append(packet)
            a.published(seq)
        for packet in reversed(packets):
            b.accept(packet)
            b.accept(packet)
        self.assertEqual(b.v.count(b.room), 100)
        self.assertEqual(a.v.letter(a.room, ids[0])["state"], "relay")
        b.v.close()
        b = self.make("b")
        self.clock += 1
        self.swap(a, b)
        self.assertTrue(all(a.v.letter(a.room, k)["state"] == "received" for k in ids))
        self.assertEqual(b.v.count(b.room), 100)
        for ident in ids:
            b.v.opened(b.room, ident)
        for packet in packets:
            b.accept(packet)
        self.assertEqual(b.v.count(b.room), 0)
        self.assertEqual(len(b.v.rows(b.room, limit=120)), 100)

    def test_lost_ack_and_retry(self):
        self.pair()
        a, b = self.a, self.b
        ident = a.send("hug")
        self.swap(a, b)
        self.clock += 1
        seq, _ = b.next_packet()
        b.published(seq)
        self.clock += 124
        self.swap(a, b)
        self.clock += 1
        self.swap(a, b)
        self.assertEqual(a.v.letter(a.room, ident)["state"], "received")
        self.assertEqual(b.v.count(b.room), 1)

    def test_ack_in_flight_must_not_remove_new_ack(self):
        self.pair()
        a, b = self.a, self.b
        a.send("hug")
        self.swap(a, b)
        self.clock += 1
        seq, _ = b.next_packet()
        key = a.send("pat")
        b.accept(a.next_packet()[1])
        b.published(seq)
        a.accept(b.next_packet()[1])
        self.assertEqual(a.v.letter(a.room, key)["state"], "received")

    def test_device_ack_before_relay_response_does_not_skip_next_letter(self):
        self.pair()
        a, b = self.a, self.b
        first = a.send("hug")
        late, token = a.next_packet()
        b.accept(token)
        self.clock += 1
        a.accept(b.next_packet()[1])
        self.assertEqual(a.v.letter(a.room, first)["state"], "received")
        second = a.send("pat")
        a.published(late)
        self.assertEqual(a.v.letter(a.room, second)["state"], "pending")
        self.assertIsNotNone(a.next_packet())
        self.swap(a, b)
        self.assertEqual(b.v.count(b.room), 2)

    def test_statuses_do_not_roll_back(self):
        self.pair()
        a, b = self.a, self.b
        a.share("工作", self.clock + 300)
        old = a.next_packet()[1]
        a.share("吃饭", self.clock + 120)
        b.accept(a.next_packet()[1])
        b.accept(old)
        self.assertEqual(b.state["remote"], "吃饭")
        self.clock += 121
        b.expire()
        self.assertFalse(b.state["remote"])
        b.accept(old)
        self.assertFalse(b.state["remote"])

    def test_archive_has_no_access_to_new_relationship(self):
        self.pair()
        a, b = self.a, self.b
        old = a.room
        key = a.send("hug", "不可转发")
        packet = a.next_packet()[1]
        b.accept(a.end())
        self.b = self.make("c")
        self.pair()
        self.assertNotEqual(a.room, old)
        self.assertEqual(a.v.letter(old, key)["state"], "stopped")
        self.assertFalse(a.next_packet())
        self.b.accept(packet)
        self.assertFalse(self.b.v.rows(self.b.room))
        self.assertFalse(a.v.rows(a.room))

    def test_privacy_and_limits(self):
        self.pair()
        a, b = self.a, self.b
        body = "抬头看看今晚的月亮"
        a.send("hug", body)
        _, token = a.next_packet()
        self.assertNotIn(body, token)
        b.accept("W" + "?" * 90)
        b.accept(token[:-7] + "1234567")
        self.assertFalse(b.v.count(b.room))
        a.v.db.execute("PRAGMA wal_checkpoint(FULL)")
        self.assertNotIn(body.encode(), (self.base / "a.db").read_bytes())
        key = a.send("flower", "面" * 420)
        self.assertTrue(key)
        with self.assertRaises(ValueError):
            a.send("flower", "面" * 421)
        with self.assertRaises(ValueError):
            a.send("custom-file")
        self.clock += 8 * 86400
        a.expire()
        self.assertEqual(a.v.letter(a.room, key)["state"], "expired")

    def test_transaction_failure_leaves_no_phantom_mail(self):
        self.pair()
        with (
            patch.object(self.a.v, "queue", side_effect=OSError("test")),
            self.assertRaises(OSError),
        ):
            self.a.send("hug")
        self.assertEqual(self.a.v.rows(self.a.room), [])

    def test_new_action_on_previous_catalog_keeps_message(self):
        self.pair()
        a, b = self.a, self.b
        b.gestures = {key for key in CLIPS if not key.startswith("v")}
        self.assertEqual(len(b.gestures), 220)
        ident = a.send("v1054", "今晚早点休息")
        self.assertEqual(a.v.pending(a.room), 1)
        self.swap(a, b)
        delivered = b.v.letter(b.room, ident)
        self.assertEqual(delivered["gesture"], "letter")
        self.assertEqual(delivered["body"], "今晚早点休息")
        self.clock += 1
        self.swap(a, b)
        self.assertEqual(a.v.letter(a.room, ident)["gesture"], "v1054")
        self.assertEqual(a.v.pending(a.room), 0)
        self.assertEqual(a.state["last_ack"], int(self.clock))

    def test_resend_expiry_and_oversize_payload(self):
        self.pair()
        a = self.a
        a.send("hug")
        a.published(a.next_packet()[0])
        self.assertFalse(a.next_packet())
        a.retry()
        self.assertTrue(a.next_packet())
        a.take_events()
        self.clock += 86400 * 8
        a.expire()
        self.assertIn("mail", a.take_events())
        self.assertFalse(a.next_packet())
        self.assertFalse(a.service_headers())
        with self.assertRaises(ValueError):
            a.send("hug", "x" * 421)
        self.assertEqual(a.v.pending(a.room), 0)

    def test_service_url_limits(self):
        self.assertEqual(
            relay_url("https://test.invalid/pair/"), "https://test.invalid/pair"
        )
        for bad in [
            "http://127.0.0.1:8080/pair",
            "https://test.invalid:0",
            "https://test.invalid/pair/other",
            "https://test.invalid:bad",
        ]:
            with self.assertRaises(ValueError):
                relay_url(bad)

    def test_restart_keeps_pair_and_reply_only_once(self):
        self.pair()
        a, b = self.a, self.b
        key = a.send("pat")
        self.swap(a, b)
        b.send("hug", parent=key)
        b.v.close()
        b = self.make("b")
        self.assertTrue(b.paired)
        with self.assertRaises(ValueError):
            b.send("hug", parent=key)
        self.assertTrue(b.v.answer(b.room, key))


if __name__ == "__main__":
    unittest.main(verbosity=2)
