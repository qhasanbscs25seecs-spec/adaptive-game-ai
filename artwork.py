"""Procedural artwork. Static scenes are built once, small sprites are cached."""
from functools import lru_cache
from random import Random

import pygame as pg
from pygame import Vector2 as V
from pygame import gfxdraw

import settings as s

WHITE = "#F0FAFF"
LIGHT = "#AEC2DA"
PANEL = "#122134"
DARK = "#070F1D"


def polygon(surface, color, vertices):
    points = [(round(x), round(y)) for x, y in vertices]
    pg.draw.polygon(surface, color, points)
    gfxdraw.aapolygon(surface, points, pg.Color(color))


@lru_cache(maxsize=32)
def glow(color, radius):
    # Build on a small surface once, including for the large title-screen lights.
    size = min(60, radius)
    surface = pg.Surface((2*size, 2*size), pg.SRCALPHA)
    rgb = pg.Color(color)[:3]
    for r in range(size, 0, -1):
        pg.draw.circle(surface, (*rgb, round(145*(1-r/size)**2.6)), (size, size), r)
    return pg.transform.smoothscale(surface, (2*radius, 2*radius))


def halo(surface, point, color, radius):
    surface.blit(glow(color, radius), (point[0]-radius, point[1]-radius))


def ship(surface, point, direction, scale=1, thrust=1):
    side = direction.rotate(90)

    def local(x, y):
        return point + (direction*x + side*y)*scale

    def part(color, coords):
        polygon(surface, color, [local(x, y) for x, y in coords])

    halo(surface, point, "#16CBBB", round(66*scale))
    for sign in [-1, 1]:
        y = 5*sign
        part("#13ADBD", [(-8, y-2), (-8, y+2), (-10-13*thrust, y)])
        part(WHITE, [(-9, y-1), (-9, y+1), (-11-6*thrust, y)])
        part(s.CYAN, [(21, 0), (-16, sign*15), (-10, y), (-12, 0)])
        part("#168B96", [(15, 0), (-13, sign*12), (-8, y)])
        part(DARK, [(12, 0), (-9, sign*7), (-6, 0)])
        part(WHITE if sign < 0 else "#37B6BD", [(21, 0), (-7, sign*4), (-4, 0)])
    part("#032C3A", [(8, 0), (-5, -2.5), (-8, 0), (-5, 2.5)])
    part(s.CYAN, [(3, 0), (-5, -1), (-5, 1)])


