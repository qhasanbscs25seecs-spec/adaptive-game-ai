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

    def act(self, game):
        nearest = min(game.enemies, key=lambda e: e.pos.distance_squared_to(game.pos), default=None)
        delta = nearest.pos-game.pos if nearest else game.aim
        distance = delta.length() if nearest else 2000
        toward = delta.normalize() if delta.length_squared() else V(1, 0)
        aim = toward.rotate(self.rng.gauss(0, 2.3*self.bias))
        shoot, guard = bool(nearest), False
        move = V()
        if self.style == "Aggressive":
            shoot = True
            if nearest:
                move = toward if distance > 110*self.bias else -toward*.4
        elif self.style == "Defensive":
            guard = (game.time % (2.6*self.bias) > .45 and game.shield > 22
                     and not game.broken)
            if nearest:
                move = -toward if distance < 75 else toward*.32
            shoot = distance < 255*self.bias
        elif self.style == "Evasive":
            move = -toward.rotate(self.turn*52) if nearest else game.aim.rotate(90)
            x, y = game.pos
            if min(x, s.WIDTH-x, y, s.HEIGHT-y) < 95:
                move = (V(s.WIDTH/2, s.HEIGHT/2)-game.pos).normalize().rotate(self.turn*30)
            shoot = distance < 460*self.bias
        else:
            if game.pos.distance_to(self.home) > 8:
                move = (self.home-game.pos) / (6*s.DT*s.SPEED)
            shoot = distance < 365*self.bias
        return Controls(move, aim, shoot, guard)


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
