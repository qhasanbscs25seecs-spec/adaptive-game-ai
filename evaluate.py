"""Analyze matched held-out bot runs and summarize human sessions separately."""
from difficulty import load_model
import numpy as np
from sklearn.metrics import classification_report
from validation import cohort, windows_for, verify_history, read, verify_fit
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import settings as s


def chart(values, title, unit, name):
    fig, ax = plt.subplots(figsize=(7, 4))
    values.plot.bar(ax=ax, rot=0, color=["#14877c", "#5664be", "#a55282", "#be7835"])
    ax.set(title=title, ylabel=unit, xlabel="")
    ax.grid(axis="y", alpha=.18)
    fig.tight_layout()
    fig.savefig(s.RESULTS/(name+".png"), dpi=150)
    plt.close(fig)


def compare(runs, windows, name):
    sample = windows[windows.session.isin(runs.session) & (windows.duration == s.WINDOW)]
    balanced = sample.damage.between(*s.BALANCE).groupby(sample["mode"])
    table = runs.groupby("mode")[["duration", "damage", "blocked", "kills", "accuracy"]].mean()
    table["sessions"] = runs.groupby("mode").size()
    table["windows"] = balanced.size()
    table["balance_pct"] = balanced.mean()*100
    table["capped"] = runs.termination.eq("cap").groupby(runs["mode"]).sum()
    totals = runs.groupby("mode")[["hits", "misses"]].sum()
    table["pooled_accuracy"] = totals.hits/(totals.hits+totals.misses).replace(0, np.nan)
    table.to_csv(s.RESULTS/(name+".csv"))
    return table


def confirmed(rows):
    previous = rows.groupby("session").predicted.shift()
    return rows.predicted.where(rows.predicted.eq(previous)).groupby(rows.session).ffill()


def detection(rows, ids, title, prefix, report):
    rows["correct"] = rows.bot == rows.predicted
    matrix = pd.crosstab(rows.bot, rows.predicted).reindex(
        index=s.STYLES, columns=s.STYLES, fill_value=0)
    matrix.to_csv(s.RESULTS/(prefix+"confusion.csv"))
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.imshow(matrix, cmap="Blues")
    for i, row in enumerate(matrix.values):
        for j, value in enumerate(row):
            ax.text(j, i, str(value), ha="center", va="center",
                    color="white" if value > matrix.values.max()*.55 else "black")
    ax.set_xticks(range(4), s.STYLES)
    ax.set_yticks(range(4), s.STYLES)
    ax.set(xlabel="Predicted", ylabel="Intended", title=title)
    fig.tight_layout()
    fig.savefig(s.RESULTS/(prefix+"confusion.png"), dpi=150)
    plt.close(fig)
    rates = rows.groupby("bot").correct.agg(["size", "mean"]).reindex(s.STYLES)
    rates.to_csv(s.RESULTS/(prefix+"accuracy.csv"))
    chart(rates["mean"]*100, title, "Correct windows (%)", prefix+"accuracy")
    details = pd.DataFrame(classification_report(rows.bot, rows.predicted, labels=list(s.STYLES),
                                                  output_dict=True, zero_division=0)).T
    details.to_csv(s.RESULTS/(prefix+"classification.csv"))
    rows[["session","seed","seconds","bot","cluster","predicted","style","correct"]].to_csv(
        s.RESULTS/(prefix+"predictions.csv"), index=False)
    times = pd.DataFrame(index=ids)
    times["accuracy"] = rows.groupby("session").correct.mean()
    times["first"] = rows[rows.correct].groupby("session").seconds.min()
    times["stable"] = rows[rows.bot == rows["style"]].groupby("session").seconds.min()
    times.to_csv(s.RESULTS/(prefix+"timing.csv"))
    report.extend([f"Raw accuracy {rows.correct.mean():.2%} over {len(rows)} predictions.",
                   rates.round(3).to_string(), matrix.to_string()])
    report.append(f"Equal-session accuracy {times.accuracy.mean():.2%} among {times.accuracy.count()} eligible runs. "
                  f"Macro F1 {details.loc['macro avg', 'f1-score']:.3f}.")
    for key in ["first","stable"]:
        report.append(f"{key} correct, mean {times[key].mean():.2f} seconds among detected runs. "
                      f"Never detected {times[key].isna().sum()}/{len(times)}.")


