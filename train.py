"""Offline clustering. Only fixed-mode calibration sessions enter this script."""
from itertools import permutations
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
import settings as s
from validation import cohort, windows_for, verify_history


def main():
    if not (s.DATA/"rolling.csv").exists():
        raise SystemExit("Run python bots.py --split train --seconds 90 first.")
    runs = cohort("train")
    data = windows_for(runs, "rolling")
    verify_history(windows_for(runs, "windows"), data)
    data = data.sort_values(["bot", "seed", "seconds"])
    x = data[s.FEATURES].to_numpy(dtype=float)
    if set(data.bot) != set(s.STYLES) or len(np.unique(x, axis=0)) < 4:
        raise ValueError("Need complete windows from all four styles.")
    scaler = StandardScaler()
    z = scaler.fit_transform(x)
    with threadpool_limits(limits=1):
        km = KMeans(n_clusters=4, random_state=42, n_init=25).fit(z)
    # K-means never sees bot labels. Afterwards choose the one-to-one naming
    # that agrees most often with calibration behavior across the 24 permutations.
    counts = pd.crosstab(km.labels_, data.bot.to_numpy())
    names = max(permutations(s.STYLES), key=lambda order:
                sum(counts.loc[i, label] for i, label in enumerate(order)))
    labels = dict(enumerate(names))
    centers = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=s.FEATURES)
    centers.insert(0, "style", names)
    s.RESULTS.mkdir(exist_ok=True)
    s.MODEL.parent.mkdir(exist_ok=True)
    temporary = s.MODEL.with_suffix(".tmp")
    joblib.dump(dict(scaler=scaler, kmeans=km, features=s.FEATURES, labels=labels,
                     seeds=sorted(set(runs.seed)), sessions=list(runs.session),
                     history=s.HISTORY, step=s.WINDOW), temporary)
    temporary.replace(s.MODEL)
    report = (f"{len(runs)} training sessions, {data.session.nunique()} with rolling windows, "
              f"{len(x)} rolling windows\n"
              f"Centroids in original units\n{centers.round(3).to_string()}\n"
              f"Training bot counts by cluster\n{counts.to_string()}\n")
    print(report)
    (s.RESULTS/"training.txt").write_text(report, encoding="utf8")
    counts.to_csv(s.RESULTS/"training_counts.csv", index_label="cluster")
    centers.to_csv(s.RESULTS/"centroids.csv", index_label="cluster")
    pca = PCA(n_components=2)
    points = pca.fit_transform(z)
    for i, name in labels.items():
        plt.scatter(*points[km.labels_ == i].T, label=name, alpha=.5, s=18)
    plt.scatter(*pca.transform(km.cluster_centers_).T, marker="X", c="black", s=80)
    plt.legend()
    plt.xlabel("Principal component 1")
    plt.ylabel("Principal component 2")
    plt.title("Training windows and projected cluster centers")
    plt.tight_layout()
    plt.savefig(s.RESULTS/"clusters.png", dpi=150)


if __name__ == "__main__":
    main()
