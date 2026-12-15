"""Fixed timestep simulation shared by live play and accelerated experiments."""
from collections import Counter, deque
from dataclasses import dataclass
from random import Random
from uuid import uuid4

from pygame import Vector2 as V

import settings as s
from difficulty import Director, bound
from telemetry import append, observe, summarize


@dataclass
class Controls:
    move: V
    aim: V
    shoot: bool = False
    guard: bool = False
    reload: bool = False


@dataclass
class Bullet:
    pos: V
    velocity: V
    life: float = s.LIFETIME
    counted_shot: bool = True


class Enemy:
    def __init__(self, kind, pos):
        self.kind, self.pos = kind, V(pos)
        self.radius, self.hp, self.speed, self.damage, self.cost, self.delay = s.ENEMIES[kind]
        self.flank = 0
        self.cooldown = self.flash = self.swing = 0


def confine(pos, radius):
    pos.x = bound(pos.x, (radius, s.WIDTH-radius))
    pos.y = bound(pos.y, (radius, s.HEIGHT-radius))


class Game:
    def __init__(self, mode, seed, model=None, bot="", split="human", player="anonymous",
                 blind=False, logging=True, limit=0):
        self.meta = dict(session=uuid4().hex, player=player, source="bot" if bot else "human",
                         bot=bot, split=split, mode=mode, seed=seed, blind=blind, limit=limit)
        self.rng = Random(seed)
        self.ai = Director(mode, model)
        self.logging = logging
        self.pos = V(s.WIDTH/2, s.HEIGHT/2)
        self.aim = V(1, 0)
        self.hp, self.shield = s.HEALTH, s.SHIELD
        self.broken = self.block = self.finished = False
        self.fire = self.invulnerable = self.recharge = self.impact = 0
        self.ticks, self.wave, self.score = 0, 1, 0
        self.spawn_timer = self.ai.interval - s.WARNING
        self.ammo, self.reload = s.MAGAZINE_SIZE, 0
        self.pending = []
        self.velocity = V()
        self.flank_index = 0
        self.sector = seed % 8
        self.enemies, self.bullets, self.events = [], [], []
        self.total, self.current = Counter(), Counter()
        self.history = deque(maxlen=s.HISTORY // s.WINDOW)
        self.styles = Counter()
        self.last = summarize(self.current)
        self.rolling = None

    @property
    def time(self):
        return self.ticks / s.FPS

    @property
    def dominant(self):
        return self.styles.most_common(1)[0][0] if self.styles else ""

    def spawn(self):
        # Warnings can overlap when the interval drops below the warning time.
        waiting = []
        for enemy, remaining in self.pending:
            remaining -= s.DT
            if remaining > 1e-8:
                waiting.append((enemy, remaining))
            else:
                # Distance is checked when placing the warning. Its arrival is guaranteed.
                self.enemies.append(enemy)
        self.pending = waiting
        self.spawn_timer -= s.DT
        if self.spawn_timer > 1e-8 or len(self.enemies)+len(waiting) >= s.CAP:
            return
        kind = "brute" if self.rng.random() < self.ai.brute else "grunt"
        candidates = []
        for _ in range(24):
            point = V(self.rng.uniform(30, s.WIDTH-30), self.rng.uniform(30, s.HEIGHT-30))
            if point.distance_to(self.pos) >= s.SAFE_DISTANCE:
                candidates.append(point)
                if not self.ai.diversity:
                    break
        if not candidates:
            return
        point = candidates[0]
        if self.rng.random() < self.ai.diversity:
            # Rotate approach directions around the player's recent preferred region.
            center = V(self.last["mean_x"]*s.WIDTH, self.last["mean_y"]*s.HEIGHT)
            direction = V(1, 0).rotate(45*self.sector)
            self.sector = (self.sector+3) % 8
            point = max(candidates, key=lambda p: (p-center).dot(direction) /
                        max(1, p.distance_to(center)))
        self.pending.append((Enemy(kind, point), s.WARNING))
        self.spawn_timer = self.ai.interval + max(-s.DT, self.spawn_timer)

    def player_step(self, controls):
        regen_time = max(0, s.DT-self.recharge)
        for name in ("fire", "invulnerable", "recharge", "impact"):
            setattr(self, name, max(0, getattr(self, name)-s.DT))
        if self.recharge <= 1e-8:
            self.shield = min(s.SHIELD, self.shield+s.REGEN*regen_time)
            if self.shield >= s.SHIELD-1e-8:
                self.shield, self.broken = s.SHIELD, False
        if self.reload > 0:
            self.reload = max(0, self.reload-s.DT)
            if self.reload <= 1e-8:
                # Clear any floating-point remainder so the next tick cannot refill twice.
                self.reload = 0
                self.ammo = s.MAGAZINE_SIZE
                self.events.append(("reload", self.pos.copy()))
        self.block = controls.guard and not self.broken
        speed = s.SPEED * (s.GUARD_SPEED if self.block else 1)
        movement = controls.move
        if movement.length_squared() > 1:
            movement = movement.normalize()
        old = self.pos.copy()
        self.pos += movement*speed*s.DT
        confine(self.pos, s.RADIUS)
        if controls.aim.length_squared():
            self.aim = controls.aim.normalize()
        if controls.shoot and not self.block and self.reload <= 1e-8 and self.ammo > 0 and self.fire <= 1e-8:
            self.fire = s.FIRE_DELAY
            muzzle = self.pos + self.aim*s.RADIUS
            self.bullets.append(Bullet(muzzle, self.aim*s.BULLET_SPEED))
            self.ammo -= 1
            self.events.append(("shot", muzzle.copy()))
            self.current["shots"] += 1
            if self.ammo == 0:
                self.reload = s.RELOAD_TIME
        self.velocity = self.velocity.lerp((self.pos-old)/s.DT, .12)
        return self.pos.distance_to(old)

    def projectiles(self):
        live = []
        for bullet in self.bullets:
            start = bullet.pos.copy()
            step = bullet.velocity*s.DT
            bullet.pos += step
            bullet.life -= s.DT
            # Find the first intersected circle on the swept segment.
            target, first = None, 2
            for enemy in self.enemies:
                offset = enemy.pos-start
                radius = enemy.radius+s.BULLET_RADIUS
                projection = offset.dot(step)/step.length_squared()
                gap = radius**2 - (offset-step*projection).length_squared()
                if gap >= 0:
                    half = (gap/step.length_squared())**.5
                    entry = max(0, projection-half)
                    if projection+half >= 0 and entry <= 1 and entry < first:
                        target, first = enemy, entry
            if target:
                self.current["hits"] += 1
                target.hp -= 1
                target.flash = .1
                if not target.hp:
                    self.current[target.kind] += 1
                    self.score += s.POINTS[target.kind]
                    self.events.append((target.kind, target.pos.copy()))
                    self.enemies.remove(target)
            elif (bullet.life <= 1e-8 or not 0 <= bullet.pos.x <= s.WIDTH
                  or not 0 <= bullet.pos.y <= s.HEIGHT):
                if bullet.counted_shot:
                    self.current["misses"] += 1
            else:
                live.append(bullet)
        self.bullets = live

    def strike(self, enemy):
        enemy.cooldown, enemy.swing = enemy.delay, .12
        if self.block:
            self.shield = max(0, self.shield-enemy.cost)
            self.current["blocked"] += enemy.damage
            self.recharge, self.impact = s.DELAY, .16
            if self.shield <= 1e-8:
                self.shield, self.broken, self.block = 0, True, False
            self.events.append(("break" if self.broken else "guard", self.pos.copy()))
        elif self.invulnerable <= 1e-8:
            self.invulnerable = s.IMMUNITY
            self.current["damage"] += min(self.hp, enemy.damage)
            self.hp = max(0, self.hp-enemy.damage)
            self.events.append(("hurt", self.pos.copy()))

    def pursuit(self):
        # The closest pursuer goes straight in. Followers aim ahead and fan
        # out on either side of the chase line, then converge at melee range.
        if not self.enemies:
            return None
        ranked = sorted(self.enemies, key=lambda e: e.pos.distance_squared_to(self.pos))
        for index, enemy in enumerate(ranked):
            enemy.cooldown -= s.DT
            enemy.flash -= s.DT
            enemy.swing -= s.DT
            delta = self.pos-enemy.pos
            distance = delta.length()
            contact = s.RADIUS+enemy.radius
            direction = delta/distance if distance else V(1, 0)
            gap = distance-contact
            if index and gap > 0:
                # Keep the chosen side stable when two enemies exchange ranks.
                if not enemy.flank:
                    lanes = (1, -1, .55, -.55)
                    enemy.flank = lanes[self.flank_index % len(lanes)]
                    self.flank_index += 1
                offset = direction.rotate(90)*s.FLANK_DISTANCE*enemy.flank
                target = self.pos + (self.velocity*s.LEAD_TIME + offset)*min(1, (gap/250)**2)
                confine(target, enemy.radius)
                approach = target-enemy.pos
                if approach.length_squared() and approach.dot(direction) > 0:
                    direction = approach.normalize()
            enemy.pos += direction*min(gap, enemy.speed*self.ai.speed*s.DT)
            # Push followers away from their neighbors before bodies overlap.
            for i in range(index):
                other = ranked[i]
                separation = enemy.pos-other.pos
                size = enemy.radius+other.radius
                preferred = size + s.SPACING*bound(gap/160, (0, 1))
                if separation.length_squared() >= preferred*preferred:
                    continue
                length = separation.length()
                normal = separation/length if length else direction.rotate(90)
                push = max(size-length, (preferred-length)*2*s.DT)
                enemy.pos += normal*push
            confine(enemy.pos, enemy.radius)

        nearest = float("inf")
        for enemy in self.enemies:
            distance = enemy.pos.distance_to(self.pos)
            if distance <= s.RADIUS+enemy.radius+2 and enemy.cooldown <= 1e-8 and self.hp:
                self.strike(enemy)
            nearest = min(nearest, distance)
        return nearest

    def evaluate(self):
        self.history.append(self.current)
        self.last = summarize(self.current)
        self.total.update(self.current)
        self.current = Counter()
        if len(self.history) == self.history.maxlen:
            self.rolling = summarize(sum(self.history, Counter()))
        ai = self.ai
        ai.evaluate(self.last, self.rolling, self.hp, self.wave)
        if ai.style:
            self.styles[ai.style] += 1
        if self.logging:
            info = dict(**self.meta, seconds=self.time, hp=self.hp, shield=self.shield,
                        wave=self.wave, cluster=ai.cluster, predicted=ai.raw, style=ai.style,
                        interval=ai.interval, speed=ai.speed, brute=ai.brute, grunt=1-ai.brute,
                        spread=ai.diversity, pressure=ai.skill, reason=ai.reason,
                        model_loaded=ai.model is not None, in_flight=len(self.bullets),
                        ammo=self.ammo, reload_remaining=self.reload)
            append("windows", {**info, **self.last})
            if self.rolling:
                append("rolling", {**info, **self.rolling})

    def step(self, controls):
        if not self.hp or self.finished:
            return
        if controls.reload and self.reload <= 1e-8 and self.ammo < s.MAGAZINE_SIZE:
            self.reload = s.RELOAD_TIME
        self.events.clear()
        self.ticks += 1
        traveled = self.player_step(controls)
        self.spawn()
        self.projectiles()
        distance = self.pursuit()
        observe(self.current, self, traveled, distance)
        if self.ticks % (s.WAVE*s.FPS) == 0:
            self.wave += 1
            self.ai.parameters(self.wave)
            self.events.append(("wave", self.pos.copy()))
        if self.ticks % (s.WINDOW*s.FPS) == 0:
            self.evaluate()

    def finish(self, reason):
        if self.finished:
            return
        stats = summarize(self.total+self.current)
        if self.logging:
            append("sessions", dict(**self.meta, **stats, score=self.score, wave=self.wave,
                                    hp=self.hp, shield=self.shield, dominant=self.dominant,
                                    termination=reason, in_flight=len(self.bullets),
                                    ammo=self.ammo, reload_remaining=self.reload))
        self.finished = True
