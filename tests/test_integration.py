import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
from pygame import Vector2 as V

import settings as s
from difficulty import Director, load_model
from game import Bullet, Controls, Enemy, Game


class Integration(unittest.TestCase):
    def test_crossing_shot_and_expiry(self):
        game = Game("A", 0, logging=False)
        game.enemies = [Enemy("grunt", (200, 100)), Enemy("brute", (145, 100))]
        game.bullets = [Bullet(V(100, 100), V(9000, 0)), Bullet(V(0, 50), V(-50, 0)),
                        Bullet(V(40, 40), V(10, 0), s.DT)]
        game.projectiles()
        self.assertEqual([e.hp for e in game.enemies], [1, 2])
        self.assertEqual(game.current["hits"], 1)
        self.assertEqual(game.current["misses"], 2)
        self.assertFalse(game.bullets)

    def test_recharge_exact_boundary_and_cooldowns(self):
        game = Game("B", 0, logging=False)
        guard = Controls(V(), V(), False, True)
        game.block = True
        game.shield = 20
        game.strike(Enemy("brute", game.pos))
        self.assertEqual(game.hp, 100)
        self.assertTrue(game.broken)
        for _ in range(60):
            game.player_step(guard)
        self.assertAlmostEqual(game.shield, 0)
        for _ in range(299):
            game.player_step(guard)
        self.assertFalse(game.block)
        game.player_step(guard)
        self.assertTrue(game.block)
        for kind, ticks, cost in [("grunt", 12, 10), ("brute", 36, 20)]:
            game.shield = 100
            game.enemies = [Enemy(kind, game.pos+V(30, 0))]
            for _ in range(ticks):
                game.pursuit()
            self.assertEqual(game.shield, 100-cost)
            game.pursuit()
            self.assertEqual(game.shield, 100-2*cost)

    def test_overlapping_warnings_and_safe_distance(self):
        game = Game("A", 4, logging=False)
        game.ai.parameters(100)
        game.spawn_timer = s.DT
        arrivals = []
        for tick in range(150):
            game.spawn()
            if game.enemies:
                self.assertGreaterEqual(game.enemies.pop().pos.distance_to(game.pos), s.SAFE_DISTANCE)
                arrivals.append(tick)
        self.assertEqual(arrivals, [45, 69, 93, 117, 141])

    def test_approaching_a_warning_does_not_cancel_arrival(self):
        for mode in "ABC":
            game = Game(mode, 42, logging=False)
            for _ in range(63):
                game.spawn()
            enemy, remaining = game.pending[0]
            marked = enemy.pos.copy()
            self.assertGreaterEqual(marked.distance_to(game.pos), s.SAFE_DISTANCE)
            game.pos = marked.copy()
            for _ in range(round(remaining*s.FPS)-1):
                game.spawn()
            self.assertFalse(game.enemies)
            game.spawn()
            self.assertEqual(game.enemies, [enemy])
            self.assertEqual(enemy.pos, marked)
            game.spawn()
            self.assertEqual(game.enemies, [enemy])
            self.assertFalse(game.pending)

    def test_opening_spawn_ramp(self):
        ai = Director("A", None)
        for wave, interval in enumerate([1.6, 1.48, 1.36, 1.24, 1.12, 1.045], 1):
            ai.parameters(wave)
            self.assertAlmostEqual(ai.interval, interval)


    def test_magazine_cooldown_manual_and_automatic_reload(self):
        g = Game("A", 23, logging=False)
        self.assertEqual(g.ammo, 20)
        g.spawn_timer = 10000
        fire = Controls(V(), V(1, 0), True)
        # The first shot is immediate, then 19 more follow at 0.25 s intervals.
        for _ in range(1 + 19 * (s.FPS // 4)):
            g.step(fire)
        self.assertEqual(g.total["shots"] + g.current["shots"], s.MAGAZINE_SIZE)
        self.assertEqual(g.ammo, 0)
        self.assertAlmostEqual(g.reload, s.RELOAD_TIME, places=5)
        for _ in range(3*s.FPS-1):
            g.step(fire)
            self.assertEqual(g.ammo, 0)
        g.step(fire)
        self.assertEqual(g.reload, 0)
        self.assertEqual(g.ammo, 19)
        self.assertEqual(g.total["shots"] + g.current["shots"], 21)
        g.step(fire)
        self.assertEqual(g.ammo, 19)

        manual = Game("A", 24, logging=False)
        manual.step(fire)
        manual.step(Controls(V(), V(1, 0), reload=True))
        self.assertAlmostEqual(manual.reload, s.RELOAD_TIME-s.DT)
        for _ in range(3*s.FPS-1):
            manual.step(Controls(V(), V(1, 0)))
        self.assertEqual(manual.ammo, 20)

    def test_group_spreads_while_pursuing(self):
        game = Game("A", 0, logging=False)
        game.enemies = [Enemy("grunt", (100+i%4*54, 300+i//4*51)) for i in range(12)]
        game.pos = V(470, 351)
        game.velocity = V(120, 0)
        for _ in range(300):
            game.pos.x += 2
            game.pursuit()
        ys = [enemy.pos.y for enemy in game.enemies]
        self.assertGreater(max(ys)-min(ys), 200)
        self.assertTrue(all(e.pos.x > 270 for e in game.enemies))

    def test_modes_on_identical_inputs(self):
        model = load_model()
        self.assertIsNotNone(model)
        recent = dict(damage=0, kills=8, shots=12, accuracy=.8)
        cluster = next(i for i, name in model["labels"].items() if name == "Aggressive")
        normalized = model["kmeans"].cluster_centers_[[cluster]]
        vector = dict(zip(s.FEATURES, model["scaler"].inverse_transform(normalized)[0]))
        fixed, rules, style = [Director(mode, model if mode == "C" else None) for mode in "ABC"]
        for ai in [fixed, rules, style]:
            for _ in range(2):
                ai.evaluate(recent, vector, 100, 2)
        self.assertAlmostEqual(fixed.interval, 1.48)
        self.assertLess(rules.interval, fixed.interval)
        self.assertEqual(style.interval, rules.interval)
        self.assertGreater(style.brute, rules.brute)
        self.assertIsNone(rules.cluster)

    def test_corrupt_model(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"bad.joblib"
            path.write_bytes(b"invalid")
            self.assertIsNone(load_model(path))
            model = joblib.load(s.MODEL)
            model["labels"][99] = model["labels"].pop(0)
            joblib.dump(model, path)
            self.assertIsNone(load_model(path))

    def test_log_boundaries_and_reset(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(s, "DATA", Path(folder)):
            game = Game("C", 7, load_model())
            game.spawn_timer = 500
            for tick in range(2401):
                game.step(Controls(V(), V(1, 0), tick == 599))
            game.finish("restart")
            game.finish("closed")
            fresh = Game("C", 7, game.ai.model)
            self.assertFalse(fresh.history or fresh.bullets or fresh.ai.style or fresh.ticks)
            fresh.finish("closed")
            def read(name):
                with (s.DATA/(name+".csv")).open() as file:
                    return list(csv.DictReader(file))
            windows = read("windows")
            self.assertEqual([float(row["seconds"]) for row in windows], [10, 20, 30, 40])
            self.assertEqual(windows[0]["in_flight"], "1")
            self.assertEqual(windows[0]["misses"], "0")
            self.assertEqual(windows[1]["misses"], "1")
            self.assertEqual([float(row["seconds"]) for row in read("rolling")], [30, 40])
            self.assertEqual(len({row["session"] for row in read("sessions")}), 2)
