import csv
import math

import settings as s


def append(name, row):
    s.DATA.mkdir(exist_ok=True)
    path = s.DATA / (name + ".csv")
    with path.open("a", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=list(row))
        if file.tell() == 0:
            writer.writeheader()
        writer.writerow(row)


def observe(counts, game, traveled, distance):
    x, y = game.pos.x / s.WIDTH, game.pos.y / s.HEIGHT
    edge = min(x, y, 1-x, 1-y) < s.EDGE
    counts.update(ticks=1, guard=int(game.block), travel=traveled,
                  still=int(traveled < s.STILL * s.DT), border=int(edge),
                  center=int(.25 <= x <= .75 and .25 <= y <= .75),
                  upper=int(y < .5), x=x, y=y)
    if distance is not None:
        counts["distance"] += distance
        counts["samples"] += 1


def summarize(c):
    frames = max(1, c["ticks"])
    duration = frames * s.DT
    kills = c["grunt"] + c["brute"]
    return dict(duration=c["ticks"] * s.DT, shots_s=c["shots"]/duration,
                blocking=c["guard"]/frames,
                distance_norm=c["distance"]/max(1, c["samples"])/math.hypot(s.WIDTH, s.HEIGHT),
                movement_s=c["travel"]/duration, stationary=c["still"]/frames,
                edge=c["border"]/frames, center_s=c["center"]*s.DT, edge_s=c["border"]*s.DT,
                upper_s=c["upper"]*s.DT, lower_s=(c["ticks"]-c["upper"])*s.DT,
                mean_x=c["x"]/frames, mean_y=c["y"]/frames, shots=c["shots"],
                hits=c["hits"], misses=c["misses"],
                accuracy=c["hits"]/max(1, c["hits"]+c["misses"]),
                kills=kills, grunts=c["grunt"], brutes=c["brute"], kills_s=kills/duration,
                damage=c["damage"], blocked=c["blocked"], damage_s=c["damage"]/duration)
