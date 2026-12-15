import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
import argparse
import csv
from random import Random
from pygame import Vector2 as V
import settings as s
from game import Controls, Game
from difficulty import load_model


class Bot:
    def __init__(self, style, seed):
        self.style = style
        self.rng = Random(seed+9187)
        self.bias = self.rng.uniform(.85, 1.15)
        self.home = V(self.rng.uniform(330, 950), self.rng.uniform(205, 515))
        self.turn = self.rng.choice([-1, 1])
        self.trigger = False
        self.trigger_period = {"Aggressive": 18, "Defensive": 30,
                               "Evasive": 24}.get(style, 24)

    def act(self, game):
        nearest = min(game.enemies, key=lambda e: e.pos.distance_squared_to(game.pos), default=None)
        delta = nearest.pos-game.pos if nearest else game.aim
        distance = delta.length() if nearest else 2000
        toward = delta.normalize() if delta.length_squared() else V(1, 0)
        aim = toward.rotate(self.rng.gauss(0, 2.3*self.bias))
        shoot, guard = False, False
        # Tap the trigger at a bot-specific cadence rather than holding it.
        self.trigger = game.ticks % self.trigger_period < 6

        move = V()
        if self.style == "Aggressive":
            shoot = self.trigger
            if nearest:
                move = toward if distance > 145*self.bias else -toward.rotate(self.turn*30)
        elif self.style == "Defensive":
            if nearest:
                move = (-toward if distance < 115 else -toward.rotate(self.turn*25)
                        if distance < 190 else toward*.22 if distance > 240 else toward.rotate(self.turn*90))
            guard = (game.time % (2.6*self.bias) > .45 and game.shield > 22
                     and not game.broken)
            shoot = distance < 255*self.bias and self.trigger
        elif self.style == "Evasive":
            move = -toward.rotate(self.turn*52) if nearest and distance < 260 else game.aim.rotate(90)
            x, y = game.pos
            if min(x, s.WIDTH-x, y, s.HEIGHT-y) < 95:
                move = (V(s.WIDTH/2, s.HEIGHT/2)-game.pos).normalize().rotate(self.turn*30)
            shoot = distance < 460*self.bias and self.trigger
        else:
            if game.pos.distance_to(self.home) > 8:
                move = (self.home-game.pos) / (6*s.DT*s.SPEED)
            if nearest and distance < 155:
                move = -toward.rotate(self.turn*25)
            shoot = distance < 365*self.bias and self.trigger
        # All archetypes make a short evasive step when an attack is imminent.
        if nearest and distance < 58 and not guard:
            move = -toward.rotate(self.turn*18)
            guard = game.shield >= 20 and not game.broken
        # Reload away from danger or whenever automatic reload has started.
        reload = (game.reload <= 1e-8 and game.ammo < s.MAGAZINE_SIZE
                  and (game.ammo == 0 or not nearest or distance > 210))
        return Controls(move, aim, shoot, guard, reload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["train", "test"], required=True)
    parser.add_argument("--styles", nargs="+", choices=s.STYLES, default=s.STYLES)
    parser.add_argument("--modes", nargs="+", choices=s.MODES, default=["A"])
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    if args.count < 1 or args.seconds < 1:
        parser.error("Count and seconds must be positive")
    if args.split == "train" and args.modes != ["A"]:
        parser.error("Use mode A for training")
    start = args.seed if args.seed is not None else (0 if args.split == "train" else 10000)
    if (args.split == "train" and start+args.count > 10000 and args.seed is None):
        parser.error("Choose training seeds disjoint from the default test range.")
    # Reject cross-split seed reuse even for A/B runs without a classifier.
    existing = s.DATA/"sessions.csv"
    requested = range(start, start+args.count)
    if existing.exists():
        with existing.open(newline="", encoding="utf8") as file:
            for row in csv.DictReader(file):
                if row["source"] == "bot" and row["split"] != args.split and int(row["seed"]) in requested:
                    parser.error("A requested seed belongs to the opposite split.")
    model = load_model() if "C" in args.modes else None
    if "C" in args.modes and not model:
        parser.error("Train the model before evaluating C")
    if model and set(range(start, start+args.count)).intersection(model["seeds"]):
        parser.error("Choose held-out seeds outside the model training set.")
    for mode in args.modes:
        for style in args.styles:
            seconds = 0
            for seed in range(start, start+args.count):
                game = Game(mode, seed, model if mode == "C" else None, style, args.split,
                            player="script", limit=args.seconds)
                bot = Bot(style, seed)
                while game.hp and game.ticks < args.seconds*s.FPS:
                    if game.ticks % 6 == 0:
                        controls = bot.act(game)
                    game.step(controls)
                game.finish("cap" if game.hp else "death")
                seconds += game.time
            print(mode, style, args.count, "runs | mean seconds", round(seconds/args.count, 2),
                  flush=True)


if __name__ == "__main__":
    main()