@lru_cache(maxsize=24)
def enemy_sprite(kind, radius, flash):
    # Supersample the two silhouettes on creation, never per enemy per frame.
    r = radius*3
    size = 2*r+12
    canvas = pg.Surface((size, size), pg.SRCALPHA)
    center = V(size/2, size/2)
    color = WHITE if flash else s.RED if kind == "grunt" else s.PURPLE

    def shape(fill, points):
        pg.draw.polygon(canvas, fill, [center+V(x, y)*r for x, y in points])

    if kind == "grunt":
        shape("#51162D", [(0,-1), (1,0), (0,1), (-1,0)])
        for sign in (-1, 1):
            shape(color, [(0,sign), (-1,0), (-.68,0), (0,.45*sign), (.68,0), (1,0)])
        shape("#FFE1DC", [(0,-.26), (.27,0), (0,.26), (-.27,0)])
    else:
        for factor, fill in [(1, color), (.87, "#342056"), (.68, DARK), (.41, color)]:
            shape(fill, [V(factor,0).rotate(i*60) for i in range(6)])
        for i in range(6):
            d = V(1,0).rotate(i*60+30)
            side = d.rotate(90)
            shape("#DBBDFF" if not flash else WHITE,
                  [d*.85-side*.26, d*.85+side*.26, d*.68+side*.18, d*.68-side*.18])
        shape(WHITE, [(-.24,-.06), (.24,-.06), (.24,.06), (-.24,.06)])
    return pg.transform.smoothscale(canvas, (size//3, size//3))


def enemy(surface, point, kind, radius, flash=False):
    halo(surface, point, s.RED if kind == "grunt" else s.PURPLE, radius*3)
    sprite = enemy_sprite(kind, radius, flash)
    surface.blit(sprite, sprite.get_rect(center=point))


def grid():
    canvas = pg.Surface((s.WIDTH, s.HEIGHT))
    canvas.fill("#0B1322")
    halo(canvas, (640, 360), "#162A40", 750)
    for x in range(0, s.WIDTH, 40):
        pg.draw.line(canvas, "#172539", (x, 0), (x, s.HEIGHT))
    for y in range(0, s.HEIGHT, 40):
        pg.draw.line(canvas, "#172539", (0, y), (s.WIDTH, y))
    for x in range(0, s.WIDTH, 160):
        for y in range(40, s.HEIGHT, 160):
            pg.draw.line(canvas, "#304357", (x-3, y), (x+3, y))
            pg.draw.line(canvas, "#304357", (x, y-3), (x, y+3))
    for radius in (92, 101, 238):
        pg.draw.circle(canvas, "#1B2C40", (640, 360), radius, 1)
    pg.draw.rect(canvas, "#324C60", canvas.get_rect(), 3)
    for x, dx in [(5, 1), (1274, -1)]:
        for y, dy in [(5, 1), (714, -1)]:
            pg.draw.lines(canvas, s.CYAN, False, [(x, y+42*dy), (x,y), (x+42*dx,y)], 3)
            for step in range(58, 100, 10):
                pg.draw.line(canvas, "#367078", (x+step*dx, y), (x+(step+4)*dx, y+5*dy), 2)
    return canvas.convert()


def backdrop():
    canvas = pg.Surface((s.WIDTH, s.HEIGHT))
    canvas.fill(DARK)
    halo(canvas, (888, 340), "#13435D", 710)
    halo(canvas, (1150, 680), "#442169", 450)
    rng = Random(38)
    for _ in range(670):
        point = V(rng.randrange(1280), rng.randrange(720))
        color = rng.choice(["#1A3046", "#24445A", "#3D6378"])
        if point.x < 550:
            color = "#192A3D"
        pg.draw.circle(canvas, color, point, rng.choice([1, 1, 1, 2]))
    return canvas.convert()


# Custom slanted block lettering for the two title lines.
LETTERS = {
    "A": [[(0,10),(0,3),(3,0),(9,0),(9,10),(6.5,10),(6.5,7),(2.5,7),(2.5,10)],
          [(2.5,4.8),(2.5,3.8),(4,2.3),(6.5,2.3),(6.5,4.8)]],
    "D": [[(0,0),(6.5,0),(9,2.5),(9,7.5),(6.5,10),(0,10)],
          [(2.5,2.2),(5.4,2.2),(6.5,3.4),(6.5,6.6),(5.4,7.8),(2.5,7.8)]],
    "P": [[(0,10),(0,0),(7,0),(9,2),(9,5),(7,7),(2.5,7),(2.5,10)],
          [(2.5,2.2),(6.4,2.2),(6.4,4.7),(2.5,4.7)]],
    "T": [[(0,0),(9,0),(9,2.4),(5.8,2.4),(5.8,10),(3.2,10),(3.2,2.4),(0,2.4)]],
    "I": [[(0,0),(2.5,0),(2.5,10),(0,10)]],
    "V": [[(0,0),(2.7,0),(4.5,6.8),(6.3,0),(9,0),(6,10),(3,10)]],
    "E": [[(0,0),(9,0),(9,2.2),(2.5,2.2),(2.5,4),(7,4),(7,6),(2.5,6),(2.5,7.8),(9,7.8),(9,10),(0,10)]],
    "N": [[(0,10),(0,0),(2.6,0),(6.5,6),(6.5,0),(9,0),(9,10),(6.4,10),(2.5,4),(2.5,10)]],
    "R": [[(0,10),(0,0),(7,0),(9,2),(9,5),(7,6.6),(9,10),(6,10),(4,6.8),(2.5,6.8),(2.5,10)],
          [(2.5,2.2),(6.4,2.2),(6.4,4.6),(2.5,4.6)]],
}


def title(canvas):
    for word, y, height, color in [("ADAPTIVE", 100, 58, WHITE), ("ARENA", 174, 95, s.CYAN)]:
        width = sum(2.5 if ch == "I" else 9 for ch in word) + (len(word)-1)*1.45
        x = 98
        for ch in word:
            for index, contour in enumerate(LETTERS[ch]):
                points = [(x+u*468/width+(10-v)*height*.018, y+v*height/10) for u,v in contour]
                polygon(canvas, DARK if index else color, points)
            x += ((2.5 if ch == "I" else 9)+1.45)*468/width


def cover(background):
    canvas = background.copy()
    title(canvas)
    center = V(914, 350)
    for radius in (155, 165, 248, 315):
        pg.draw.circle(canvas, "#204055", center, radius, 1)
        rect = pg.Rect(0, 0, radius*2, radius*2)
        rect.center = center
        for angle in (.3, 2.3, 4.3):
            pg.draw.arc(canvas, "#367282", rect, angle, angle+.44, 2)
    for angle in range(0, 360, 4):
        d = V(1,0).rotate(angle)
        pg.draw.aaline(canvas, "#396074", center+d*248, center+d*(259 if angle%20==0 else 253))
    direction = V(1,0).rotate(-34)
    side = direction.rotate(90)
    rng = Random(542)
    for _ in range(95):
        a = center+side*rng.uniform(-295,295)+direction*rng.uniform(-425,380)
        if a.x > 630:
            pg.draw.aaline(canvas, rng.choice(["#1E445A", "#255075", "#146475"]),
                           a, a+direction*rng.uniform(5,58))
    for offset in [-26, 26]:
        root = center+side*offset
        for length, width, color in [(405, 12, "#0F4557"), (270, 8, "#148B99"), (168, 4, s.CYAN)]:
            polygon(canvas, color, [root-direction*length, root+side*width, root-side*width])
    ship(canvas, center, direction, 5.2, 1.4)
    for x,y,kind,r in [(738,175,"grunt",26),(1084,535,"brute",47),
                       (1193,335,"grunt",22),(707,480,"grunt",16),(960,89,"brute",24)]:
        enemy(canvas, V(x,y), kind, r)
    return canvas.convert()
