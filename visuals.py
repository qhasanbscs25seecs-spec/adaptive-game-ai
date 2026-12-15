"""Procedural neon artwork and optional synthesized sound."""
import math
from random import Random
from functools import lru_cache
import pygame as pg
from pygame import Vector2 as V
import settings as s
from telemetry import summarize

from artwork import WHITE, LIGHT, DARK, backdrop, cover, grid, halo, enemy, ship
COLORS = {"grunt": s.RED, "brute": s.PURPLE, "shot": s.GOLD,
          "guard": s.BLUE, "break": s.BLUE, "hurt": s.RED}


@lru_cache(None)
def font(size):
    return pg.font.Font(None, size)


@lru_cache(192)
def label_surface(message, size, color):
    return font(size).render(message, True, color)


def audio():
    try:
        import numpy as np
        pg.mixer.init(44100, -16, 2)
        sounds = {}
        for key, freq in dict(shot=770, grunt=210, brute=130, guard=490,
                              hurt=95, wave=660, reload=390, **{"break": 320}).items():
            t = np.arange(4400 if key == "shot" else 9200)/44100
            wave = np.sin(2*np.pi*freq*t*(1-1.9*t))*np.exp(-22*t)
            sounds[key] = pg.sndarray.make_sound((np.column_stack([wave, wave])*4500)
                                                 .astype("int16"))
        return sounds
    except Exception:
        return {}


