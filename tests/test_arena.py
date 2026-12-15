import os
os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", OMP_NUM_THREADS="1")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import csv
import pygame as pg
from pygame import Vector2 as V

import settings as s
from game import Game, Enemy, Controls
from difficulty import Director, load_model
from main import App
from bots import Bot

IDLE = Controls(V(), V(1, 0))


class Mechanics(unittest.TestCase):
    def setUp(self):
        self.g = Game("A", 17, logging=False)

    def test_motion_and_aim(self):
        g = self.g
        center = g.pos.copy()
        for _ in range(60):
            g.step(Controls(V(1, 1), V(-1, 0)))
        self.assertAlmostEqual(center.distance_to(g.pos), s.SPEED)
        self.assertEqual(g.aim, V(-1, 0))

    def test_shots(self):
        g = self.g
        g.enemies = [Enemy("grunt", g.pos+V(100, 0)), Enemy("brute", g.pos+V(160, 0))]
        for frame in range(s.FPS):
            g.step(Controls(V(), V(1, 0), True))
            self.assertEqual(g.current["shots"], 1 + frame // (s.FPS // 4))
        self.assertFalse(g.enemies)
        self.assertEqual(g.current["hits"], 4)
        self.assertEqual(g.score, 350)
        self.assertEqual(g.current["misses"], 0)

    def test_guard_and_break(self):
        g = self.g
        g.enemies = [Enemy("grunt", g.pos+V(30, 0))]
        guard = Controls(V(), V(1, 0), True, True)
        g.shield = 20
        g.recharge = 1
        g.spawn_timer = 100
        for _ in range(12):
            g.step(guard)
        self.assertEqual(g.shield, 10)
        self.assertFalse(g.bullets)
        g.step(guard)
        self.assertTrue(g.broken)
        guard.shoot = False
        self.assertEqual(g.hp, 100)
        for _ in range(12):
            g.step(guard)
        self.assertEqual(g.hp, 90)
        g.enemies.clear()
        for _ in range(340):
            g.step(guard)
            self.assertFalse(g.block)
        for _ in range(10):
            g.step(guard)
        self.assertTrue(g.block)

    def test_brute_and_invulnerability(self):
        g = self.g
        g.enemies = [Enemy("brute", g.pos+V(39, 0)), Enemy("brute", g.pos-V(39, 0))]
        for _ in range(36):
            g.step(IDLE)
        self.assertEqual(g.hp, 80)
        g.step(IDLE)
        self.assertEqual(g.hp, 60)

    def test_spawn_wave_and_windows(self):
        g = self.g
        for i in range(1800):
            previous = len(g.enemies)
            g.step(Controls(V(), V(1, 0), guard=True))
            if len(g.enemies) > previous:
                self.assertGreaterEqual(g.enemies[-1].pos.distance_to(g.pos),
                                        s.SAFE_DISTANCE-s.DT*120)
                g.enemies.clear()
            self.assertEqual(len(g.history), (i+1)//600)
        self.assertEqual(g.wave, 2)
        self.assertAlmostEqual(g.ai.interval, 1.48)
        self.assertEqual(g.rolling["duration"], 30)

    def test_directors_and_fallback(self):
        a = Director("A", None)
        b = Director("B", None)
        c = Director("C", load_model(Path("missing.joblib")))
        for ai in (a, b, c):
            ai.evaluate({"damage": 30}, None, 20, 1)
        self.assertEqual(a.interval, 1.6)
        self.assertGreater(b.interval, a.interval)
        self.assertEqual(b.interval, c.interval)
        for wave in range(1, 200):
            b.evaluate(dict(damage=0, kills=12, accuracy=.8), None, 100, wave)
            for value, limits in [(b.interval, s.SPAWN_LIMITS), (b.speed, s.SPEED_LIMITS),
                                  (b.brute, s.BRUTE_LIMITS)]:
                self.assertTrue(limits[0] <= value <= limits[1])

    def test_trained_model_changes_mix(self):
        model = load_model()
        self.assertIsNotNone(model)
        import numpy as np
        from difficulty import predict
        cluster = next(i for i, name in model["labels"].items() if name == "Aggressive")
        normalized = model["kmeans"].cluster_centers_[[cluster]]
        vector = dict(zip(s.FEATURES, model["scaler"].inverse_transform(normalized)[0]))
        self.assertEqual(predict(model, vector)[1], "Aggressive")
        ai = Director("C", model)
        recent = dict(damage=0, kills=8, shots=12, accuracy=.8)
        for _ in range(2):
            ai.evaluate(recent, vector, 100, 1)
        self.assertEqual(ai.style, "Aggressive")
        self.assertGreater(ai.mix, 0)


class Interface(unittest.TestCase):
    def test_menu_pause_logging(self):
        pg.display.init()
        pg.font.init()
        self.addCleanup(pg.quit)
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "DATA", Path(tmp)):
            app = App(pg.display.set_mode((1280, 720)), 42)

            def click(action):
                app.draw()
                rect = next(rect for rect, key in app.buttons if key == action)
                app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))

            def key(code):
                app.event(pg.event.Event(pg.KEYDOWN, key=code))

            for mode in "ABC":
                click("modes")
                click(mode)
                self.assertEqual(app.mode, mode)
            for action in ("help", "menu", "modes", "blind", "menu", "start"):
                click(action)
            key(pg.K_F3)
            self.assertFalse(app.debug)
            key(pg.K_ESCAPE)
            app.update(2)
            self.assertEqual(app.game.time, 0)
            click("play")
            app.update(.1)
            self.assertGreater(app.game.time, 0)
            key(pg.K_ESCAPE)
            click("start")
            self.assertEqual(app.game.time, 0)
            key(pg.K_ESCAPE)
            click("menu")
            for action in ("modes", "blind", "C", "start"):
                click(action)
            key(pg.K_F3)
            self.assertTrue(app.debug)
            app.draw()
            app.game.hp = 5
            app.game.enemies.append(Enemy("grunt", app.game.pos+V(30, 0)))
            app.update(.05)
            self.assertEqual(app.state, "over")
            click("survey")
            for i in range(5):
                click(str(i+1))
            app.draw()
            click("start")
            key(pg.K_ESCAPE)
            click("exit")
            self.assertFalse(app.running)
            for name, count in [("sessions", 3), ("surveys", 1)]:
                with (s.DATA/(name+".csv")).open() as file:
                    self.assertEqual(len(list(csv.DictReader(file))), count)
