"""Adaptive Arena desktop entry point."""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
import argparse
from secrets import randbits
import pygame as pg
from pygame import Vector2 as V

import settings as s
from difficulty import load_model
from game import Game, Controls
from telemetry import append, summarize
from visuals import View
from artwork import WHITE, LIGHT, PANEL, DARK, enemy


class App:
    def __init__(self, screen, seed=None, player="anonymous"):
        self.view = View(screen)
        self.screen = screen
        self.seed, self.player = seed, player
        self.model = load_model()
        self.state, self.mode = "menu", "C"
        self.game = None
        self.running = True
        self.blind = self.debug = False
        self.buttons = []
        self.ratings = {}
        self.accumulator = 0

    def start(self):
        if self.game:
            self.game.finish("restart")
        seed = randbits(32) if self.seed is None else self.seed
        self.game = Game(self.mode, seed, self.model if self.mode == "C" else None,
                         player=self.player, blind=self.blind)
        self.view.particles.clear()
        self.view.rings.clear()
        self.ratings = {}
        self.accumulator = 0
        self.debug = False
        self.state = "play"

    def action(self, key):
        if key == "exit":
            self.running = False
        elif key == "start":
            self.start()
        elif key == "menu":
            if self.game:
                self.game.finish("menu")
            self.game = None
            self.state = "menu"
        elif key in s.MODES:
            self.mode, self.state = key, "menu"
        elif key == "blind":
            self.blind = not self.blind
        elif key.isdigit():
            self.ratings[s.RATINGS[len(self.ratings)]] = int(key)
            if len(self.ratings) == len(s.RATINGS):
                append("surveys", dict(session=self.game.meta["session"], **self.ratings))
                self.state = "over"
        else:
            self.state = key

    def event(self, event):
        if event.type in (pg.KEYDOWN, pg.WINDOWFOCUSLOST):
            self.buttons.clear()
        if event.type == pg.WINDOWFOCUSLOST and self.state == "play":
            self.state = "pause"
        elif event.type == pg.QUIT:
            self.running = False
        elif event.type == pg.KEYDOWN:
            if event.key == pg.K_ESCAPE:
                if self.state == "play":
                    self.state = "pause"
                elif self.state == "pause":
                    self.state = "play"
                elif self.state == "survey":
                    self.state = "over"
                else:
                    self.action("menu")
            elif self.state == "play" and event.key == pg.K_F3 and not self.blind:
                self.debug = not self.debug
            elif self.state == "survey" and pg.K_1 <= event.key <= pg.K_5:
                self.action(str(event.key-pg.K_0))
        elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and self.state != "play":
            for rect, key in self.buttons:
                if rect.collidepoint(event.pos):
                    self.buttons.clear()
                    self.action(key)
                    break

    def update(self, dt):
        if self.state != "play":
            return
        keys = pg.key.get_pressed()
        move = V(keys[pg.K_d]-keys[pg.K_a], keys[pg.K_s]-keys[pg.K_w])
        shoot, _, guard = pg.mouse.get_pressed()
        reload = keys[pg.K_r]
        self.accumulator += min(dt, .15)
        while self.accumulator + 1e-10 >= s.DT:
            aim = V(pg.mouse.get_pos())-self.game.pos
            self.game.step(Controls(move, aim, shoot, guard, reload))
            self.view.effects(self.game.events)
            self.accumulator = max(0, self.accumulator-s.DT)
            if not self.game.hp:
                self.game.finish("death")
                self.state = "over"
                break

    def button(self, key, label, x, y, width=360, primary=False):
        rect = pg.Rect(x, y, width, 52)
        hover = rect.collidepoint(pg.mouse.get_pos())
        fill = ("#AEFFF4" if hover else s.CYAN) if primary else ("#203B4B" if hover else PANEL)
        ink = DARK if primary else WHITE
        pg.draw.rect(self.screen, fill, rect, border_radius=7)
        if not primary:
            pg.draw.rect(self.screen, s.CYAN if hover else "#2B4056", rect, 1, border_radius=7)
        if self.state == "menu":
            self.view.text(label.upper(), x+23, y+27, 25, ink)
            tip = x+width-24+(4 if hover else 0)
            pg.draw.lines(self.screen, DARK if primary else s.CYAN, False,
                          [(tip-6,y+20), (tip,y+26), (tip-6,y+32)], 2)
        else:
            self.view.text(label, *rect.center, 27, ink, "center")
        self.buttons.append((rect, key))

    def draw(self):
        self.buttons = []
        view, g = self.view, self.game
        text = view.text
        if self.state == "play":
            view.arena(g, self.debug)
            return
        if self.state == "menu":
            view.intro(pg.time.get_ticks()/1000)
            text("SURVIVE.   ADAPT.   OVERCOME.", 101, 306, 25, LIGHT)
            for i, (key, label) in enumerate([("start", "Play"), ("modes", "Select Mode"),
                                              ("help", "How to Play"), ("exit", "Exit")]):
                self.button(key, label, 99, 359+i*64, 380, primary=i == 0)
            mode = "Trial "+self.mode if self.blind else s.MODES[self.mode]
            pg.draw.circle(self.screen, s.CYAN, (104,640), 4)
            text(mode, 120, 641, 23, s.CYAN)
            if self.mode == "C" and not self.model and not self.blind:
                text("Model unavailable. Rule-based fallback active.", 100, 673, 21, s.GOLD)
            return
        self.screen.blit(view.background, (0, 0))
        wide = self.state in ("help", "over")
        card = pg.Rect(194 if wide else 334, 42, 892 if wide else 612, 636)
        pg.draw.rect(self.screen, "#0D1829", card, border_radius=20)
        pg.draw.rect(self.screen, "#284057", card, 1, border_radius=20)
        pg.draw.line(self.screen, s.CYAN, (601,43), (679,43), 3)
        titles = {"modes": "SELECT MODE", "help": "HOW TO PLAY", "pause": "PAUSED",
                  "over": "RUN COMPLETE", "survey": "RATE THIS RUN"}
        text(titles[self.state], 640, 112, 59, WHITE, "center")
        if self.state == "modes":
            details = ["Wave progression only", "Reacts to recent combat performance",
                       "Adapts to performance and learned playstyle"]
            for i, (mode, label) in enumerate(s.MODES.items()):
                y = 190+i*100
                self.button(mode, "Trial "+mode if self.blind else label, 420, y, 440, mode==self.mode)
                if not self.blind:
                    text(details[i], 640, y+70, 23, LIGHT, "center")
            self.button("blind", "Blind testing   /   "+("ON" if self.blind else "OFF"), 460, 505)
            self.button("menu", "Back", 460, 573)
        elif self.state == "help":
            for i, (label, detail) in enumerate([
                    ("WASD", "Move in eight directions. Aim with the mouse."),
                    ("Hold left click", f"Fire every {s.FIRE_DELAY:g} s. Each magazine holds {s.MAGAZINE_SIZE} rounds."),
                    ("R", f"Reload in {s.RELOAD_TIME:g} seconds. Automatic when empty."),
                    ("Hold right click", "Block damage. Release to shoot or move faster."),
                    ("Shield break", "Avoid contact until the blue meter refills."),
                    ("Red diamond", "One hit. Fast melee attacks."),
                    ("Purple hexagon", "Three hits. Heavy melee attacks."),
                    (f"Every {s.WAVE} seconds", "A new wave begins. Survive as long as you can."),
                    ("Esc  /  F3", "Pause  /  Show AI data outside blind trials.")]):
                if i in (5, 6):
                    enemy(self.screen, V(247,185+i*46), "grunt" if i==5 else "brute", 13 if i==5 else 17)
                text(label, 276, 185+i*46, 25, s.CYAN)
                text(detail, 505, 185+i*46, 25)
            self.button("menu", "Back", 460, 597)
        elif self.state == "pause":
            for i, (key, label) in enumerate([("play", "Resume"), ("start", "Restart"),
                                              ("menu", "Return to Main Menu"), ("exit", "Exit")]):
                self.button(key, label, 460, 225+i*70, primary=i==0)
        elif self.state == "survey":
            index = len(self.ratings)
            text(f"{index+1} / 5", 640, 209, 29, LIGHT, "center")
            text(s.RATINGS[index].replace("_", " ").title(), 640, 287, 48, WHITE, "center")
            for i in range(5):
                self.button(str(i+1), str(i+1), 405+i*96, 362, 86)
            text("Low", 448, 448, 23, LIGHT, "center")
            text("High", 832, 448, 23, LIGHT, "center")
            self.button("over", "Back", 460, 559)
        elif self.state == "over":
            stats = summarize(g.total+g.current)
            metrics = [("Time", f"{g.time:.1f} s"), ("Score", g.score), ("Wave", g.wave),
                       ("Kills", stats["kills"]), ("Accuracy", f"{stats['accuracy']:.1%}"),
                       ("Damage taken", stats["damage"]), ("Damage blocked", stats["blocked"])]
            if g.dominant and not self.blind:
                metrics.append(("Dominant style", g.dominant))
            for i, (label, value) in enumerate(metrics):
                x, y = 280+390*(i//4), 191+45*(i%4)
                text(label, x, y, 26, LIGHT)
                text(value, x+326, y, 29, s.CYAN, "right")
            if len(self.ratings) < 5:
                self.button("survey", "Optional Survey", 460, 386)
            else:
                text("Ratings saved", 640, 411, 26, s.CYAN, "center")
            self.button("start", "Restart", 460, 449, primary=True)
            self.button("menu", "Return to Main Menu", 460, 512)
            self.button("exit", "Exit", 460, 575)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int)
    parser.add_argument("--player", default="anonymous")
    args = parser.parse_args()
    pg.display.init()
    pg.font.init()
    pg.display.set_caption("Adaptive Arena")
    app = App(pg.display.set_mode((s.WIDTH, s.HEIGHT)), args.seed, args.player)
    clock = pg.time.Clock()
    try:
        while app.running:
            dt = clock.tick(s.FPS)/1000
            playing = app.game if app.state == "play" else None
            for event in pg.event.get():
                app.event(event)
                if app.state != "play":
                    playing = None
                if not app.running:
                    break
            if app.running:
                if playing is not None and playing is app.game:
                    app.update(dt)
                app.draw()
                pg.display.flip()
    finally:
        if app.game:
            app.game.finish("closed")
        pg.quit()


if __name__ == "__main__":
    main()
