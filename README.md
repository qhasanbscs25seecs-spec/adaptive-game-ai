# Adaptive Game AI — *Adaptive Arena*

**Artificial Intelligence Semester Project** · NUST SEECS · December 2026  
**Instructor** Dr. Sohail Iqbal  
**Team** Abdullah Hammad (553063) and Qarib Hasan (543318)

*Adaptive Arena* is a top-down survival shooter built in Python with pygame-ce. We use it to compare three ways of controlling difficulty in the same game. One follows a fixed schedule, one responds to recent performance, and one also uses k-means clustering to recognise how the player is playing.

[Run the game](#5-how-to-run) · [Reproduce the experiments](#6-evaluation) · [View the results](#7-results) · [Inspect a prediction error](#8-analysis-and-limitations)

## 1. Problem

Two players can survive a wave without losing any health for very different reasons. One might keep moving and shoot from a distance. The other might stay in one corner and block attacks. A difficulty controller that only checks damage taken receives the same signal from both players.

For a game developer, that leaves two decisions. How much pressure should the next wave put on the player? Which enemies and attack directions would make that wave interesting?

**Our research question** is whether a game can adapt to both player performance and playstyle, and whether players find that experience more enjoyable or fair than simpler difficulty systems.

We tested the first part with scripted players. The live model correctly identified the intended style in **91 of 191 held-out windows (47.64%)**. The two adaptive modes produced almost identical balance scores. Answering the question about enjoyment and fairness requires human playtests.

## 2. AI technique

We chose **k-means clustering** because we wanted to inspect what distinguished one pattern of play from another. Each cluster centre describes a typical 30 seconds of behaviour in six measurements. We chose four clusters to match the four strategies we designed for the experiment. Whether four groups adequately describe human play remains an open question.

### From gameplay to a difficulty adjustment

Every 10 seconds, the game uses the latest observations in two ways. The performance rule checks the last 10 seconds. The style model combines the last three complete windows, giving it 30 seconds of behaviour.

```mermaid
flowchart TD
    G[Gameplay observations] --> P[Last 10 seconds]
    G --> S[Last 30 seconds]
    P --> R[Performance rule]
    S --> Z[Standardise six features]
    Z --> K[Find nearest cluster centre]
    K --> C[Confirm two matching predictions]
    R --> D[Adjust wave difficulty within limits]
    C --> D
    D --> E[Enemy mix, speed, timing and direction]
```

The two branches share the same observations. Only the style-aware mode runs both branches during play.

### What the model sees

| Feature | How we measure it |
|---|---|
| Firing rate | Shots fired divided by elapsed seconds |
| Blocking | Fraction of time the shield was active |
| Enemy distance | Mean distance to the nearest enemy, divided by the arena diagonal |
| Movement speed | Total distance travelled in pixels divided by elapsed seconds |
| Stationary time | Fraction of time moving slower than 5 pixels per second |
| Edge occupancy | Fraction of time within the outer 12% of the arena along any side |

For enemy distance, we skip frames with no enemies. If an entire window has no enemies, the recorded distance is zero. This convention can make an empty arena look like close contact to the model. Health, kills, damage and shooting accuracy are recorded separately for performance assessment.

### How we trained and named the clusters

1. We collected fixed-mode gameplay and extracted **242 complete 30-second windows** from 63 of the 80 training sessions. The other 17 ended before the first window was complete.
2. We fitted scikit-learn's `StandardScaler` on the training features. Movement speed can reach 240 pixels per second, while blocking ranges from 0 to 1. Scaling prevents differences in units from dominating the distance calculation.
3. We fitted `KMeans` with four clusters, 25 initialisations and random seed 42. During fitting, the algorithm saw only the six standardised features.
4. We counted how often each training bot appeared in each cluster. Cluster IDs have no inherent meaning, so we checked all 24 one-to-one assignments of four names to four clusters and selected the assignment with the most training matches.
5. We saved the scaler, fitted model, feature order, label mapping and training metadata in [styles.joblib](models/styles.joblib). The game loads this bundle once at startup.

The bot labels help us **name** the clusters after fitting and **score** predictions on separate sessions. The held-out labels have no role in choosing the names.

| Cluster in the supplied model | Assigned style | Distinguishing training behaviour |
|---|---|---|
| 0 | Aggressive | Fired most often at 1.03 shots per second and stayed closest to enemies |
| 1 | Evasive | Moved fastest at 215.6 px/s and spent 3.3% of the window stationary |
| 2 | Defensive | Blocked for 68.5% of the window |
| 3 | Camping | Spent 28.3% of the window stationary and kept the greatest average distance from enemies |

The plot projects the six standardised features onto two principal components for visualisation. The game uses all six features for prediction.

![Training windows projected onto two principal components, with fitted cluster centres marked by crosses](results/clusters.png)

[Cluster centres in original units](results/centroids.csv) · [Training counts by cluster](results/training_counts.csv) · [Scaling statistics](results/scaling.csv)

## 3. Environment and data collection

We built a single-screen, 1280 × 720 arena. The player starts with 100 health and 100 shield points. The magazine holds 20 rounds. Holding the fire button shoots once every 0.25 seconds. Reloading takes 3 seconds and starts automatically when the magazine is empty. Each wave lasts 20 seconds, and enemies that survive a wave remain in play. The goal is to survive as long as possible.

| Enemy | Health | Base speed | Damage per hit | Points |
|---|---:|---:|---:|---:|
| Grunt, red diamond | 1 | 120 px/s | 10 | 100 |
| Brute, purple hexagon | 3 | 80 px/s | 20 | 250 |

The game chooses spawn locations at least 200 pixels from the player. A warning marks the location for 0.75 seconds. Once the warning appears, the enemy arrives there even if the player moves closer.

### How we generated the dataset

The dataset comes from our own simulation. We wrote four bot policies that supply movement, aim, fire, block and reload inputs to the same [game loop](game.py) used by human players. Bots choose actions every six simulation steps. The simulation advances at 60 steps per second, including when it runs without graphics.

| Bot | Behaviour |
|---|---|
| Aggressive | Tries to fire every 0.3 seconds, approaches the nearest enemy and backs away at close range |
| Defensive | Raises the shield frequently, monitors shield capacity and shoots at nearby enemies |
| Evasive | Retreats at an angle when enemies get close, turns away from arena boundaries and shoots from a distance |
| Camping | Returns to a preferred position, fires at approaching enemies and retreats when they get close |

All four bots can block at close range and reload early when the nearest enemy is over 210 pixels away or the arena is clear. A random seed controls variation in aim, movement preferences and spawn choices. Each bot follows the same health, shield, movement and combat rules as a human player.

| Dataset | Modes | Seeds | Calculation | Sessions | Time limit |
|---|---|---|---|---:|---:|
| Training | A | 0–19 | 4 bots × 20 seeds | 80 | 90 s |
| Held-out evaluation | A, B, C | 20000–20019 | 4 bots × 20 seeds × 3 modes | 240 | 180 s |
| **Total** | | | | **320** | |

We used Mode A for training so the style model could learn from gameplay before its own adjustments influenced the bots. For evaluation, we ran each bot and seed in all three modes. This gave us 80 matched comparisons. The modes start with the same random seed, although their subsequent encounters can diverge as difficulty changes.

### What we recorded

| File | Unit of observation | Contents |
|---|---|---|
| [sessions.csv](data/sessions.csv) | One run | Session ID, player source, bot strategy, seed, mode, survival time, score, combat totals and termination reason |
| [windows.csv](data/windows.csv) | One complete 10-second interval | Behaviour, performance, position, health, shield, wave and the difficulty decision at the end of the interval |
| [rolling.csv](data/rolling.csv) | One 30-second window, updated every 10 seconds | Model inputs, raw prediction, confirmed style and controller settings |
| `data/surveys.csv` | One completed human survey | Session ID and five ratings, created when a player submits a survey |

The first two rolling windows cover seconds 0–30 and 10–40. They share 20 seconds of gameplay. Splitting these rows randomly could put almost identical observations in training and testing. We separated whole sessions and seeds before fitting the model.

The supplied dataset contains **scripted bot sessions only**. New runs are appended to the CSV files. The `source` field distinguishes human and bot records, and the `split` field identifies their experimental role.

## 4. Game modes compared

| Mode | Controller | What changes |
|---|---|---|
| **A — Fixed** | Wave number alone | Enemies gradually spawn more frequently, move faster and include more brutes |
| **B — Rule-based** | Wave progression plus recent performance | The controller increases, maintains or reduces pressure every 10 seconds |
| **C — Style-aware** | Mode B's performance rule plus k-means | The controller also adjusts enemy composition, speed and approach directions |

Mode A is the experimental control. **Mode B is the main baseline** because comparing B with C isolates what the style-aware adjustments add to the shared performance rule.

### How the performance rule works

The first wave starts with a spawn interval of 1.6 seconds and a 20% brute probability. The interval falls by 0.12 seconds per wave through wave five, then by 0.075 seconds per wave until it reaches the lower bound.

In B and C, the controller evaluates the following rules in order.

| Observation | Decision |
|---|---|
| Health is 25 HP or lower, or the player lost at least 20 HP in the last interval | Reduce pressure |
| No kills, combined with damage taken or at least five shots fired | Reduce pressure |
| At least four kills, at most 5 HP lost and at least 55% shooting accuracy | Increase pressure |
| Any other outcome | Hold pressure steady |

Pressure moves in steps of 0.25 between −1 and +1. The game recalculates difficulty from the wave baseline each time. Spawn intervals stay between 0.40 and 3.5 seconds, speed multipliers between 0.7 and 1.6, and brute probability between 10% and 65%.

### What Mode C adds

The first raw prediction is available after 30 seconds. The controller requires two consecutive matching predictions to activate or switch styles. The earliest confirmed adjustment is therefore at 40 seconds. Until then, Mode C follows the performance rule.

| Confirmed style | Adjustment target | Design rationale |
|---|---|---|
| Aggressive | Raise brute probability by up to 15 percentage points | Introduce more enemies that require sustained fire |
| Defensive | Lower brute probability by up to 15 percentage points | Make shield timing matter against faster grunts |
| Evasive | Add up to 0.10 to the speed multiplier and vary approach directions | Make repeated escape routes less predictable |
| Camping | Vary spawn directions around the player's recent average position | Encourage the player to watch more than one approach |

At each evaluation the controller moves halfway towards the target. These adjustments are design hypotheses. The experiment measures how the game responds to them, while players must judge whether they improve the experience.

## 5. How to run

Use **Python 3.12** to match the tested environment. The trained model and gameplay data are included. After installation, the game runs offline.

### Install and play on Windows

Open CMD, PowerShell or the VS Code terminal. If you downloaded the ZIP, extract it and start in the folder containing `main.py`. If you are cloning the repository, run these commands first.

```powershell
git clone https://github.com/qhasanbscs25seecs-spec/adaptive-game-ai.git
cd adaptive-game-ai
```

Create a virtual environment, install the dependencies and launch the game.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

The remaining examples use `python` for the interpreter with the dependencies installed. If you followed the steps above, you can use `.venv\Scripts\python.exe` in its place.

### Controls

| Input | Action |
|---|---|
| WASD | Move |
| Mouse | Aim |
| Hold left mouse button | Fire up to four shots per second from a 20-round magazine |
| R | Reload manually in 3 seconds. Empty magazines reload automatically |
| Hold right mouse button | Block incoming damage at reduced movement speed |
| Esc | Pause or resume |
| F3 | Toggle live AI diagnostics outside blind testing |

Choose **Select Mode → Style-Aware Adaptive → Play** and press **F3**. Watch the performance decision at 10 seconds, the first cluster prediction at 30 seconds and the confirmed style once two predictions agree. The overlay also shows the enemy mix, spawn interval and reason for each adjustment.

The supplied model was trained with scikit-learn 1.8.0. If the bundle is missing or incompatible, Mode C falls back to the rule-based controller and the overlay displays `RULE FALLBACK`. Run `python train.py` with the supplied data and restart the game to rebuild the model locally. Python 3.10 uses a different scikit-learn version and requires this rebuild.

### Where to find the code

| Files | Responsibility |
|---|---|
| [main.py](main.py), [visuals.py](visuals.py), [artwork.py](artwork.py) | Input, menus, rendering, procedural sound and visual effects |
| [game.py](game.py), [settings.py](settings.py) | Shared simulation, combat, waves and tuning parameters |
| [telemetry.py](telemetry.py), [difficulty.py](difficulty.py) | Feature extraction, logging, prediction and difficulty decisions |
| [bots.py](bots.py), [train.py](train.py) | Scripted players and offline model fitting |
| [validation.py](validation.py), [evaluate.py](evaluate.py) | Experiment checks, metrics, tables and figures |

## 6. Evaluation

### Reproduce the published results

To check the supplied model and regenerate the figures from the existing logs, run the following commands.

```powershell
python -m unittest discover -s tests -v
python evaluate.py
```

To repeat the experiment from the beginning, use a **fresh copy** of the project. The first command moves the bundled data, model and figures into backup directories. Run it once in that copy.

```powershell
python -c "from pathlib import Path; [Path(d).rename('bundled_'+d) for d in ('data','models','results')]"
python bots.py --split train --modes A --count 20 --seed 0 --seconds 90
python train.py
python bots.py --split test --modes A B C --count 20 --seed 20000 --seconds 180
python evaluate.py
python -m unittest discover -s tests -v
```

The evaluator checks that training and test seeds are disjoint, each bot and seed has a complete set of modes, and the logged windows have the expected duration and timestamps. It also checks the scaler and cluster centres against the training data and replays Mode C predictions using the saved model. Session IDs are generated afresh on each run, so compare results by bot, mode and seed.

### Metrics

- **Style detection accuracy** is the fraction of eligible 30-second windows whose raw prediction matches the scripted strategy. We also calculate accuracy within each session and average those values to give short and long runs equal weight.
- **Detection time** measures the time to the first correct prediction and the first correct confirmed style. A later prediction can still change.
- **Shooting accuracy** is hits divided by hits plus misses. A projectile still in flight has no outcome yet. The mode comparison averages the individual session hit rates.
- **Balance score** is the percentage of complete 10-second intervals in which the player loses 0–15 HP, inclusive. We chose this band as a simple measure of damage pressure. Partial intervals count towards session totals only.
- **Survival time** ends at death or the 180-second evaluation limit. We also compare kills, health lost and damage prevented by the shield.

### Human playtesting protocol

To collect human feedback, launch the game with an anonymous participant ID.

```powershell
python main.py --player P01 --seed 42
```

Enable **Blind testing** under **Select Mode**. This hides controller names and disables the F3 overlay. Have each participant play all three modes, rotating the order across participants. After each run, the optional survey asks for ratings from 1 to 5 on fun, fairness, frustration, engagement and difficulty appropriateness.

Run `python evaluate.py` to summarise completed human runs and link ratings by session ID. Human results are analysed separately from the bot experiment.

## 7. Results

### How often did the model recognise the intended style?

We scored the model twice. First, we applied it offline to held-out Mode A sessions, where predictions could not influence gameplay. Then we scored its live predictions in Mode C, where earlier adjustments could change the behaviour observed in later windows.

| Metric | A · Offline replay | C · Live detection |
|---|---:|---:|
| Correct raw predictions | 110 / 240 | 91 / 191 |
| Window accuracy | 45.83% | 47.64% |
| Mean accuracy across sessions | 55.82% | 58.06% |
| Macro F1 | 0.544 | 0.581 |
| Mean time to first correct prediction | 37.21 s | 34.41 s |
| Mean time to first correct confirmed style | 55.50 s | 45.26 s |
| Sessions without a correct detection | 19 / 80 | 21 / 80 |

![Mode C confusion matrix with intended bot styles in rows and predicted styles in columns](results/confusion.png)

The most common error was mistaking aggressive play for evasive play. This accounted for 48 of the 100 live errors. The model correctly recognised all 13 defensive windows, but those came from just 10 sessions.

The session averages cover the 67 runs in A and 65 in C that reached 30 seconds. Detection times include only runs that reached the corresponding milestone. In C, 59 of 80 runs had at least one correct prediction, and 19 had a correct confirmed style.

[Per-style precision, recall and F1](results/classification.csv) · [Live predictions](results/predictions.csv) · [Offline confusion matrix](results/fixed_confusion.png)

### How did the three modes compare?

Each column summarises 80 held-out bot sessions. We report session means for the first five rows and pool complete windows for the balance score.

| Metric | A · Fixed | B · Rule-based | C · Style-aware |
|---|---:|---:|---:|
| Survival time (s) | 54.97 | 49.45 | 48.49 |
| Enemies defeated | 30.43 | 27.05 | 26.33 |
| Health lost (HP) | 100.00 | 100.00 | 100.00 |
| Damage blocked (HP) | 288.13 | 271.25 | 262.63 |
| Shooting accuracy | 98.89% | 98.94% | 98.93% |
| Balance score | 74.44% | 72.88% | 72.86% |
| Complete 10-second windows | 399 | 354 | 350 |
| Sessions reaching 180 seconds | 0 | 0 | 0 |

Compared with the rule-based baseline, bots in Mode C survived **0.96 seconds less** and defeated **0.73 fewer enemies** per run on average. Mode A had the longest mean survival. The balance scores for B and C differed by about 0.02 percentage points.

[Full evaluation summary](results/summary.txt) · [Results by strategy](results/by_style.csv) · [Paired differences](results/paired_differences.csv) · [Spawn intervals over time](results/difficulty.png)

## 8. Analysis and limitations

### What the averages hide

The largest survival difference between B and C came from the camping bot. It survived an average of 59.40 seconds in B and 55.97 seconds in C. The aggressive bot lasted slightly longer in C, while the defensive bot recorded identical survival times in all 20 matched runs. All 240 evaluation runs ended before the time limit.

Only 38 of the 80 Mode C runs produced two consecutive matching predictions. In the other 42 runs, the controller used the same performance rule as B throughout. This limits how much the overall averages can tell us about the effect of style adjustments.

A higher kill count also has more than one explanation. A controller that spawns enemies faster gives the player more opportunities to score. We therefore interpret kills alongside survival, damage and the recorded spawn intervals.

### A prediction error the controller caught

In Mode C, the aggressive bot with seed `20009` received an **Evasive** prediction at 60 seconds. Its confirmed style remained **Aggressive** because the new prediction had yet to repeat. At 70 seconds the model predicted **Aggressive** again. This example shows why we log both values. The confirmation rule filters isolated errors, but it also delays recognition when a player genuinely changes tactics.

[Inspect the recorded example in predictions.csv](results/predictions.csv)

### Limits and next steps

- **Scripted behaviour.** The test seeds are new, but the bot policies are the same ones used during training. A person may combine strategies or switch between them within one window.
- **Overlapping observations.** Adjacent style windows share two-thirds of their gameplay. The 191 live predictions come from 65 eligible runs and should not be treated as 191 independent trials.
- **Balance metric.** A completely uneventful interval earns the same credit as one in which the player loses 15 HP. In Mode C, 225 of 350 complete intervals had no health loss.
- **Model design.** The cluster named Evasive contained 51 aggressive windows and 26 evasive windows in training. The one-to-one naming rule maximises total matches across the four clusters, so a cluster’s assigned name can differ from its most frequent bot. We would compare other cluster counts and window lengths, then test the most promising configurations with players.
- **Player experience.** We have yet to collect human survey responses. Our next experiment would compare B and C within the same participants, with mode names hidden and order rotated. Fairness, engagement and frustration would help establish whether recognising playstyle improves the experience.

## 9. Team contributions

Abdullah Hammad (553063) and Qarib Hasan (543318) defined the project around a shared survival arena, a performance-based baseline and a style-aware controller. The team specified the gameplay mechanics, the behaviours to measure and the comparison between the three modes.

## 10. Credits and references

We used OpenAI ChatGPT/Codex to assist with implementation, tests, bot scripts, experimental runs, analysis and documentation. The project uses pygame-ce for the game, NumPy for numerical work and sound generation, scikit-learn for clustering and PCA, joblib for model storage, pandas for analysis and Matplotlib for figures. The game draws its artwork procedurally and generates its own sound effects.

### Related work

- Hunicke, R. (2005). [The Case for Dynamic Difficulty Adjustment in Games](https://doi.org/10.1145/1178477.1178573). Discusses the Hamlet system and the challenge of adapting difficulty while preserving player enjoyment.
- Spronck, P., Ponsen, M., Sprinkhuizen-Kuyper, I., & Postma, E. (2006). [Adaptive Game AI with Dynamic Scripting](https://doi.org/10.1007/s10994-006-6205-6). *Machine Learning*, 63, 217–248. Explores adaptation through learned rule weights. Adaptive Arena instead fits behavioural clusters offline and applies a fixed set of responses during play.

### Technical documentation

[pygame-ce](https://pyga.me/docs/) · [StandardScaler](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html) · [KMeans](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) · [PCA](https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html)

## 11. Licence

The project and its generated bot dataset are available under the [MIT Licence](LICENSE).
