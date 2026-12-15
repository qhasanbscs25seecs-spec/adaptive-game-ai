from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
MODEL = ROOT / "models" / "styles.joblib"
WIDTH, HEIGHT = 1280, 720
FPS = 60
DT = 1 / FPS
RADIUS, SPEED, HEALTH = 16, 240, 100
GUARD_SPEED, SHIELD, REGEN, DELAY = .7, 100, 20, 1
IMMUNITY = .25
MAGAZINE_SIZE, RELOAD_TIME = 20, 3
FIRE_DELAY, BULLET_SPEED, LIFETIME, BULLET_RADIUS = .25, 650, 2, 4
# radius, hp, speed, health cost, shield cost, attack interval
ENEMIES = {"grunt": (14, 1, 120, 10, 10, .2), "brute": (23, 3, 80, 20, 20, .6)}
SAFE_DISTANCE, WARNING, CAP = 200, .75, 60
FLANK_DISTANCE, LEAD_TIME, SPACING = 180, .7, 64
WAVE, WINDOW, HISTORY = 20, 10, 30
SPAWN_LIMITS, SPEED_LIMITS, BRUTE_LIMITS = (.40, 3.5), (.7, 1.6), (.1, .65)
BASE = (1.6, 1., .20)
RAMP = (-.12, .05, .05)
LATE_RAMP = (-.075, .025, .02)
LOW_HP, HIGH_DAMAGE, LOW_DAMAGE, GOOD_KILLS, GOOD_AIM = 25, 20, 5, 4, .55
SKILL_STEP = .25
PRESSURE = (-.32, .15, .10)
MIX_SHIFT, CHASE_SHIFT, BLEND = .15, .1, .5
EDGE, STILL = .12, 5
BALANCE = (0, 15)
POINTS = {"grunt": 100, "brute": 250}
MODES = {"A": "Fixed Difficulty", "B": "Rule-Based Adaptive", "C": "Style-Aware Adaptive"}
STYLES = ("Aggressive", "Defensive", "Evasive", "Camping")
FEATURES = ["shots_s", "blocking", "distance_norm", "movement_s", "stationary", "edge"]
RATINGS = ["fun", "fairness", "frustration", "engagement", "difficulty_appropriateness"]
BG, GRID, CYAN, RED, PURPLE, GOLD, BLUE = (
    "#101620", "#273140", "#62F0DB", "#FF506B", "#AD7AFF", "#FFE17A", "#4E9EFF")