class View:
    def __init__(self, screen):
        font.cache_clear()
        self.screen = screen
        self.sounds = audio()
        self.random = Random()
        self.particles = []
        self.grid = grid()
        self.background = backdrop()
        self.cover = cover(self.background)
        self.rings = []
        self.debug_panel = pg.Surface((379, 434), pg.SRCALPHA)
        self.debug_panel.fill((8, 15, 26, 225))

    def text(self, message, x, y, size=26, color=WHITE, align="left"):
        label = label_surface(str(message), size, color)
        rect = label.get_rect()
        setattr(rect, {"left": "midleft", "center": "center", "right": "midright"}[align],
                (x, y))
        self.screen.blit(label, rect)

    def tracer(self, point, direction, length, width):
        tail = point-direction*length
        halo(self.screen, point, s.GOLD, width*6)
        pg.draw.line(self.screen, "#8F6038", tail, point, 2)
        pg.draw.line(self.screen, s.GOLD, point-direction*length*.56, point, width)
        pg.draw.circle(self.screen, s.GOLD, point, width)
        pg.draw.circle(self.screen, WHITE, point, max(1,width-2))

    def intro(self, seconds):
        self.screen.blit(self.cover, (0, 0))
        direction = V(1, 0).rotate(-34)
        for i in range(3):
            distance = 126 + (seconds*185+i*80)%240
            self.tracer(V(914,350)+direction*distance, direction, 42, 6)

    def effects(self, events):
        # Visual randomness is local. Effects advance only with simulation ticks.
        self.rings = [(point, color, age+s.DT) for point,color,age in self.rings if age < .24]
        self.particles = [(p+v*s.DT, v*.96, color, ttl-s.DT)
                          for p,v,color,ttl in self.particles if ttl > s.DT]
        for name, point in events:
            if name in self.sounds:
                self.sounds[name].play()
            if name in ("wave", "reload"):
                continue
            if name == "reload":
                continue
            color = COLORS[name]
            if name != "shot":
                self.rings.append((point.copy(), color, 0))
            count = {"shot": 4, "guard": 7, "brute": 24, "break": 26}.get(name, 15)
            for i in range(count):
                angle = 360*(i+self.random.random())/count
                speed = self.random.uniform(90, 315)
                ttl = .085 if name == "shot" else self.random.uniform(.16, .38)
                velocity = V(speed, 0).rotate(angle)
                self.particles.append((point.copy(), velocity, WHITE if i%5==0 else color, ttl))
        del self.particles[:-240]

    def warning(self, enemy, remaining):
        color = COLORS[enemy.kind]
        point = enemy.pos
        fraction = remaining/s.WARNING
        radius = round(enemy.radius+5+20*fraction)
        halo(self.screen, point, color, 46)
        pg.draw.circle(self.screen, DARK, point, 12)
        for angle in range(0, 360, 90):
            d = V(1,0).rotate(angle+90*fraction)
            side = d.rotate(90)
            tip = point + d*radius
            pg.draw.lines(self.screen, color, False,
                          [tip+side*7-d*6, tip, tip-side*7-d*6], 3)
        self.text("!", point.x, point.y+1, 29, WHITE if remaining < .21 else color, "center")

    def arena(self, g, debug):
        canvas = self.screen
        canvas.blit(self.grid, (0, 0))
        # Draw the HUD underneath live threats so it never conceals a spawn.
        self.hud(g)
        for incoming, remaining in g.pending:
            self.warning(incoming, remaining)
        for foe in g.enemies:
            enemy(canvas, foe.pos, foe.kind, foe.radius, foe.flash > 0)
            if foe.swing > 0:
                pg.draw.circle(canvas, COLORS[foe.kind], foe.pos, foe.radius+5, 2)
            if foe.kind == "brute":
                y = foe.pos.y + (26 if foe.pos.y < 35 else -29)
                for i in range(3):
                    color = "#E0C8FF" if i < foe.hp else "#43325A"
                    pg.draw.rect(canvas, color, (foe.pos.x-13+i*9, y, 7, 3))
        if g.reload > 0:
            ratio = 1-g.reload/s.RELOAD_TIME
            pg.draw.arc(canvas, s.GOLD, pg.Rect(g.pos.x-32,g.pos.y-32,64,64),
                        -1.57, -1.57+6.283*ratio, 3)
        for bullet in g.bullets:
            length = min(34, (s.LIFETIME-bullet.life)*s.BULLET_SPEED)
            self.tracer(bullet.pos, bullet.velocity/s.BULLET_SPEED, length, s.BULLET_RADIUS)
        for point, color, age in self.rings:
            tint = pg.Color(color).lerp(pg.Color(DARK), min(1,age/.25))
            pg.draw.circle(canvas, tint, point, int(10+age*180), 1)
        for point, velocity, color, ttl in self.particles:
            pg.draw.line(canvas, color, point, point-velocity*min(.035,ttl*.2), 2 if ttl>.12 else 1)
        if g.block:
            halo(canvas, g.pos, s.BLUE, 76)
            pg.draw.circle(canvas, "#214D88", g.pos, 32, 1)
            pg.draw.circle(canvas, WHITE if g.impact > 0 else s.BLUE, g.pos, 29, 3)
        ship(canvas, g.pos, g.aim, thrust=.45+.5*g.velocity.length()/s.SPEED+.09*math.sin(g.time*26))
        pg.draw.aaline(canvas, s.CYAN, g.pos+g.aim*35, g.pos+g.aim*48)
        if g.fire > s.FIRE_DELAY-.065:
            muzzle = g.pos+g.aim*23
            halo(canvas, muzzle, s.GOLD, 25)
            pg.draw.circle(canvas, WHITE, muzzle, 4)
        if g.invulnerable > 0:
            intensity = g.invulnerable/s.IMMUNITY
            pg.draw.rect(canvas, s.RED, canvas.get_rect(), 1+int(5*intensity))
            pg.draw.circle(canvas, s.RED, g.pos, 24, 2)
        if debug:
            self.overlay(g)

    def hud(self, g):
        canvas = self.screen
        # Keep bars away from the ship if it visits the top-left corner.
        top = 565 if g.pos.x < 350 and g.pos.y < 120 else 17
        pg.draw.rect(canvas, DARK, (19,top,315,75), border_radius=9)
        for i, (name, value, maximum, color) in enumerate([
                ("HP", g.hp, s.HEALTH, s.RED),
                ("SHIELD", g.shield, s.SHIELD, s.BLUE)]):
            y = top+23+i*29
            self.text(name, 34, y, 19, LIGHT)
            self.text(int(value), 317, y, 23, WHITE, "right")
            pg.draw.rect(canvas, "#233348", (99,y-6,172,12))
            width = round(172*value/maximum)
            if width:
                pg.draw.rect(canvas, color, (99,y-6,width,12))
                pg.draw.line(canvas, WHITE, (98+width,y-6), (98+width,y+5))
            for step in range(1,10):
                x = 99+round(step*17.2)
                pg.draw.line(canvas, DARK, (x,y-6), (x,y+5), 2)
        if g.broken:
            self.text("SHIELD BROKEN   /   RECHARGING", 32, top+89, 20, s.GOLD)
        y = 614 if abs(g.pos.x-640)<140 and g.pos.y<95 else 44
        pg.draw.rect(canvas, DARK, (526,y-24,228,48), border_radius=10)
        self.text(f"WAVE  {g.wave:02}", 550, y, 24, s.CYAN)
        pg.draw.line(canvas, "#394962", (646,y-10), (646,y+10))
        self.text(f"{int(g.time)//60:02}:{int(g.time)%60:02}", 732, y, 30, WHITE, "right")
        ammo_y = 658 if g.pos.y > 620 else 90
        if g.reload > 0:
            self.text(f"RELOADING  {g.reload:0.1f}s", 34, ammo_y, 19, s.GOLD)
        else:
            self.text(f"AMMO  {g.ammo:02}/{s.MAGAZINE_SIZE}", 34, ammo_y, 19,
                      s.GOLD if g.ammo <= 5 else LIGHT)
            pg.draw.rect(canvas, "#233348", (174, ammo_y-5, 116, 9), border_radius=4)
            if g.ammo:
                pg.draw.rect(canvas, s.GOLD, (174, ammo_y-5,
                              round(116*g.ammo/s.MAGAZINE_SIZE), 9), border_radius=4)
        y = 588 if g.pos.x>1050 and g.pos.y<105 else 39
        kills = sum(g.current[k]+g.total[k] for k in s.ENEMIES)
        self.text(f"{g.score:06}", 1248, y, 40, s.GOLD, "right")
        self.text(f"{kills}   KILLS", 1248, y+29, 21, WHITE, "right")
        label = "Trial "+g.ai.mode if g.meta["blind"] else s.MODES[g.ai.mode]
        left_y = 632 if g.pos.x < 270 and g.pos.y > 648 else 690
        right_y = 636 if g.pos.x > 1000 and g.pos.y > 648 else 690
        self.text(label, 29, left_y, 22, LIGHT)
        self.text("ESC   PAUSE" if g.meta["blind"] else "F3   AI DATA      /      ESC   PAUSE",
                  1250, right_y, 21, LIGHT, "right")
        elapsed = g.time % s.WAVE
        if elapsed < 2:
            fade = min(1, (2-elapsed)*2)
            y = 146+round(24*max(0, 1-4*elapsed)**2)
            accent = pg.Color(DARK).lerp(pg.Color(s.CYAN), fade)
            length = int(min(1,elapsed*3)*75*fade)
            for sign in (-1,1):
                pg.draw.line(canvas, accent, (640+sign*98,y), (640+sign*(98+length),y), 2)
            self.text(f"WAVE   {g.wave:02}", 640, y, 51, tuple(accent), "center")

    def overlay(self, g):
        ai = g.ai
        stats = g.rolling or summarize(g.total+g.current)
        status = "loaded" if ai.model else ("RULE FALLBACK" if ai.mode == "C" else "off")
        lines = [
            f"{ai.mode}   {s.MODES[ai.mode]}    /    Wave {g.wave}",
            f"K-means  {status}     |     Cluster {ai.cluster if ai.cluster is not None else '-'}",
            f"Raw  {ai.raw or '-'}     /     Active  {ai.style or '-'}",
            "STYLE    /    "+("Last 30 s" if g.rolling else "Collecting samples"),
            f"Block {stats['blocking']:.0%}     Shots/s {stats['shots_s']:.2f}",
            f"Speed {stats['movement_s']:.0f} px/s     Nearest {stats['distance_norm']*math.hypot(s.WIDTH,s.HEIGHT):.0f} px",
            f"Stationary {stats['stationary']:.0%}     Edge {stats['edge']:.0%}",
            "LAST COMPLETE 10 S",
            f"Damage {g.last['damage']}    Kills {g.last['kills']}    Aim {g.last['accuracy']:.0%}",
            f"Spawn {ai.interval:.2f} s    Speed x{ai.speed:.2f}    Live {len(g.enemies)}",
            f"Grunts {1-ai.brute:.0%}      Brutes {ai.brute:.0%}",
            "",
            f"Next evaluation in {s.WINDOW-g.time%s.WINDOW:.1f} s",
            *ai.reason.split(" / ")]
        panel = self.debug_panel
        left = 880 if g.pos.x < 440 else 20
        self.screen.blit(panel, (left, 114))
        for i, line in enumerate(lines):
            self.text(line, left+15, 138+27*i, 21, s.CYAN if i in (0, 3, 7, 12) else WHITE)
        pg.draw.rect(self.screen, s.PURPLE, (left+15, 432, 338, 7))
        pg.draw.rect(self.screen, s.RED, (left+15, 432, int(338*(1-ai.brute)), 7))
