import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import biduan_pet as pet
import companion
import stage


class StageTests(unittest.TestCase):
    def test_draw_all_actions(self):
        names = sum(stage.GROUPS.values(), [])
        self.assertEqual(len(names), 120)
        self.assertEqual(len(set(names)), 120)
        self.assertEqual(set(stage.STATUS), set(pet.STATUSES))
        self.assertTrue(all(set(pool) <= set(names) for pool in stage.STATUS.values()))
        for name in stage.SCENES:
            with self.subTest(name=name):
                first = stage.frame(name, False, 0, 96)
                second = stage.frame(name, False, 0.25, 96)
                pink = stage.frame(name, True, 0.25, 96)
                self.assertNotEqual(first.tobytes(), second.tobytes())
                self.assertNotEqual(second.tobytes(), pink.tobytes())
                for image in [first, second, pink]:
                    self.assertTrue(image.getbbox())
                    self.assertEqual(image.getchannel("A").getextrema(), (0, 255))

    def test_throw_stale_and_wall(self):
        trail = [(0, 50, 50), (0.08, 150, 40)]
        self.assertIsNone(companion.velocity(trail, 0.19))
        self.assertIsNone(companion.velocity([(0, 0, 0), (0.1, 2, 2)], 0.1))
        flight = companion.Flight(
            (300, 20), companion.velocity(trail, 0.09), (400, 360)
        )
        for _ in range(155):
            (x, y), done = flight.step(0.03)
            if done:
                break
        self.assertTrue(done and flight.impact)
        self.assertTrue(0 <= x <= 400)
        self.assertAlmostEqual(y, 360, delta=1)

    def test_release(self):
        self.assertEqual(companion.newer_release("0.5.0", "v0.10.0"), "v0.10.0")
        self.assertFalse(companion.newer_release("0.5.0", "0.5.0"))
        with self.assertRaises(ValueError):
            companion.newer_release("0.5.0", "v0.6.0/evil")

    def test_original_character_on_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps({"pet": {"status_source": "me"}}))
            store = pet.StateStore(path)
            self.assertEqual(store.data["pet"]["character"], "原版 GIF")
            self.assertEqual(store.data["pet"]["status_source"], "me")

    def test_live_action_and_return_to_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            alice = pet.StateStore(root / "a.json")
            bob = pet.StateStore(root / "b.json")
            folder = root / "share"
            alice.configure_sync_folder(folder)
            bob.configure_sync_folder(folder)
            alice.data["me"]["status"] = "工作"
            alice.add_interaction("我", "点播/牵手散步", "一起走走")
            seen = {}
            pet.exchange(folder, alice.make_sync_packet(), seen)
            own = next(folder.glob("*.json"))
            stamp = own.stat().st_mtime_ns
            pet.exchange(folder, alice.make_sync_packet(), seen)
            self.assertEqual(stamp, own.stat().st_mtime_ns)
            result = bob.sync_folder_once()
            app = object.__new__(pet.DesktopPetApp)
            app.store = bob
            app.scene_cache = {}
            app.scene = None
            app.dragging = False
            app.flight = app.pending_scene = app.panel = app.tray_icon = None
            app.phase = 0
            app.handle_sync_result(result)
            self.assertEqual(app.scene, "牵手散步")
            app.advance_animation(3600)
            self.assertIn(app.scene, stage.STATUS["工作"])
            self.assertEqual(bob.sync_folder_once()["interactions"], 0)
            self.assertEqual(
                pet.exchange(folder, alice.make_sync_packet(), seen)[1], ""
            )
            self.assertEqual(
                pet.exchange(folder, alice.make_sync_packet(), seen), ([], "")
            )