def main():
    s.RESULTS.mkdir(exist_ok=True)
    if not all((s.DATA/name).exists() for name in ("sessions.csv", "windows.csv")):
        raise SystemExit("Collect complete bot windows before evaluation.")
    runs = read("sessions")
    windows = pd.read_csv(s.DATA/"windows.csv")
    model = load_model()
    if model is None:
        raise SystemExit("Rebuild the model with python train.py before evaluation.")
    bots = cohort("test")
    if set(bots.seed) & set(model["seeds"]) or set(bots.session) & set(model["sessions"]):
        raise ValueError("Training and evaluation seeds or sessions overlap.")
    if model.get("history") != s.HISTORY or model.get("step") != s.WINDOW:
        raise ValueError("Incompatible model window lengths. Refit with train.py.")
    scaling = verify_fit(model)
    selected = windows_for(bots, "windows")
    rolling = windows_for(bots, "rolling")
    verify_history(selected, rolling)
    if rolling.empty:
        raise SystemExit("Collect at least 30 seconds of observations.")
    # Independently reproduce runtime predictions from the saved 30 s vectors.
    z = model["scaler"].transform(rolling[s.FEATURES].to_numpy(float))
    rolling["replay_id"] = model["kmeans"].predict(z)
    rolling["replay"] = rolling.replay_id.map(model["labels"])
    live = rolling[rolling["mode"] == "C"].copy()
    if live.empty or not (live.cluster.eq(live.replay_id) & live.predicted.eq(live.replay)).all():
        raise ValueError("Mode C predictions incompatible with model. Regenerate test sessions.")
    logged = selected[selected["mode"].eq("C") & selected.seconds.ge(s.HISTORY)]
    for field in ["session", "seconds", "cluster", "predicted", "style"]:
        if not logged[field].reset_index(drop=True).equals(live[field].reset_index(drop=True)):
            raise ValueError(f"Prediction logs disagree for {field}")
    scaling.to_csv(s.RESULTS/"scaling.csv", index=False)
    fixed = rolling[rolling["mode"] == "A"].copy()
    if fixed.empty:
        raise ValueError("Missing eligible fixed-mode test windows.")
    fixed["predicted"] = fixed.replay
    fixed["cluster"] = fixed.replay_id
    fixed["style"] = confirmed(fixed)
    if not live["style"].fillna("").eq(confirmed(live).fillna("")).all():
        raise ValueError("Logged two-vote confirmation failed replay.")
    deltas = bots.pivot(index=["bot","seed"], columns="mode", values=["duration","kills","damage"])
    paired = pd.DataFrame({f"{metric}_{b}_minus_{a}": deltas[metric,b]-deltas[metric,a]
                           for metric in ["duration","kills","damage"]
                           for a,b in [("A","B"),("B","C"),("A","C")]})
    paired.to_csv(s.RESULTS/"paired_differences.csv")
    bots.groupby(["bot","mode"])[["duration","kills","damage","blocked","accuracy"]].mean().to_csv(
        s.RESULTS/"by_style.csv")
    summary = compare(bots, windows, "modes")
    report = ["Held-out scripted bots, matched by style and seed. Survival includes capped sessions.",
              "Accuracy is mean per-session resolved hit rate. Pooled accuracy weights by resolved shots.",
              summary.round(3).to_string(),
              f"Balance counts complete {s.WINDOW} s windows with {s.BALANCE} HP loss, inclusive."]
    for key, title, unit in [("duration", "Mean survival including capped runs", "Seconds"),
                             ("balance_pct", "Balance by mode", "% of complete windows"),
                             ("kills", "Mean enemies defeated", "Kills"),
                             ("blocked", "Mean damage blocked", "HP"),
                             ("accuracy", "Mean session hit rate", "Hits per resolved shot"),
                             ("damage", "Mean damage taken", "HP")]:
        chart(summary[key], title, unit, "shooting_accuracy" if key == "accuracy" else key)
    sample = selected
    curve = sample.groupby(["seconds", "mode"]).interval.mean().unstack()
    curve.to_csv(s.RESULTS/"difficulty.csv")
    ax = curve.plot(marker=".", title="Mean spawn interval among surviving runs")
    ax.set(xlabel="Elapsed seconds", ylabel="Seconds between spawns")
    ax.figure.tight_layout()
    ax.figure.savefig(s.RESULTS/"difficulty.png", dpi=150)
    plt.close(ax.figure)

    sample.groupby(["seconds","mode"]).size().unstack().to_csv(s.RESULTS/"at_risk.csv")
    for mode, rows, title, prefix in [
        ("A", fixed, "Fixed mode · offline detection", "fixed_"),
        ("C", live, "Style-aware mode · live detection", "")]:
        ids = bots.loc[bots["mode"] == mode, "session"]
        report.append(title)
        detection(rows, ids, title, prefix, report)
    report.append(f"Checks passed for {len(model['sessions'])} calibration and {len(bots)} held-out sessions. "
                  f"No shared seeds or session IDs. Replayed {len(live)} live predictions. "
                  "Verified scaler, fitted centers, timing, resolved shots and confirmed labels.")
    report.append("Windows overlap. Longer runs contribute more predictions. Stable time means first correct two-vote label.")
    report.append("Balance includes zero damage and cannot establish enjoyment. Comparisons are descriptive.")
    report.append("These are scripted archetypes. Bot accuracy cannot establish human accuracy.")
    human = runs.query("source == 'human' and termination == 'death'")
    if human.empty:
        report.append("No completed human playtests recorded.")
    else:
        report.append(compare(human, windows, "human_modes").round(3).to_string())
    survey = s.DATA/"surveys.csv"
    if survey.exists():
        rated = human.merge(pd.read_csv(survey), on="session")
        if len(rated):
            scores = rated.groupby("mode")[s.RATINGS].mean()
            scores.to_csv(s.RESULTS/"survey.csv")
            chart(scores.T.rename(index={"difficulty_appropriateness": "fit"}),
                  "Human ratings", "Mean rating (1 to 5)", "survey")
            report.extend([rated.groupby("mode").size().to_string(), scores.round(2).to_string()])
    else:
        report.append("No human survey ratings available.")
    output = "\n\n".join(report)
    print(output)
    (s.RESULTS/"summary.txt").write_text(output+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
