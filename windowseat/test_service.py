"""Only localhost. Exercise the optional two-device relay with independent Windows stores."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from bond import Link
from courier import Courier
from main import application
from motion import CLIPS, POOL
from PySide6.QtTest import QTest
from vault import Vault

SERVICE = Path(__file__).with_name("service") / "relay.mjs"


class TestService(unittest.TestCase):
    def setUp(self):
        self.app = application()
        self.stores = []
        self.transports = []
        self.base = Path(tempfile.mkdtemp(prefix="bd-pair-service-"))
        self.proc = None
        self.launch()

    def launch(self, port=0):
        self.proc = subprocess.Popen(
            [shutil.which("node"), str(SERVICE), "--test-stdin"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            env={
                **os.environ,
                "PORT": str(port),
                "BIDUAN_DB": str(self.base / "messages.sqlite"),
            },
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        line = self.proc.stdout.readline().strip()
        self.assertTrue(line.startswith("READY "))
        self.port = int(line.split()[1])
        self.url = f"http://127.0.0.1:{self.port}/pair"

    def close_service(self):
        if self.proc:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
            self.proc.stdout.close()
            self.assertEqual(self.proc.returncode, 0)
            self.proc = None

    def tearDown(self):
        for tx in self.transports:
            tx.shutdown()
            tx.deleteLater()
        self.app.processEvents()
        for v in self.stores:
            v.close()
        self.close_service()

    def wait(self, condition, seconds=15):
        end = time.monotonic() + seconds
        while not condition() and time.monotonic() < end:
            QTest.qWait(20)
        if not condition():
            self.fail(str([(t.note, t.failure) for t in self.transports]))

    def make(self, name, code=None):
        store = Vault(self.base / (name + ".db"))
        self.stores.append(store)
        link = Link(store, CLIPS, POOL)
        link.start(name, int(bool(code)), self.url, code, local=True)
        tx = Courier(link)
        self.transports.append(tx)
        return link, tx

    def test_isolation_ownership_restart_and_replay(self):
        count = 10
        hosts = [self.make("甲" + str(i)) for i in range(count)]
        self.wait(lambda: all(tx.online for _, tx in hosts))
        codes = [a.code for a, _ in hosts]
        guests = [self.make("乙" + str(i), c) for i, c in enumerate(codes)]
        self.wait(
            lambda: all(
                a.box and b.box for (a, _), (b, _) in zip(hosts, guests, strict=True)
            )
        )
        for (a, _), (b, _) in zip(hosts, guests, strict=True):
            self.assertEqual(a.fingerprint, b.fingerprint)
            a.confirm()
            b.confirm()
        self.wait(lambda: all(t.link.state["peer_ready"] for t in self.transports))
        third, dup = self.make("旁观设备", codes[0])
        self.wait(lambda: "占用" in dup.note or "占用" in dup.failure)
        self.assertFalse(third.paired or third.box)
        dup.pause(True)
        for i, (a, _) in enumerate(hosts):
            a.send("v1054", f"虚构内容{i}")
            a.share("工作", time.time() + 900)
        self.wait(lambda: all(a.state.get("last_ack") for a, _ in hosts))
        for i, (b, _) in enumerate(guests):
            self.assertEqual(b.v.count(b.room), 1)
            self.assertEqual(b.state["remote"], "工作")
            msg = b.v.rows(b.room)[0]
            self.assertEqual(msg["body"], f"虚构内容{i}")
            self.assertEqual(msg["gesture"], "v1054")
        a, tx = hosts[0]
        b, rx = guests[0]
        rx.pause(True)
        ident = a.send("hug", "掉线后的纸条")
        self.wait(lambda: a.v.letter(a.room, ident)["state"] == "relay")
        self.assertEqual(b.v.count(b.room), 1)
        for _, client in hosts + guests:
            client.pause(True)
        self.close_service()
        self.assertNotIn(
            "虚构内容".encode(), (self.base / "messages.sqlite").read_bytes()
        )
        self.launch(self.port)
        rx.pause(False)
        self.wait(lambda: b.v.count(b.room) == 2)
        tx.pause(False)
        self.wait(lambda: a.v.letter(a.room, ident)["state"] == "received")
        self.assertEqual(b.v.count(b.room), 2)
        self.assertTrue(all(b.v.count(b.room) == 1 for b, _ in guests[1:]))
        self.assertFalse(third.v.count(third.room))
        tx.break_pair()
        self.wait(lambda: not b.state)
        self.assertEqual(len(b.v.get("archives")), 1)
        self.assertTrue(all(b.paired for b, _ in guests[1:]))
