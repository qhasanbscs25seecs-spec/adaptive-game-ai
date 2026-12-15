import settings as s


def load_model(path=s.MODEL):
    if not path.is_file():
        return None
    try:
        import joblib
        import numpy as np
        import warnings
        from sklearn.exceptions import InconsistentVersionWarning
        with warnings.catch_warnings():
            warnings.simplefilter("error", InconsistentVersionWarning)
            model = joblib.load(path)
        if model["features"] != s.FEATURES or set(model["labels"].values()) != set(s.STYLES):
            raise ValueError("Incompatible features or styles")
        km = model["kmeans"]
        scaler = model["scaler"]
        if (set(model["labels"]) != set(range(len(s.STYLES)))
                or km.cluster_centers_.shape != (len(s.STYLES), len(s.FEATURES))
                or not np.isfinite(km.cluster_centers_).all()
                or not np.isfinite(scaler.mean_).all()
                or not np.isfinite(scaler.scale_).all() or (scaler.scale_ <= 0).any()):
            raise ValueError("Invalid centers, labels or feature scales")
        predict(model, dict.fromkeys(s.FEATURES, 0))
        return model
    except Exception as error:
        print("Using rule-based fallback:", error)
        return None


def predict(model, row):
    vector = [[row[key] for key in s.FEATURES]]
    scaled = model["scaler"].transform(vector)
    cluster = int(model["kmeans"].predict(scaled)[0])
    return cluster, model["labels"][cluster]


def bound(value, limits):
    return max(limits[0], min(limits[1], value))


class Director:
    def __init__(self, mode, model):
        self.mode, self.model = mode, model
        self.skill = self.mix = self.chase = self.diversity = 0
        self.style = self.raw = self.cluster = None
        self.reason = "Wave progression"
        self.parameters(1)

    def parameters(self, wave):
        # Always rebuild from the wave baseline. Modifiers never multiply across frames.
        early, late = min(wave-1, 4), max(wave-5, 0)
        values = []
        limits = (s.SPAWN_LIMITS, s.SPEED_LIMITS, s.BRUTE_LIMITS)
        for i, bounds in enumerate(limits):
            base = bound(s.BASE[i] + early*s.RAMP[i] + late*s.LATE_RAMP[i], bounds)
            values.append(base + self.skill*s.PRESSURE[i])
        self.interval = bound(values[0], limits[0])
        self.speed = bound(values[1] + self.chase, limits[1])
        self.brute = bound(values[2] + self.mix, limits[2])

    def evaluate(self, recent, rolling, hp, wave):
        if self.mode == "A":
            self.parameters(wave)
            return
        if hp <= s.LOW_HP or recent["damage"] >= s.HIGH_DAMAGE:
            change, reason = -1, "High damage or low HP"
        elif recent["kills"] == 0 and (recent["damage"] or recent["shots"] >= 5):
            change, reason = -1, "Low combat effectiveness"
        elif (recent["damage"] <= s.LOW_DAMAGE and recent["kills"] >= s.GOOD_KILLS
              and recent["accuracy"] >= s.GOOD_AIM):
            change, reason = 1, "Efficient kills"
        else:
            change, reason = 0, "Steady performance"
        self.skill = bound(self.skill + change*s.SKILL_STEP, (-1, 1))
        self.reason = f"{reason} | pressure {self.skill:+.2f}"
        if self.mode == "C" and self.model and rolling:
            previous = self.raw
            self.cluster, self.raw = predict(self.model, rolling)
            # Require two consecutive votes before accepting a new style.
            if previous == self.raw:
                self.style = self.raw
            target_mix = {"Aggressive": s.MIX_SHIFT, "Defensive": -s.MIX_SHIFT}.get(self.style, 0)
            target_speed = s.CHASE_SHIFT if self.style == "Evasive" else 0
            target_spread = float(self.style in ("Camping", "Evasive"))
            self.mix += s.BLEND*(target_mix-self.mix)
            self.chase += s.BLEND*(target_speed-self.chase)
            self.diversity += s.BLEND*(target_spread-self.diversity)
            action = {"Aggressive": "More brutes", "Defensive": "More grunts",
                      "Evasive": "Faster, varied pursuit", "Camping": "Varied approaches",
                      None: "Confirming style"}
            self.reason += " / " + action[self.style]
        self.parameters(wave)
