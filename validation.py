"""Integrity checks shared by training and held-out scoring."""
import numpy as np
import pandas as pd
import settings as s


def read(name):
    return pd.read_csv(s.DATA / (name+".csv"), float_precision="round_trip")


def cohort(split):
    runs = read("sessions")
    bots = runs[runs.source == "bot"]
    if bots.session.duplicated().any() or bots.groupby("seed").split.nunique().gt(1).any():
        raise ValueError("Repeated session IDs or shared training/test seeds.")
    runs = bots[bots.split == split].copy()
    if split == "train":
        runs = runs[runs["mode"] == "A"]
    keys = ["bot", "seed", "mode"]
    if runs.empty or runs.limit.nunique() != 1:
        raise ValueError("Use one time cap per split in a clean data folder.")
    # Re-running a deterministic bot must not increase its statistical weight.
    runs = runs.drop_duplicates(keys, keep="last").sort_values(keys)
    modes = ["A"] if split == "train" else list(s.MODES)
    expected = pd.MultiIndex.from_product([s.STYLES, runs.seed.unique(), modes])
    if len(expected.symmetric_difference(pd.MultiIndex.from_frame(runs[keys]))):
        raise ValueError("Incomplete experiment. Run every bot and mode for the same seeds.")
    if not (runs.shots == runs.hits+runs.misses+runs.in_flight).all():
        raise ValueError("Unreconciled bullet counts.")
    if not np.allclose(runs.accuracy, runs.hits/(runs.hits+runs.misses).clip(lower=1), atol=1e-6):
        raise ValueError("Session accuracy disagrees with resolved shots.")
    return runs


def windows_for(runs, name):
    duration = s.HISTORY if name == "rolling" else s.WINDOW
    frame = read(name)
    frame = frame[frame.session.isin(runs.session)].sort_values(["session", "seconds"])
    meta = runs.set_index("session").loc[frame.session]
    for field in ["bot", "seed", "split", "limit", "mode", "source"]:
        if not (frame[field].to_numpy() == meta[field].to_numpy()).all():
            raise ValueError(f"Inconsistent {field} in {name}")
    counts = frame.groupby("session").size().reindex(runs.session, fill_value=0)
    expected = ((runs.duration-duration)//s.WINDOW+1).clip(lower=0)
    timestamps = frame.groupby("session").cumcount()*s.WINDOW+duration
    if (not np.array_equal(counts, expected) or not frame.seconds.eq(timestamps).all()
            or not frame.duration.eq(duration).all()):
        raise ValueError(f"Missing, duplicate or incompatible {name} windows.")
    x = frame[s.FEATURES].to_numpy(float)
    if (not np.isfinite(x).all() or (x < 0).any() or
            (frame[["blocking", "stationary", "edge", "distance_norm"]] > 1).any(axis=None)):
        raise ValueError("Invalid behavioral features.")
    return frame


def verify_history(short, rolling):
    # Distance is averaged only on frames containing enemies. The other
    # five features are rates over all frames and combine by equal weights.
    fields = [key for key in s.FEATURES if key != "distance_norm"]
    values = short.set_index("seconds").groupby("session")[fields]
    means = values.rolling(s.HISTORY//s.WINDOW).mean().dropna()
    target = rolling.set_index(["session", "seconds"])[fields]
    if not np.allclose(means.loc[target.index], target, atol=1.1e-6):
        raise ValueError("Rolling features disagree with consecutive short windows.")


def verify_fit(model):
    """Reconstruct fitted statistics from only the training sessions named in the bundle."""
    logs = read("sessions")
    runs = logs[logs.session.isin(model["sessions"])]
    if (len(runs) != len(model["sessions"]) or not runs.split.eq("train").all()
            or not runs.source.eq("bot").all() or not runs["mode"].eq("A").all()
            or set(runs.seed) != set(model["seeds"])):
        raise ValueError("Training provenance mismatch. Refit using the original training split.")
    data = windows_for(runs, "rolling").sort_values(["bot", "seed", "seconds"])
    verify_history(windows_for(runs, "windows"), data)
    x = data[s.FEATURES].to_numpy(float)
    scaler = model["scaler"]
    if (scaler.n_samples_seen_ != len(x) or not np.allclose(x.mean(0), scaler.mean_)
            or not np.allclose(x.var(0), scaler.var_)):
        raise ValueError("Scaler disagrees with training-only statistics.")
    z = scaler.transform(x)
    km = model["kmeans"]
    ids = km.predict(z)
    if not np.array_equal(ids, km.labels_):
        raise ValueError("Fitted cluster assignments disagree with training replay.")
    for i, center in enumerate(km.cluster_centers_):
        if not np.allclose(z[ids == i].mean(0), center):
            raise ValueError("Cluster center differs from training members' mean.")
    return pd.DataFrame({"feature": s.FEATURES, "training_mean": x.mean(0),
                         "scale": scaler.scale_, "scaled_mean": z.mean(0),
                         "scaled_std": z.std(0)})
